"""Full-session timing research for Core freeze candidates."""
from datetime import date
from functools import lru_cache
from hashlib import sha256
import os
from pathlib import Path
from zipfile import BadZipFile

import duckdb
from filelock import FileLock
import numpy as np

from engine.core_intraday import EPOCH, OPEN_UTC_SECONDS
from engine.core_report import first_analysis
from engine.gap_evaluation import folder

MINUTES = 375
GAPS = {"5-10": (5, 10), "1-20": (1, 20), "1-2": (1, 2)}
CAPS = ("all", "Large Cap", "Mid Cap", "Small Cap")
PERIODS = ("all", "pre2026", "2026")
DROP_WINDOWS = (1, 2, 3, 5, 10, 15)


def _load_prices(root, shards):
    candidates = []
    for day in first_analysis(str(root))["days"]:
        for match in day["matches"]:
            gap = match["main_open_gap_pct"]
            if gap is None or not 1 < gap < 20:
                continue
            session = match["next_date"]
            start = (date.fromisoformat(session) - EPOCH).days * 86400 + OPEN_UTC_SECONDS
            opening = round(match["freeze_close"] * (1 + match["next_open_pct"] / 100) * 100)
            candidates.append((match["symbol"], start, opening, session, gap, match["market_cap"] or ""))
    verified = []
    if candidates:
        with duckdb.connect() as db:
            db.execute("SET threads=3")
            db.execute("SET memory_limit='700MB'")
            db.execute("SET enable_progress_bar=false")
            db.execute("CREATE TABLE events(id INTEGER, symbol VARCHAR, ts BIGINT, opening BIGINT)")
            db.executemany("INSERT INTO events VALUES (?,?,?,?)", [
                (i, *event[:3]) for i, event in enumerate(candidates)])
            verified = db.execute("""
                WITH bars AS (
                    SELECT id, opening, epoch(m.timestamp)-ts AS offset_sec,
                           m.open::DOUBLE AS o, m.high::DOUBLE AS h,
                           m.low::DOUBLE AS l, m.close::DOUBLE AS c
                    FROM read_parquet(?) m JOIN events e ON m.symbol=e.symbol
                     AND epoch(m.timestamp)::BIGINT // 86400 = ts // 86400
                    WHERE epoch(m.timestamp)>=ts AND epoch(m.timestamp)<ts+22500
                )
                SELECT id, list(round(o*100)::BIGINT ORDER BY offset_sec),
                       list(round(l*100)::BIGINT ORDER BY offset_sec),
                       list(round(c*100)::BIGINT ORDER BY offset_sec)
                FROM bars GROUP BY id HAVING count(*)=375 AND count(DISTINCT offset_sec)=375
                  AND bool_and(offset_sec%60=0)
                  AND count(*) FILTER (WHERE isfinite(o) AND isfinite(h) AND isfinite(l)
                      AND isfinite(c) AND l>0 AND l<=least(o,c) AND h>=greatest(o,c)
                      AND o>0 AND c>0)=375
                  AND max(abs(o*100-opening)) FILTER (WHERE offset_sec=0)<0.5
                ORDER BY id
            """, [[str(path) for path in shards]]).fetchall()
    values = {
        "date": np.array([v[3] for v in candidates], dtype="U10"),
        "gap": np.array([v[4] for v in candidates], dtype=float),
        "cap": np.array([v[5] for v in candidates], dtype=str),
        "ids": np.array([v[0] for v in verified], dtype=int),
    }
    for column, field in enumerate(("open", "low", "close"), 1):
        values[field] = np.array([v[column] for v in verified], dtype=np.int64).reshape(-1, MINUTES)
    return values


@lru_cache(maxsize=2)
def _prices(root, signature, shards):
    cache = root / "core_time_analysis_v1.npz"
    with FileLock(str(cache) + ".lock"):
        if cache.exists():
            try:
                with np.load(cache, allow_pickle=False) as stored:
                    if stored["signature"].item() == signature:
                        return {key: stored[key] for key in ("date", "gap", "cap", "ids", "open", "low", "close")}
            except (BadZipFile, EOFError, KeyError, OSError, ValueError):
                pass  # Rebuild an incomplete local cache from its source files.
        values = _load_prices(root, shards)
        temp = cache.with_suffix(".tmp.npz")
        np.savez_compressed(temp, signature=signature, **values)
        os.replace(temp, cache)
        return values


def summarize(values, gap, cap, period):
    lower, upper = GAPS[gap]
    eligible = (values["gap"] > lower) & (values["gap"] < upper)
    if cap != "all":
        eligible &= values["cap"] == cap
    if period == "pre2026":
        eligible &= values["date"] < "2026"
    if period == "2026":
        eligible &= np.char.startswith(values["date"], "2026")
    mask = eligible[values["ids"]]
    total = int(mask.sum())
    report = {"available": True, "eligible": int(eligible.sum()), "total": total}
    if not total:
        return report
    dates = values["date"][values["ids"][mask]].tolist()
    op, low, close = (values[field][mask] for field in ("open", "low", "close"))
    opening = op[:, :1]
    dips = low < opening
    below = (close < opening).sum(axis=0)
    cumulative = np.logical_or.accumulate(dips, axis=1).sum(axis=0)
    drops = []
    for minutes in DROP_WINDOWS:
        delta = np.maximum(0, opening[:, 0] - low[:, :minutes].min(axis=1))
        pct = 100 * delta / opening[:, 0]
        drops.append({"minutes": minutes, "mean": float(pct.mean()), "median": float(np.median(pct)),
                      "one": int((100 * delta >= opening[:, 0]).sum()),
                      "two": int((100 * delta >= 2 * opening[:, 0]).sum())})
    # Each triangular row contains all possible starts for a single end minute.
    touch_counts, close_counts = [], []
    last_dip = np.full(total, -1)
    for end in range(MINUTES):
        last_dip[dips[:, end]] = end
        histogram = np.bincount(last_dip + 1, minlength=end + 2)
        touch_counts.append(histogram[:0:-1].cumsum()[::-1].tolist())
        close_counts.append((close[:, end, None] < op[:, :end+1]).sum(axis=0).tolist())
    return {**report, "start": min(dates), "end": max(dates), "drops": drops,
            "below": below.tolist(), "dipped": cumulative.tolist(),
            "window_touches": touch_counts, "window_closes": close_counts}


@lru_cache(maxsize=4)
def _report(root, signature, shards, gap, cap, period):
    return summarize(_prices(root, signature, shards), gap, cap, period)


def time_analysis(root, gap="5-10", cap="all", period="all"):
    if gap not in GAPS or cap not in CAPS or period not in PERIODS:
        raise ValueError("Select an available opening gap, market cap and period.")
    root = Path(root).resolve()
    shards = tuple(sorted(folder(root).glob("train-*.parquet")))
    if len(shards) != 10:
        return {"available": False}
    inputs = [*shards, *sorted((root / "bhavcopy_cache").glob("*.csv"))]
    amfi = root / "amfi_historical.csv"
    if amfi.exists():
        inputs.append(amfi)
    signature = sha256()
    for path in inputs:
        stat = path.stat()
        signature.update(repr((path.name, stat.st_size, stat.st_mtime_ns)).encode())
    return _report(root, signature.hexdigest(), shards, gap, cap, period)
