"""Opening-window outcomes from the local pinned minute archive."""

from datetime import date
from hashlib import sha256
from itertools import groupby
import json
from math import isfinite
from pathlib import Path

from filelock import FileLock

from engine.core_report import first_analysis
from engine.gap_evaluation import folder, save

WINDOWS = (1, 2, 5, 10, 15, 30, 60, 120, 180, 240, 300, 360)
OPEN_UTC_SECONDS = 13_500  # 09:15 IST, or 03:45 UTC
EPOCH = date(1970, 1, 1)


def window_moves(rows, opening, freeze_close):
    """Accept only a continuous prefix of valid, open-anchored candles."""
    results = {}
    low = float("inf")
    for index, (offset, op, hi, lo, close) in enumerate(rows):
        if (offset != index * 60 or not all(
            value is not None and isfinite(value) and value > 0
            for value in (op, hi, lo, close)
        ) or lo > min(op, close) or hi < max(op, close)):
            break
        # The archive stores float32 prices. Compare at bhavcopy precision.
        if index == 0 and round(op, 2) != round(opening, 2):
            break
        low = min(low, lo)
        minutes = index + 1
        if minutes in WINDOWS:
            results[str(minutes)] = {
                "close": (round(close, 2) - freeze_close) / freeze_close * 100,
                "low": (round(low, 2) - freeze_close) / freeze_close * 100,
            }
    return results


def _scan(shards, wanted):
    import duckdb

    with duckdb.connect() as db:
        db.execute("SET threads=2")
        db.execute("SET memory_limit='600MB'")
        db.execute("SET enable_progress_bar=false")
        db.execute("CREATE TABLE wanted(symbol VARCHAR, start_ts BIGINT)")
        db.executemany("INSERT INTO wanted VALUES (?, ?)", list(wanted))
        rows = db.execute("""
            SELECT w.symbol, w.start_ts, epoch(m.timestamp)::BIGINT - w.start_ts,
                   m.open, m.high, m.low, m.close
            FROM read_parquet(?) m JOIN wanted w
              ON m.symbol = w.symbol
             AND epoch(m.timestamp)::BIGINT // 86400 = w.start_ts // 86400
            WHERE epoch(m.timestamp) >= w.start_ts
              AND epoch(m.timestamp) < w.start_ts + ?
            ORDER BY w.symbol, w.start_ts, m.timestamp
        """, [[str(path) for path in shards], WINDOWS[-1] * 60])

        def stream():
            while chunk := rows.fetchmany(8192):
                yield from chunk

        result = {}
        for key, group in groupby(stream(), key=lambda row: row[:2]):
            day, opening, freeze_close = wanted[key]
            # Reject duplicate minutes, including duplicates at a cutoff.
            bars = [row[2:] for row in group]
            if len({bar[0] for bar in bars}) != len(bars):
                continue
            moves = window_moves(bars, opening, freeze_close)
            if moves:
                result[f"{key[0]}|{day}"] = moves
        return result


def opening_windows(root):
    archive = folder(root)
    shards = sorted(archive.glob("train-*.parquet"))
    if len(shards) != 10:
        return {"archive_available": False, "windows": {}}

    wanted = {}
    for day in first_analysis(root)["days"]:
        for match in day["matches"]:
            next_day = match["next_date"]
            if not next_day or match["next_open_pct"] is None:
                continue
            baseline = match["freeze_close"]
            start = (date.fromisoformat(next_day) - EPOCH).days * 86400 + OPEN_UTC_SECONDS
            wanted[(match["symbol"], start)] = (
                next_day, baseline * (1 + match["next_open_pct"] / 100), baseline,
            )
    if not wanted:
        return {"archive_available": True, "windows": {}}

    signature = sha256(repr((
        WINDOWS, sorted(wanted.items()),
        [(path.name, path.stat().st_size, path.stat().st_mtime_ns) for path in shards],
    )).encode()).hexdigest()
    cache = Path(root) / "core_opening_windows_v1.json"
    with FileLock(str(cache) + ".lock"):
        try:
            cached = json.loads(cache.read_text(encoding="utf8"))
            if cached["signature"] == signature:
                return cached["report"]
        except (OSError, ValueError, KeyError, TypeError):
            pass
        report = {"archive_available": True, "windows": _scan(shards, wanted)}
        save(cache, {"signature": signature, "report": report})
        return report
