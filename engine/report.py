"""Read-only coverage information for the data available to the application."""

import csv
from datetime import date, datetime, timezone
from pathlib import Path

from engine.gap_study import manifest


def _daily_coverage(root: str) -> dict:
    directory = Path(root) / "bhavcopy_cache"
    sessions = []
    symbols_by_day = {}
    stocks_by_day = {}
    for path in directory.glob("*.csv"):
        try:
            session = date.fromisoformat(path.stem)
        except ValueError:
            continue
        try:
            with path.open(encoding="utf-8-sig", newline="") as stream:
                rows = list(csv.DictReader(stream))
            symbols = {row.get("SYMBOL", "").strip().upper() for row in rows if row.get("SYMBOL")}
            stocks = {
                row.get("SYMBOL", "").strip().upper()
                for row in rows
                if row.get("SYMBOL") and row.get("SERIES", "").strip().upper() == "EQ"
            }
        except (OSError, UnicodeError, csv.Error):
            continue
        if not symbols:
            continue
        sessions.append(session)
        symbols_by_day[session] = len(symbols)
        stocks_by_day[session] = len(stocks)
    sessions.sort()
    if not sessions:
        return {
            "id": "daily",
            "label": "Daily market data",
            "status": "unavailable",
            "start": None,
            "latest": None,
            "sessions": 0,
            "instruments_latest": 0,
            "stocks_latest": 0,
            "source": "Local NSE bhavcopy cache",
        }
    latest = sessions[-1]
    return {
        "id": "daily",
        "label": "Daily market data",
        "status": "available",
        "start": sessions[0].isoformat(),
        "latest": latest.isoformat(),
        "sessions": len(sessions),
        "instruments_latest": symbols_by_day[latest],
        "stocks_latest": stocks_by_day[latest],
        "source": "Local NSE bhavcopy cache",
    }


def _minute_coverage(root: str) -> dict:
    try:
        symbols = [row for row in manifest(root, "symbols") if int(row.get("minute_rows") or 0) > 0]
        calendar = sorted(row["date"] for row in manifest(root, "calendar"))
    except (OSError, ValueError, KeyError):
        symbols, calendar = [], []
    if not symbols or not calendar:
        return {
            "id": "minute",
            "label": "Historical one-minute data",
            "status": "unavailable",
            "start": None,
            "latest": None,
            "sessions": 0,
            "instruments": 0,
            "stocks": 0,
            "source": "Pinned Indian Stock Market Minute Data archive",
        }
    starts = [row.get("minute_first", "")[:10] for row in symbols if row.get("minute_first")]
    ends = [row.get("minute_last", "")[:10] for row in symbols if row.get("minute_last")]
    start, latest = min(starts), max(ends)
    sessions = sum(start <= day <= latest for day in calendar)
    return {
        "id": "minute",
        "label": "Historical one-minute data",
        "status": "available",
        "start": start,
        "latest": latest,
        "sessions": sessions,
        "instruments": len(symbols),
        "stocks": sum(row.get("type", "").strip().upper() == "EQ" for row in symbols),
        "source": "Pinned Indian Stock Market Minute Data archive",
    }


def coverage(root: str) -> dict:
    sources = [_daily_coverage(root), _minute_coverage(root)]
    dates = [d for source in sources for d in (source["start"], source["latest"]) if d]
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "as_of": date.today().isoformat(),
        "start": min(dates) if dates else None,
        "latest": max(dates) if dates else None,
        "sources": sources,
        "stock_universe": {
            "daily_latest": next((s["stocks_latest"] for s in sources if s["id"] == "daily"), 0),
            "minute": next((s["stocks"] for s in sources if s["id"] == "minute"), 0),
            "minute_instruments": next((s["instruments"] for s in sources if s["id"] == "minute"), 0),
        },
    }
