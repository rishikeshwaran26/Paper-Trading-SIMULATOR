"""First-week January 2025 upper-circuit candidates from cached NSE data."""

import csv
from math import isfinite
from pathlib import Path

from engine.week52 import FROZEN_TOLERANCE

SESSIONS = ("2025-01-01", "2025-01-02", "2025-01-03", "2025-01-06", "2025-01-07")
TARGET_PCT = 20


def first_analysis(root: str) -> dict:
    days = []
    unique_symbols = set()
    for day in SESSIONS:
        path = Path(root) / "bhavcopy_cache" / f"{day}.csv"
        matches = {}
        available = False
        try:
            with path.open(encoding="utf-8-sig", newline="") as stream:
                for row in csv.DictReader(stream):
                    if (row.get("SERIES") or "").strip().upper() != "EQ":
                        continue
                    symbol = (row.get("SYMBOL") or "").strip().upper()
                    try:
                        previous, high, close = (
                            float(row[key]) for key in ("PREV_CLOSE", "HIGH_PRICE", "CLOSE_PRICE")
                        )
                    except (KeyError, TypeError, ValueError):
                        continue
                    if not (symbol and all(map(isfinite, (previous, high, close)))
                            and previous > 0 and high >= close > 0):
                        continue
                    available = True
                    high_pct = (high - previous) / previous * 100
                    close_pct = (close - previous) / previous * 100
                    distances = (abs(high_pct - TARGET_PCT), abs(close_pct - TARGET_PCT),
                                 high_pct - close_pct)
                    if round(max(distances), 10) <= FROZEN_TOLERANCE:
                        matches[symbol] = {"symbol": symbol, "high_pct": high_pct,
                                           "close_pct": close_pct}
        except (OSError, UnicodeError, csv.Error):
            available = False
            matches.clear()
        unique_symbols.update(matches)
        days.append({"date": day, "available": available,
                     "count": len(matches) if available else None,
                     "matches": [matches[symbol] for symbol in sorted(matches)]})
    return {"start": SESSIONS[0], "end": SESSIONS[-1], "days": days,
            "unique_count": len(unique_symbols),
            "total_count": sum(day["count"] or 0 for day in days),
            "target_pct": TARGET_PCT, "tolerance": FROZEN_TOLERANCE}
