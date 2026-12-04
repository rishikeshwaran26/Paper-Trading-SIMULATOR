"""2025 upper-circuit candidates from cached NSE data."""

import csv
from datetime import date, timedelta
from math import isfinite
from pathlib import Path

from engine.week52 import FROZEN_TOLERANCE

# NSE/CMTR/65587 holidays, excluding October 21's live Muhurat session.
HOLIDAYS_2025 = {
    "2025-02-26", "2025-03-14", "2025-03-31", "2025-04-10", "2025-04-14",
    "2025-04-18", "2025-05-01", "2025-08-15", "2025-08-27", "2025-10-02",
    "2025-10-22", "2025-11-05", "2025-12-25",
}
BUDGET_SESSION = date(2025, 2, 1)  # NSE/CMTR/65729
CALENDAR_2025 = tuple(date(2025, 1, 1) + timedelta(days=i) for i in range(365))
SESSIONS = tuple(day.isoformat() for day in CALENDAR_2025
                 if (day.weekday() < 5 and day.isoformat() not in HOLIDAYS_2025)
                 or day == BUDGET_SESSION)
NEXT_SESSIONS = (*SESSIONS[1:], "2026-01-01")
TARGET_PCT = 20
NEXT_PRICE_FIELDS = {
    "next_open_pct": "OPEN_PRICE",
    "next_high_pct": "HIGH_PRICE",
    "next_low_pct": "LOW_PRICE",
    "next_close_pct": "CLOSE_PRICE",
}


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
                    for field in ("next_open_pct", "next_close_pct"):
                        try:
                            price = float(row[NEXT_PRICE_FIELDS[field]])
                        except (KeyError, TypeError, ValueError):
                            continue
                        if isfinite(price) and low <= price <= high:
                            ranges[symbol][field] = (price - baseline) / baseline * 100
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
            match.update(dict.fromkeys(NEXT_PRICE_FIELDS))
            match["next_date"] = next_day
            match.update(next_ranges.get(symbol, {}))
        unique_symbols.update(matches)
        days.append({"date": day, "available": available,
                     "count": len(matches) if available else None,
                     "matches": [matches[symbol] for symbol in sorted(matches)]})
    return {"start": SESSIONS[0], "end": SESSIONS[-1], "days": days,
            "unique_count": len(unique_symbols),
            "total_count": sum(day["count"] or 0 for day in days),
            "target_pct": TARGET_PCT, "tolerance": FROZEN_TOLERANCE}
