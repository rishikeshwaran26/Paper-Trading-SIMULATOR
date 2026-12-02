"""Rank NSE EQ symbols by the consistency and size of their intraday ranges."""

import csv
from collections import defaultdict
from datetime import date
from math import isfinite
from pathlib import Path
from statistics import fmean, median, pstdev

from engine.top_gainers import _trading_days


def analyze(root: str, start: date, end: date, *, limit: int = 25,
            min_sessions: int = 5) -> dict:
    if start > end:
        raise ValueError("Start date must be on or before end date")
    if not 1 <= limit <= 500 or not 1 <= min_sessions:
        raise ValueError("Choose 1–500 results and at least one required session")

    cache = Path(root) / "bhavcopy_cache"
    ranges = defaultdict(list)
    sessions = 0
    data_through = None
    unreadable_sessions = 0
    for day in _trading_days(start, end, cache):
        daily = {}
        try:
            with (cache / f"{day.isoformat()}.csv").open(encoding="utf-8-sig", newline="") as stream:
                for row in csv.DictReader(stream):
                    if (row.get("SERIES") or "").strip().upper() != "EQ":
                        continue
                    symbol = (row.get("SYMBOL") or "").strip().upper()
                    try:
                        high, low = float(row["HIGH_PRICE"]), float(row["LOW_PRICE"])
                    except (KeyError, TypeError, ValueError):
                        continue
                    if not (symbol and isfinite(high) and isfinite(low) and high >= low > 0):
                        continue
                    movement = (high - low) / low * 100
                    if not isfinite(movement):
                        continue
                    prices = (high, low, movement)
                    # Identical duplicates count once. Conflicting valid rows
                    # leave this symbol-day ambiguous and are excluded.
                    if daily.setdefault(symbol, prices) != prices:
                        daily[symbol] = None
        except (OSError, UnicodeError, csv.Error):
            unreadable_sessions += 1
            continue
        valid = [(symbol, prices[2]) for symbol, prices in daily.items() if prices is not None]
        if not valid:
            unreadable_sessions += 1
            continue
        sessions += 1
        data_through = day.isoformat()
        for symbol, movement in valid:
            ranges[symbol].append(movement)

    rows = []
    insufficient = 0
    for symbol, values in ranges.items():
        count = len(values)
        if count < min_sessions:
            insufficient += 1
            continue
        values.sort()
        rows.append({
            "symbol": symbol,
            "lower_quartile": values[(count - 1) // 4],
            "variation": pstdev(values),
            "median": median(values),
            "average": fmean(values),
            "trading_days": count,
            "coverage_pct": count / sessions * 100,
        })
    # Ignore floating-point noise when comparing mathematically equal scores.
    rows.sort(key=lambda row: (-round(row["lower_quartile"], 10),
                               round(row["variation"], 10),
                               -round(row["median"], 10), row["symbol"]))
    return {
        "start": start.isoformat(), "end": end.isoformat(),
        "data_through": data_through, "sessions": sessions,
        "unreadable_sessions": unreadable_sessions, "insufficient": insufficient,
        "eligible": len(rows),
        "rows": [dict(row, rank=rank) for rank, row in enumerate(rows[:limit], 1)],
    }
