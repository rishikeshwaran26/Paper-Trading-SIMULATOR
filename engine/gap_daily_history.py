"""Summarize the daily-only history predating the one-minute archive."""
from pathlib import Path

from engine.gap_study import manifest, scan


def daily_history(root):
    calendar = sorted({row["date"] for row in manifest(root, "calendar")})
    history = []
    for year in (2019, 2020, 2021):
        start, end = f"{year}-01-01", f"{year}-12-31"
        sessions = sum(start <= day <= end for day in calendar[1:])
        result = scan(root, Path(root)/"bhavcopy_cache", start, end, cached_only=True)
        signals = [e for e in result["events"] if e["signal"]]
        history.append(dict(year=year, pairs=sessions-len(result["missing"]), calendarPairs=sessions,
                            signals=len(signals), dropOne=sum(e["drop"] >= 1 for e in signals),
                            dropTwo=sum(e["drop"] >= 2 for e in signals)))
    return history
