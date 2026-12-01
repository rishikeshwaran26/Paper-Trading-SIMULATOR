"""Resumable, pinned-archive evaluation of the opening-gap hypothesis."""
import calendar
import csv
import hashlib
import json
import os
import threading
from collections import Counter
from functools import lru_cache
from math import sqrt
from datetime import date
from pathlib import Path
from statistics import mean, median

import requests
from filelock import FileLock, Timeout

from engine.gap_study import DATASET, REV, analyze, scan

RULES = ("09:20", "09:30", "First red 5m")
START, END = "2022-01-03", "2026-11-13"
COST, SLIPPAGE = 0.10, 0.10  # percentage points per round trip
_lock = threading.Lock()
_active = set()


def folder(root):
    return Path(root)/"gap_evaluation"/REV/"v1"


def save(path, value):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, allow_nan=False), encoding="utf8")
    os.replace(tmp, path)


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def period(day):
    if "2026-02-23" <= day <= "2026-02-27":
        return "Previously inspected"
    return "Development" if day < "2025-01-01" else "Holdout"


def summarize(events, observations):
    groups = {}
    for e in events:
        key = period(e["day"]), e["signal"]
        groups.setdefault(key, []).append(e)
    result = []
    for phase in ("Development", "Holdout", "Previously inspected"):
        for signal in (True, False):
            group = groups.get((phase,signal), [])
            details = [observations.get((e["symbol"], e["day"]), {}) for e in group]
            usable = [d for d in details if d.get("status") == "Verified"]
            targets = {}
            for p in ("1","2","3"):
                before = [d["before"][p] for d in usable if d["before"][p] is not None]
                targets[p] = dict(hits=sum(bool(d["hits"][p]) for d in usable),
                                  opening=sum(d["hits"][p]=="09:15" for d in usable),
                                  priorRise=median(before) if before else None)
            trades = {}
            for rule in RULES:
                net = [d["returns"][rule]-COST-SLIPPAGE for d in usable if d["returns"][rule] is not None]
                trades[rule] = dict(count=len(net), wins=sum(x>0 for x in net),
                                    mean=mean(net) if net else None, median=median(net) if net else None)
            result.append(dict(phase=phase, signal=signal, events=len(group), usable=len(usable),
                               coverage=dict(Counter(d.get("status","No archive session") for d in details)),
                               medianDrop=median(e["drop"] for e in group) if group else None,
                               targets=targets, trades=trades))
    eligible = [r for r in RULES if result[0]["trades"][r]["count"]]
    chosen = max(eligible,key=lambda r:result[0]["trades"][r]["mean"]) if eligible else None
    return dict(rows=result, rule=chosen, cost=COST, slippage=SLIPPAGE)


def observe(bars, event):
    import math
    if any(not all(math.isfinite(b[k]) and b[k] > 0 for k in ("open","high","low","close"))
           or b["low"] > min(b["open"],b["close"]) or b["high"] < max(b["open"],b["close"])
           for b in bars) or len({b["clock"] for b in bars}) != len(bars):
        return {"status":"Invalid candles"}
    official = dict(OPEN_PRICE=event["opening"], HIGH_PRICE=event["high"], LOW_PRICE=event["low"])
    outcome = analyze(bars, official)
    outcome.pop("bars")
    if outcome["status"] == "Verified" and len(bars) != 375:
        outcome["status"] = "Incomplete regular session"
    if outcome["status"] == "Verified":
        # OHLC does not identify the ordering of the high and low within the touch candle.
        outcome["before"] = {}
        for p, clock in outcome["hits"].items():
            prior = [b["high"] for b in bars if clock and b["clock"] < clock]
            outcome["before"][p] = max(0,(max(prior,default=event["opening"])/event["opening"]-1)*100) if clock else None
    return outcome


def download(path, url, size):
    if path.exists() and path.stat().st_size == size:
        return
    tmp = path.with_suffix(".part")
    offset = tmp.stat().st_size if tmp.exists() else 0
    headers = {"Range":f"bytes={offset}-"} if 0 < offset < size else {}
    with requests.get(url,headers=headers,stream=True,timeout=(20,90)) as response:
        response.raise_for_status()
        append = bool(headers) and response.status_code == 206
        if append and not response.headers.get("Content-Range","").startswith(f"bytes {offset}-"):
            raise ValueError("Archive returned an unexpected byte range")
        with tmp.open("ab" if append else "wb") as out:
            for block in response.iter_content(1024*1024):
                out.write(block)
    if tmp.stat().st_size != size:
        raise ValueError("Incomplete archive download")
    tmp.replace(path)


def process_shard(db, path, events):
    rows = db.execute("""
        SELECT m.symbol, CAST(m.timestamp AS DATE)::VARCHAR AS day,
               epoch(m.timestamp)::BIGINT, m.open, m.high, m.low, m.close
        FROM read_parquet(?) m JOIN wanted w
        ON m.symbol=w.symbol AND CAST(m.timestamp AS DATE)=w.day
        ORDER BY m.symbol, m.timestamp
    """, [str(path)])
    from datetime import datetime, timezone
    from engine.gap_study import IST
    outcomes, bars, key = [], [], None
    def flush():
        if bars:
            outcomes.append([*key, observe(bars, events[key])])
    while chunk := rows.fetchmany(8192):
        for symbol, day, ts, op, hi, lo, close in chunk:
            if (symbol,day) != key:
                flush()
                key,bars = (symbol,day), []
            clock = datetime.fromtimestamp(ts, timezone.utc).astimezone(IST).strftime("%H:%M")
            if "09:15" <= clock < "15:30":
                bars.append(dict(time=ts,clock=clock,open=op,high=hi,low=lo,close=close))
    flush()
    return outcomes


def evaluate(root):
    import duckdb
    dest = folder(root)
    dest.mkdir(parents=True,exist_ok=True)
    status = dest/"status.json"
    def progress(message):
        save(status,dict(state="running",message=message))
    all_events, missing = [], []
    day = date.fromisoformat(START)
    while day.isoformat() <= END:
        end = min(day.replace(day=calendar.monthrange(day.year,day.month)[1]).isoformat(),END)
        key = dest/(day.strftime("%Y-%m")+".json")
        progress("Scanning daily files for "+day.strftime("%B %Y"))
        month = read(key) if key.exists() else scan(root,str(Path(root)/"bhavcopy_cache"),day.isoformat(),end)
        if not key.exists() and not month["missing"]:
            save(key,month)
        all_events.extend(month["events"])
        missing.extend(month["missing"])
        from datetime import timedelta
        day = date.fromisoformat(end)+timedelta(days=1)
    events = {(e["symbol"],e["day"]):e for e in all_events}
    fingerprint = hashlib.sha256(json.dumps(all_events, sort_keys=True).encode()).hexdigest()
    tree = requests.get(f"https://huggingface.co/api/datasets/{DATASET}/tree/{REV}/minute",timeout=30)
    tree.raise_for_status()
    files = sorted((x for x in tree.json() if x["path"].endswith(".parquet")),key=lambda x:x["path"])
    if not files:
        raise ValueError("Pinned archive contains no minute files")
    observed = {}
    with duckdb.connect() as db:
        db.execute("SET TimeZone='UTC'")
        db.execute("SET threads=2")
        db.execute("CREATE TABLE wanted(symbol VARCHAR, day DATE)")
        if events:
            db.executemany("INSERT INTO wanted VALUES (?,?)",list(events))
        for i, file in enumerate(files,1):
            name = Path(file["path"]).name
            path = dest/name
            checkpoint = dest/(name+"."+fingerprint+".json")
            progress(f"Reading minute archive {i} of {len(files)} · {len(events):,} qualifying and comparison events")
            if checkpoint.exists():
                values = read(checkpoint)
            else:
                download(path,f"https://huggingface.co/datasets/{DATASET}/resolve/{REV}/"+file["path"],file["size"])
                values = process_shard(db,path,events)
                save(checkpoint,values)
            for symbol, session, value in values:
                key = symbol,session
                if key in observed:
                    # A shard boundary may bisect a symbol/session. Re-read both pieces together below.
                    observed[key] = {"status":"Shard boundary"}
                else:
                    observed[key] = value
        boundary = [k for k,v in observed.items() if v["status"]=="Shard boundary"]
        if boundary:
            db.execute("DELETE FROM wanted")
            db.executemany("INSERT INTO wanted VALUES (?,?)",boundary)
            for symbol,session,value in process_shard(db,dest/"*.parquet",events):
                observed[symbol,session] = value
    report = summarize(all_events,observed)
    export = dest/"events.csv"
    with export.with_suffix(".tmp").open("w", newline="", encoding="utf8") as out:
        writer = csv.writer(out)
        writer.writerow(["symbol","gap_date","rally_date","period","group","daily_drop_pct","minute_status",
                         "low_time_ist",*[f"first_{p}pct_ist" for p in (1,2,3)],
                         *[f"rise_before_{p}pct" for p in (1,2,3)],*[r+" net_pct" for r in RULES]])
        for key,e in events.items():
            obs = observed.get(key, {})
            valid = obs if obs.get("status")=="Verified" else {}
            returns = valid.get("returns",{})
            writer.writerow([*key,e["prior"],period(e["day"]),"signal" if e["signal"] else "comparison",
                             e["drop"],obs.get("status","No archive session"),valid.get("lowTime"),
                             *[valid.get("hits",{}).get(p) for p in ("1","2","3")],
                             *[valid.get("before",{}).get(p) for p in ("1","2","3")],
                             *[returns[r]-COST-SLIPPAGE if returns.get(r) is not None else None for r in RULES]])
    export.with_suffix(".tmp").replace(export)
    report.update(missing=missing,start=START,end=END)
    save(dest/"report.json",report)
    save(status,dict(state="complete",message="Evaluation finished",report=report))


@lru_cache(maxsize=8)
def holdout_decision(export, revision, rule):
    """Trade-weighted means with joint uncertainty clustered by gap date."""
    days = {}
    with export.open(encoding="utf8", newline="") as stream:
        for row in csv.DictReader(stream):
            value = row.get(f"{rule} net_pct")
            if row["period"] != "Holdout" or row["minute_status"] != "Verified" or not value:
                continue
            bucket = days.setdefault(row["gap_date"], [[0, 0.0], [0, 0.0]])
            group = bucket[0 if row["group"] == "signal" else 1]
            group[0] += 1
            group[1] += float(value)
    counts = [sum(d[i][0] for d in days.values()) for i in (0,1)]
    dates = [sum(d[i][0] > 0 for d in days.values()) for i in (0,1)]
    result = dict(action="inconclusive", counts=counts, dates=dates)
    if not all(counts):
        return result
    means = [sum(d[i][1] for d in days.values())/counts[i] for i in (0,1)]
    difference = means[0]-means[1]
    result.update(means=means, difference=difference)
    # Avoid interpreting a normal approximation with only a handful of sessions.
    if min(dates) < 30:
        return result
    residuals = [[(d[i][1]-means[i]*d[i][0])/counts[i] for i in (0,1)] for d in days.values()]
    def interval(center, scores, clusters):
        margin = 1.96*sqrt(sum(v*v for v in scores)*clusters/(clusters-1))
        return [center-margin, center+margin]
    signal = interval(means[0], [a for a,b in residuals], dates[0])
    edge = interval(difference, [a-b for a,b in residuals], len(days))
    baseline = interval(means[1], [b for a,b in residuals], dates[1])
    result.update(signalInterval=signal, edgeInterval=edge, baselineInterval=baseline)
    if signal[0] > 0 and edge[0] > 0:
        result["action"] = "paper"
    elif baseline[0] > 0 and edge[1] <= 0:
        result["action"] = "broader"
    elif signal[1] <= 0:
        result["action"] = "stop"
    return result


def status(root):
    path = folder(root)/"status.json"
    value = read(path) if path.exists() else dict(state="idle")
    if value["state"] == "complete":
        report = value["report"]
        export = path.parent/"events.csv"
        if report.get("rule") and export.is_file():
            report["decision"] = holdout_decision(export, export.stat().st_mtime_ns, report["rule"])
    if value["state"]=="running" and str(Path(root).resolve()) not in _active:
        try:
            with FileLock(str(path.parent/"worker.lock"),timeout=0):
                value.update(state="interrupted",message="Run interrupted. Resume to reuse downloaded data.")
        except Timeout:
            pass
    return value


def start(root):
    key = str(Path(root).resolve())
    with _lock:
        if key in _active:
            return status(root)
        dest = folder(root)
        dest.mkdir(parents=True,exist_ok=True)
        lease = FileLock(str(dest/"worker.lock"),thread_local=False)
        try:
            lease.acquire(timeout=0)
        except Timeout:
            return status(root)
        _active.add(key)
        save(dest/"status.json",dict(state="running",message="Starting evaluation"))
        def work():
            try:
                evaluate(root)
            except Exception as exc:
                save(dest/"status.json",dict(state="error",message=str(exc)))
            finally:
                with _lock:
                    _active.discard(key)
                    lease.release()
        threading.Thread(target=work,daemon=True).start()
        return status(root)

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default="data")
    root = parser.parse_args().root
    start(root)
    import time
    previous = None
    while True:
        current = status(root)
        if previous != current.get("message"):
            print(current.get("message"), flush=True)
            previous = current.get("message")
        if current["state"] != "running":
            raise SystemExit(0 if current["state"]=="complete" else 1)
        time.sleep(2)
