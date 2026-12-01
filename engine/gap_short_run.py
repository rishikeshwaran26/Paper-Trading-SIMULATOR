"""Bulk short replay using the validated events and pinned minute archive from Gap Study."""
import csv
import calendar
import hashlib
import json
import os
import sqlite3
import threading
from pathlib import Path

import duckdb
from filelock import FileLock, Timeout

from engine import gap_evaluation as source


def folder(root):
    return source.folder(root)/"short_v1"


def _inputs(root):
    archive = source.folder(root)
    export = archive/"events.csv"
    shards = sorted(archive.glob("train-*.parquet"))
    if not export.is_file() or not (archive/"report.json").is_file() or len(shards) != 10:
        raise ValueError("Complete the full-market evaluation to prepare its daily events and ten minute archive files.")
    return export, shards


def _database(root):
    export, shards = _inputs(root)
    contents = export.read_bytes()
    fingerprint = hashlib.sha256(contents).hexdigest()
    dest = folder(root)
    dest.mkdir(parents=True, exist_ok=True)
    path = dest/(fingerprint+".duckdb")
    if path.exists():
        return path
    tmp = path.with_suffix(".staging")
    # Only one writer runs under the evaluation lock. An interrupted build can be rebuilt.
    if tmp.exists():
        tmp.unlink()
    with duckdb.connect(str(tmp)) as db:
        db.execute("SET TimeZone='UTC'")
        db.execute("SET threads=2")
        db.execute("SET memory_limit='600MB'")
        db.execute("""CREATE TABLE wanted AS SELECT symbol, CAST(gap_date AS DATE) AS day,
                   epoch(CAST(gap_date AS DATE))::BIGINT // 86400 AS epoch_day
                   FROM read_csv(?,all_varchar=true) WHERE minute_status='Verified'""", [str(export)])
        db.execute("""CREATE TABLE bars AS
            SELECT m.symbol, w.day, epoch(m.timestamp)::BIGINT AS ts, m.open,m.high,m.low,m.close
            FROM read_parquet(?) m JOIN wanted w
            ON m.symbol=w.symbol AND epoch(m.timestamp)::BIGINT // 86400 = w.epoch_day
            WHERE epoch(m.timestamp)::BIGINT % 86400 BETWEEN 13500 AND 35940
            ORDER BY m.symbol,w.day,ts""", [[str(p) for p in shards]])
        if db.execute("""SELECT COUNT(*) FROM (
            SELECT w.symbol,w.day FROM wanted w LEFT JOIN bars b USING(symbol,day)
            GROUP BY w.symbol,w.day HAVING COUNT(DISTINCT b.ts) <> 375 OR COUNT(b.ts) <> 375)""").fetchone()[0]:
            raise ValueError("Archive minute counts differ from the verified sessions. Rebuild the full-market evaluation.")
    tmp.replace(path)
    return path


def _bar(ts, op, hi, lo, close):
    minute = (ts//60 + 330) % 1440
    return dict(time=ts,clock=f"{minute//60:02}:{minute%60:02}",open=op,high=hi,low=lo,close=close)


def _groups(db):
    stream = db.execute("SELECT symbol,day::VARCHAR,ts,open,high,low,close FROM bars ORDER BY symbol,day,ts")
    key, bars = None, []
    while chunk := stream.fetchmany(8192):
        for symbol,day,*ohlc in chunk:
            if key != (symbol,day):
                if bars:
                    yield key,bars
                key,bars = (symbol,day),[]
            bars.append(_bar(*ohlc))
    if bars:
        yield key,bars


def _events(root, export):
    result = []
    with export.open(encoding="utf8", newline="") as stream:
        for row in csv.DictReader(stream):
            result.append(dict(symbol=row["symbol"], day=row["gap_date"], prior=row["rally_date"],
                               signal=row["group"]=="signal", group=row["group"], status=row["minute_status"]))
    months = sorted({e["day"][:7] for e in result})
    info = {}
    for month in months:
        monthly = export.parent/(month+".json")
        if monthly.is_file():
            rows = source.read(monthly)["events"]
        else:
            year,num = map(int,month.split("-"))
            last = min(source.END, f"{month}-{calendar.monthrange(year,num)[1]}")
            rows = source.scan(root,Path(root)/"bhavcopy_cache",max(source.START,month+"-01"),last,
                               cached_only=True)["events"]
        for row in rows:
            info[row["symbol"],row["day"]] = (row["rally"],row["gap"])
    for e in result:
        e["rally"],e["gap"] = info.get((e["symbol"],e["day"]),(None,None))
    return result


def _write_results(dest, all_events, observations, selected):
    database = dest/"results.tmp.sqlite"
    export = dest/"events.tmp.csv"
    columns = ("entryTime","exitTime","entryPrice","exitPrice","targetPrice","stopPrice","outcome","net")
    with sqlite3.connect(database) as db, export.open("w", encoding="utf8", newline="") as out:
        db.execute("DROP TABLE IF EXISTS event")
        db.execute("""CREATE TABLE event(symbol TEXT,day TEXT,prior TEXT,cohort TEXT,status TEXT,
                       outcome TEXT,trade TEXT,rally REAL,gap REAL,PRIMARY KEY(day,symbol))""")
        writer = csv.writer(out)
        writer.writerow(["symbol","gap_date","rally_date","group","minute_status","rally_pct","gap_pct", *columns])
        for e in all_events:
            key = e["symbol"],e["day"]
            trade = observations[key].get("trades",{}).get(selected["id"]) if selected else None
            status = e["status"]
            outcome = trade["outcome"] if trade else "no_entry" if status=="Verified" else "unavailable"
            db.execute("INSERT INTO event VALUES (?,?,?,?,?,?,?,?,?)",(*key,e["prior"],e["group"],status,outcome,
                        json.dumps(trade) if trade else None,e["rally"],e["gap"]))
            writer.writerow([*key,e["prior"],e["group"],status,e["rally"],e["gap"],
                            *[(trade or {}).get(c,outcome if c=="outcome" else None) for c in columns]])
    db.close()
    database.replace(dest/"results.sqlite")
    export.replace(dest/"events.csv")


def evaluate(root):
    from engine.gap_short import replay, summarize
    dest = folder(root)
    def progress(message):
        source.save(dest/"status.json",dict(state="running",message=message))
    progress("Preparing verified sessions from the pinned minute archive")
    cache = _database(root)
    export, _ = _inputs(root)
    all_events = _events(root, export)
    observations = {(e["symbol"],e["day"]):dict(status=e["status"]) for e in all_events}
    with duckdb.connect(str(cache), read_only=True) as db:
        db.execute("SET threads=2")
        db.execute("SET memory_limit='600MB'")
        for count,(key,bars) in enumerate(_groups(db),1):
            observations[key]["trades"] = replay(bars)
            if count % 1000 == 0:
                progress(f"Replayed {count:,} verified stock sessions")
    if any(o["status"]=="Verified" and "trades" not in o for o in observations.values()):
        raise ValueError("Validated events are missing from the minute archive")
    report = summarize(all_events,observations)
    report.update(start=source.START,end=source.END,missing=source.read(source.folder(root)/"report.json")["missing"])
    from engine.gap_daily_history import daily_history
    report["dailyHistory"] = daily_history(root)
    _write_results(dest, all_events, observations, report["selected"])
    source.save(dest/"status.json",dict(state="complete",message="Short replay finished",report=report,cache=cache.name))
    return report


def events(root, period="2026", group="signal", offset=0, limit=50, symbol="", outcome=""):
    clauses, params = [], []
    if period not in ("2026","development","all") or group not in ("signal","comparison","all"):
        raise ValueError("Unknown replay period or cohort")
    if period != "all":
        clauses.append("day >= ?" if period=="2026" else "day < ?")
        params.append("2026-01-01")
    if group != "all":
        clauses.append("cohort=?")
        params.append(group)
    if symbol:
        clauses.append("instr(symbol,?)>0")
        params.append(symbol.upper())
    if outcome:
        if outcome not in ("target","stop","ambiguous","time","no_entry","unavailable"):
            raise ValueError("Unknown replay outcome")
        clauses.append("outcome=?")
        params.append(outcome)
    where = " WHERE "+" AND ".join(clauses) if clauses else ""
    if int(offset)<0 or not 1<=int(limit)<=200:
        raise ValueError("Invalid page")
    path = folder(root)/"results.sqlite"
    if not path.is_file():
        return dict(items=[], total=0, offset=offset, limit=limit)
    with sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro",uri=True) as db:
        total = db.execute("SELECT count(*) FROM event"+where,params).fetchone()[0]
        items = [dict(symbol=s,day=d,prior=p,group=g,status=status,outcome=r,rally=rally,gap=gap,trade=json.loads(t) if t else None)
                 for s,d,p,g,status,r,t,rally,gap in db.execute("SELECT symbol,day,prior,cohort,status,outcome,trade,rally,gap FROM event"+
                 where+" ORDER BY day DESC,symbol LIMIT ? OFFSET ?",[*params,int(limit),int(offset)])]
    return dict(items=items,total=total,offset=offset,limit=limit)


def history(root, symbol, day):
    from datetime import date
    day = date.fromisoformat(day).isoformat()
    dest = folder(root)
    state = source.read(dest/"status.json") if (dest/"status.json").is_file() else {}
    if not state.get("cache"):
        return {"bars":[]}
    with duckdb.connect(str(dest/state["cache"]), read_only=True) as db:
        result = db.execute("SELECT ts,open,high,low,close FROM bars WHERE symbol=? AND day=? ORDER BY ts",
                            [symbol.upper(),day]).fetchall()
    return {"bars":[_bar(*r) for r in result]}


def status(root):
    dest = folder(root)
    if not (dest/"status.json").is_file():
        return dict(state="idle")
    state = source.read(dest/"status.json")
    if state["state"]=="running":
        try:
            with FileLock(str(dest/"worker.lock"),timeout=0):
                state = dict(state="interrupted",message="Short replay was interrupted. Run again to reuse the local archive.")
        except Timeout:
            pass
    state.pop("cache",None)
    return state


def start(root):
    dest = folder(root)
    dest.mkdir(parents=True, exist_ok=True)
    lock = FileLock(str(dest/"worker.lock"),thread_local=False)
    try:
        lock.acquire(timeout=0)
    except Timeout:
        return status(root)
    def work():
        try:
            evaluate(root)
        except Exception as exc:
            source.save(dest/"status.json",dict(state="error",message=str(exc)))
        finally:
            lock.release()
    try:
        source.save(dest/"status.json",dict(state="running",message="Starting short replay"))
        threading.Thread(target=work, daemon=True).start()
    except Exception:
        lock.release()
        raise
    return status(root)


if __name__=="__main__":
    import time
    start("data")
    previous = None
    while True:
        current = status("data")
        if current.get("message") != previous:
            print(current.get("message"),flush=True)
            previous = current.get("message")
        if current["state"] != "running":
            raise SystemExit(0 if current["state"]=="complete" else 1)
        time.sleep(2)
