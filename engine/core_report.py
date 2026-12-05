"""Upper-circuit candidates across the locally cached NSE years."""

import csv
from datetime import date, timedelta
from decimal import Decimal
from functools import lru_cache
from math import ceil, isfinite
from pathlib import Path

from engine.amfi_historical import load_amfi_dataset
from engine.week52 import FROZEN_TOLERANCE

# NSE/CMTR/65587 holidays, excluding October 21's live Muhurat session.
HOLIDAYS_2025 = {
    "2025-02-26", "2025-03-14", "2025-03-31", "2025-04-10", "2025-04-14",
    "2025-04-18", "2025-05-01", "2025-08-15", "2025-08-27", "2025-10-02",
    "2025-10-22", "2025-11-05", "2025-12-25",
}
BUDGET_SESSION = date(2025, 2, 1)  # NSE/CMTR/65729
CALENDAR_2025 = tuple(date(2025, 1, 1) + timedelta(days=i) for i in range(365))
SESSIONS_2025 = tuple(day.isoformat() for day in CALENDAR_2025
                      if (day.weekday() < 5 and day.isoformat() not in HOLIDAYS_2025)
                      or day == BUDGET_SESSION)
TARGET_PCT = 20
NEXT_PRICE_FIELDS = {
    "next_open_pct": "OPEN_PRICE",
    "next_high_pct": "HIGH_PRICE",
    "next_low_pct": "LOW_PRICE",
    "next_close_pct": "CLOSE_PRICE",
}
OPEN_GAP_MULTIPLIER = Decimal("1.05")
OPEN_GAP_CEILING = Decimal("1.10")


def _next_session_ranges(path: Path, matches: dict, *, check_previous_close: bool) -> dict:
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
                    baseline = matches[symbol]["freeze_close"]
                    if check_previous_close and not abs(float(row["PREV_CLOSE"]) - baseline) <= 0.005:
                        continue
                except (KeyError, TypeError, ValueError):
                    continue
                if isfinite(high) and isfinite(low) and high >= low > 0:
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
                            if field == "next_open_pct":
                                opening, freeze_close = Decimal(str(price)), Decimal(str(baseline))
                                # Calculate from decimal prices so exact whole-percent gaps
                                # compare equally to the table's integer endpoints.
                                gap_pct = (opening - freeze_close) * 100 / freeze_close
                                ranges[symbol]["main_open_gap_pct"] = float(gap_pct)
                                five_pct_open = freeze_close * OPEN_GAP_MULTIPLIER
                                ten_pct_open = freeze_close * OPEN_GAP_CEILING
                                above_five = opening > five_pct_open
                                ranges[symbol]["opens_above_five_pct"] = above_five
                                ranges[symbol]["opens_below_five_pct"] = opening < five_pct_open
                                ranges[symbol]["opens_above_ten_pct"] = opening > ten_pct_open
                                ranges[symbol]["opens_five_to_ten_pct"] = (
                                    above_five and opening <= ten_pct_open
                                )
                                if ranges[symbol]["opens_five_to_ten_pct"]:
                                    ranges[symbol]["open_gap_ceiling"] = ceil(gap_pct)
    except (OSError, UnicodeError, csv.Error):
        return {}
    return ranges


def first_analysis(root: str) -> dict:
    cache = (Path(root) / "bhavcopy_cache").resolve()
    files = []
    for path in cache.glob("*.csv"):
        try:
            session = date.fromisoformat(path.stem).isoformat()
            if session != path.stem:
                continue
            stat = path.stat()
        except (ValueError, OSError):
            continue
        files.append((session, stat.st_mtime_ns, stat.st_size))
    report = _build_report(cache, tuple(sorted(files)))
    amfi = load_amfi_dataset(str(cache.parent / "amfi_historical.csv"))
    days = [
        {
            **day,
            "matches": [
                {**match, "market_cap": amfi.classification(match["symbol"], day["date"])}
                for match in day["matches"]
            ],
        }
        for day in report["days"]
    ]
    return {**report, "days": days, "market_cap_available": bool(amfi.periods)}


@lru_cache(maxsize=2)
def _build_report(cache: Path, files: tuple) -> dict:
    cached_sessions = {session for session, _, _ in files}
    sessions = set(cached_sessions)
    if any(day.startswith("2025-") for day in sessions):
        sessions.update(SESSIONS_2025)
    sessions = sorted(sessions)
    days = []
    unique_symbols = set()
    for day, next_day in zip(sessions, [*sessions[1:], None]):
        known_calendar = day in SESSIONS_2025
        if day == "2025-12-31":
            next_day = "2026-01-01"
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
        next_ranges = (_next_session_ranges(cache / f"{next_day}.csv", matches,
                                            check_previous_close=not known_calendar)
                       if next_day else {})
        for symbol, match in matches.items():
            match.update(dict.fromkeys(NEXT_PRICE_FIELDS))
            match["opens_above_five_pct"] = None
            match["opens_below_five_pct"] = None
            match["opens_above_ten_pct"] = None
            match["opens_five_to_ten_pct"] = None
            match["open_gap_ceiling"] = None
            match["main_open_gap_pct"] = None
            match["next_date"] = next_day
            match.update(next_ranges.get(symbol, {}))
        unique_symbols.update(matches)
        days.append({"date": day, "available": available,
                     "count": len(matches) if available else None,
                     "matches": [matches[symbol] for symbol in sorted(matches)]})
    return {"start": sessions[0] if sessions else None, "end": sessions[-1] if sessions else None, "days": days,
            "unique_count": len(unique_symbols),
            "total_count": sum(day["count"] or 0 for day in days),
            "target_pct": TARGET_PCT, "tolerance": FROZEN_TOLERANCE}
