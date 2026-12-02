"""Top percentage gainers from the application's cached NSE bhavcopy data."""

from __future__ import annotations

import csv
from datetime import date, timedelta
from pathlib import Path

from engine.amfi_historical import load_amfi_dataset


def _trading_days(start: date, end: date, cache_dir: Path) -> list[date]:
    days = []
    for path in cache_dir.glob("*.csv"):
        try:
            day = date.fromisoformat(path.stem)
        except ValueError:
            continue
        if start <= day <= end:
            days.append(day)
    return sorted(days)


def _read_prices(path: Path) -> dict[str, dict[str, float]]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        output = {}
        for row in reader:
            if row.get("SERIES", "").strip().upper() != "EQ":
                continue
            symbol = row.get("SYMBOL", "").strip().upper()
            try:
                close = float(row["CLOSE_PRICE"])
                high = float(row["HIGH_PRICE"])
                low = float(row["LOW_PRICE"])
            except (KeyError, TypeError, ValueError):
                continue
            if symbol and close > 0 and high >= low > 0:
                output[symbol] = {"close": close, "high": high, "low": low}
        return output


def analyze(root: str, start: date, end: date, *, cap: str = "all", limit: int = 25,
            min_trading_days: int = 1) -> dict:
    if start > end:
        raise ValueError("Start date must be on or before end date")
    if cap not in {"all", "large", "mid", "small"}:
        raise ValueError("Cap must be all, large, mid, or small")
    if not 1 <= limit <= 500:
        raise ValueError("Result limit must be between 1 and 500")
    if not 1 <= min_trading_days <= 1000:
        raise ValueError("Minimum trading days must be between 1 and 1000")

    cache = Path(root) / "bhavcopy_cache"
    days = _trading_days(start, end, cache)
    by_symbol: dict[str, list[tuple[date, dict[str, float]]]] = {}
    for day in days:
        path = cache / f"{day.isoformat()}.csv"
        try:
            daily = _read_prices(path)
        except (OSError, UnicodeError, csv.Error):
            continue
        for symbol, prices in daily.items():
            by_symbol.setdefault(symbol, []).append((day, prices))

    amfi = load_amfi_dataset().records
    rows = []
    for symbol, observations in by_symbol.items():
        if len(observations) < min_trading_days:
            continue
        first_day, first = observations[0]
        last_day, last = observations[-1]
        if first["close"] <= 0:
            continue
        category = next((record["classification"] for record in amfi.get(symbol, ())
                         if record["effective_start"] <= end.isoformat() <= record["effective_end"]), None)
        cap_name = {"Large Cap": "large", "Mid Cap": "mid", "Small Cap": "small"}.get(category)
        if cap != "all" and cap_name != cap:
            continue
        rows.append({
            "symbol": symbol,
            "start_date": first_day.isoformat(),
            "start_close": first["close"],
            "end_date": last_day.isoformat(),
            "end_close": last["close"],
            "change_pct": (last["close"] - first["close"]) / first["close"] * 100,
            "trading_days": len(observations),
            "market_cap": cap_name or "unknown",
        })
    rows.sort(key=lambda row: (-row["change_pct"], row["symbol"]))
    for rank, row in enumerate(rows[:limit], 1):
        row["rank"] = rank
    return {"start": start.isoformat(), "end": end.isoformat(), "sessions": len(days),
            "eligible": len(rows), "rows": rows[:limit], "source": "Local NSE bhavcopy cache"}
