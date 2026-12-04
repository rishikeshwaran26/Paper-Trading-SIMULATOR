"""First-week January 2025 upper-circuit candidates from cached NSE data."""

import csv
from math import isfinite
from pathlib import Path

from engine.week52 import FROZEN_TOLERANCE

SESSIONS = ("2025-01-01", "2025-01-02", "2025-01-03", "2025-01-06", "2025-01-07")
NEXT_SESSIONS = (*SESSIONS[1:], "2025-01-08")
TARGET_PCT = 20


def _next_session_ranges(path: Path, matches: dict) -> dict:
    ranges = {}
    if not matches:
        return ranges
    try:
        with path.open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream):
                symbol = (row.get("SYMBOL") or "").strip().upper()
                if symbol not in matches or (row.get("SERIES") or "").strip().upper() != "EQ":
                    continue
                try:
                    high, low = float(row["HIGH_PRICE"]), float(row["LOW_PRICE"])
                except (KeyError, TypeError, ValueError):
                    continue
                if isfinite(high) and isfinite(low) and high >= low > 0:
                    baseline = matches[symbol]["freeze_close"]
                    ranges[symbol] = {
                        "next_high_pct": (high - baseline) / baseline * 100,
                        "next_low_pct": (low - baseline) / baseline * 100,
                    }
    except (OSError, UnicodeError, csv.Error):
        return {}
    return ranges


def first_analysis(root: str) -> dict:
    days = []
    unique_symbols = set()
    cache = Path(root) / "bhavcopy_cache"
    for day, next_day in zip(SESSIONS, NEXT_SESSIONS):
        path = cache / f"{day}.csv"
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
                                           "close_pct": close_pct, "freeze_close": close}
        except (OSError, UnicodeError, csv.Error):
            available = False
            matches.clear()
        next_ranges = _next_session_ranges(cache / f"{next_day}.csv", matches)
        for symbol, match in matches.items():
            match.update({"next_date": next_day, "next_high_pct": None, "next_low_pct": None})
            match.update(next_ranges.get(symbol, {}))
        unique_symbols.update(matches)
        days.append({"date": day, "available": available,
                     "count": len(matches) if available else None,
                     "matches": [matches[symbol] for symbol in sorted(matches)]})
    return {"start": SESSIONS[0], "end": SESSIONS[-1], "days": days,
            "unique_count": len(unique_symbols),
            "total_count": sum(day["count"] or 0 for day in days),
            "target_pct": TARGET_PCT, "tolerance": FROZEN_TOLERANCE}
