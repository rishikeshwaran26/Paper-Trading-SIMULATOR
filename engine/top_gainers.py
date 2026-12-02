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
            include_prior: bool = False) -> dict:
    if cap not in {"all", "large", "mid", "small"}:
        raise ValueError("Cap must be all, large, mid, or small")
    if not 1 <= limit <= 500:
        raise ValueError("Result limit must be between 1 and 500")

    cache = Path(root) / "bhavcopy_cache"
    if start > end:
        raise ValueError("Start date must be on or before end date")
    days = _trading_days(start, end, cache)
    prior_day = None
    if include_prior:
        prior_candidates = _trading_days(date.min, start - timedelta(days=1), cache)
        prior_day = prior_candidates[-1] if prior_candidates else None
    by_symbol: dict[str, list[tuple[date, dict[str, float]]]] = {}
    data_through = None
    read_days = ([prior_day] if prior_day else []) + days
    for day in read_days:
        path = cache / f"{day.isoformat()}.csv"
        try:
            daily = _read_prices(path)
        except (OSError, UnicodeError, csv.Error):
            continue
        if daily:
            data_through = day.isoformat()
        # A prior session is used only as the baseline. It must not count as
        # an in-period trading session in the returned metadata.
        if prior_day and day == prior_day:
            for symbol, prices in daily.items():
                by_symbol.setdefault(symbol, []).append((day, prices))
            continue
        for symbol, prices in daily.items():
            by_symbol.setdefault(symbol, []).append((day, prices))

    amfi = load_amfi_dataset().records
    rows = []
    for symbol, observations in by_symbol.items():
        if prior_day and observations and observations[0][0] == prior_day:
            if len(observations) < 2:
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
            "data_through": data_through,
            "eligible": len(rows), "rows": rows[:limit], "source": "Local NSE bhavcopy cache"}


def overall_range(root: str) -> tuple[date, date] | None:
    days = _trading_days(date.min, date.max, Path(root) / "bhavcopy_cache")
    return (days[0], days[-1]) if days else None


def latest_movers(root: str, offset: int = 0) -> dict:
    cache = Path(root) / "bhavcopy_cache"
    days = _trading_days(date.min, date.max, cache)
    if not days:
        return {"date": None, "rows": []}
    if offset < 0 or offset >= len(days):
        return {"date": None, "rows": []}
    latest = days[-1 - offset]
    previous = next((day for day in reversed(days[:len(days) - 1 - offset]) if day < latest), None)
    if previous is None:
        return {"date": latest.isoformat(), "rows": []}
    try:
        previous_prices = _read_prices(cache / f"{previous.isoformat()}.csv")
        latest_prices = _read_prices(cache / f"{latest.isoformat()}.csv")
    except (OSError, UnicodeError, csv.Error):
        return {"date": latest.isoformat(), "rows": []}
    rows = []
    for symbol, current in latest_prices.items():
        prior = previous_prices.get(symbol)
        if not prior or prior["close"] <= 0:
            continue
        rows.append({"symbol": symbol, "change_pct": (current["close"]-prior["close"])/prior["close"]*100})
    rows.sort(key=lambda row: (-row["change_pct"], row["symbol"]))
    return {"date": latest.isoformat(), "rows": rows[:5]}
