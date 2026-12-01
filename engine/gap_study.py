"""Two-session rally and opening-gap event study."""
import csv
import json
import math
import os
import tempfile
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

import requests

from engine.bhavcopy import _read_day, BhavcopyUnavailable

DATASET = "xxparthparekhxx/indian-stock-market-minute-data"
REV = "78b0166ece8a536b7e14788bcede475a3201338e"
IST = timezone(timedelta(hours=5, minutes=30))


def cached(path, fetch):
    if path.exists():
        return path.read_text(encoding="utf8")
    value = fetch()
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf8", delete=False) as f:
        tmp = Path(f.name)
        f.write(value)
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
    return value


@lru_cache(maxsize=8)
def manifest(root, name):
    def download():
        r = requests.get(f"https://huggingface.co/datasets/{DATASET}/resolve/{REV}/{name}.csv", timeout=30)
        r.raise_for_status()
        return r.text
    return list(csv.DictReader(cached(Path(root)/"gap_archive"/REV/(name+".csv"), download).splitlines()))


def scan(root, daily_dir, start, end, *, cached_only=False):
    days = sorted({r["date"] for r in manifest(root, "calendar")})
    if start < days[0] or end > days[-1]:
        raise ValueError(f"Calendar coverage is {days[0]} through {days[-1]}")
    events, missing = [], []
    prev = None
    for i, day in enumerate(days):
        if not i or not start <= day <= end:
            continue
        pair = []
        for key in (days[i-1], day):
            if prev and prev[0] == key:
                rows = prev[1]
            else:
                try:
                    if cached_only and not (Path(daily_dir)/(key+".csv")).is_file():
                        rows = []
                    else:
                        rows = _read_day(daily_dir, date.fromisoformat(key))
                except BhavcopyUnavailable:
                    rows = []
                prev = key, rows
            pair.append(rows)
        if not all(pair):
            missing.append(day)
            continue
        prior = {r["SYMBOL"]: r for r in pair[0]}
        for r in pair[1]:
            p = prior.get(r["SYMBOL"])
            if not p:
                continue
            base, close, op = map(Decimal, (p["PREV_CLOSE"], p["CLOSE_PRICE"], r["OPEN_PRICE"]))
            if not base or Decimal(r["PREV_CLOSE"]) != close or op <= close * Decimal("1.05"):
                continue
            rally = (Decimal(p["HIGH_PRICE"])/base-1)*100
            drop = (1-Decimal(r["LOW_PRICE"])/op)*100
            events.append(dict(symbol=r["SYMBOL"], day=day, prior=days[i-1], signal=15 <= rally <= 20,
                               rally=float(rally), gap=float((op/close-1)*100), opening=float(op),
                               high=float(r["HIGH_PRICE"]), low=float(r["LOW_PRICE"]), drop=float(drop)))
    return dict(events=events, missing=missing)


@lru_cache(maxsize=4)
def offsets(root):
    offset = 0
    result = {}
    for r in sorted(manifest(root, "symbols"), key=lambda r:r["symbol"]):
        size = int(r["minute_rows"] or 0)
        result[r["symbol"]] = offset, offset+size, r["minute_first"], r["minute_last"]
        offset += size
    return result


def candles(root, symbol, day):
    from engine.gap_evaluation import folder
    archive = folder(root)
    files = sorted(archive.glob("train-*.parquet"))
    if len(files) == 10 and (archive/"report.json").exists():
        import duckdb
        start = datetime.fromisoformat(day+"T09:15:00").replace(tzinfo=IST)
        end = start.replace(hour=15,minute=30)
        with duckdb.connect() as db:
            rows = db.execute("""
                SELECT epoch(timestamp)::BIGINT, open, high, low, close
                FROM read_parquet(?) WHERE symbol=? AND timestamp>=? AND timestamp<?
                ORDER BY timestamp
            """, [[str(p) for p in files], symbol, start, end]).fetchall()
        bars = []
        for ts, op, hi, lo, close in rows:
            clock = datetime.fromtimestamp(ts, IST).strftime("%H:%M")
            if (not all(v is not None and math.isfinite(v) and v > 0 for v in (op,hi,lo,close))
                    or lo > min(op,close) or hi < max(op,close)
                    or (bars and clock <= bars[-1]["clock"])):
                raise ValueError("Invalid archive candle")
            bars.append(dict(time=ts, clock=clock, open=op, high=hi, low=lo, close=close))
        return bars
    item = offsets(root).get(symbol)
    if not item or not item[2][:10] <= day <= item[3][:10]:
        return []
    def download():
        def read(pos, count):
            r = requests.get("https://datasets-server.huggingface.co/rows", params=dict(
                dataset=DATASET, config="minute", split="train", offset=pos, length=count), timeout=25)
            r.raise_for_status()
            revision = r.headers.get("x-revision")
            if revision and revision != REV:
                raise ValueError("Archive revision changed. Refresh the symbol index.")
            rows = [x["row"] for x in r.json()["rows"]]
            if len(rows) != count or any(x["symbol"] != symbol for x in rows):
                raise ValueError("Archive index mismatch")
            return rows
        lo, hi = item[:2]
        while lo < hi:
            mid = (lo+hi)//2
            if read(mid, 1)[0]["timestamp"][:10] < day:
                lo = mid+1
            else:
                hi = mid
        bars = []
        while lo < item[1]:
            block = read(lo, min(100, item[1]-lo))
            for row in block:
                if row["timestamp"][:10] != day:
                    return json.dumps(bars)
                dt = datetime.fromisoformat(row["timestamp"].replace("Z","+00:00")).astimezone(IST)
                clock = dt.strftime("%H:%M")
                if "09:15" <= clock < "15:30":
                    bar = {k:float(row[k]) for k in ("open","high","low","close")}
                    if (not all(math.isfinite(v) and v > 0 for v in bar.values())
                            or bar["low"] > min(bar["open"],bar["close"])
                            or bar["high"] < max(bar["open"],bar["close"])
                            or (bars and clock <= bars[-1]["clock"])):
                        raise ValueError("Invalid archive candle")
                    bars.append(dict(**bar, clock=clock, time=int(dt.timestamp())))
            lo += len(block)
        return json.dumps(bars)
    return json.loads(cached(Path(root)/"gap_archive"/REV/symbol/(day+".json"), download))


def analyze(bars, official):
    if not bars:
        return dict(status="No regular-session candles", bars=[])
    op = float(official["OPEN_PRICE"])
    low = min(bars, key=lambda b:b["low"])
    high = max(bars, key=lambda b:b["high"])
    verified = all(abs(a-float(official[k])) <= max(0.011,float(official[k])*0.0001)
                   for a,k in [(bars[0]["open"],"OPEN_PRICE"),(low["low"],"LOW_PRICE"),(high["high"],"HIGH_PRICE")])
    result = dict(bars=bars, status="Verified" if verified else "Daily OHLC mismatch", opening=op)
    if not verified:
        return result
    index = {b["time"]:b for b in bars}
    by_clock = {b["clock"]:b for b in bars}
    entries = {k:by_clock.get(k) for k in ("09:20","09:30")}
    entries["First red 5m"] = None
    for b in bars:
        if int(b["clock"][-2:]) % 5:
            continue
        group = [index.get(b["time"]+60*i) for i in range(5)]
        if all(group) and group[-1]["close"] < group[0]["open"]:
            entries["First red 5m"] = next((x for x in bars if x["time"] >= b["time"]+300), None)
            break
    returns = {}
    for key,b in entries.items():
        exit_bar = index.get(b["time"]+30*60) if b else None
        returns[key] = (1-exit_bar["open"]/b["open"])*100 if exit_bar else None
    hits = {str(p):next((b["clock"] for b in bars if b["low"] <= op*(1-p/100)+1e-8),None) for p in (1,2,3)}
    return dict(**result, lowTime=low["clock"], highTime=high["clock"], rise=(high["high"]/op-1)*100,
                hits=hits, returns=returns)
