"""NSE's official daily "bhavcopy" — the whole exchange's OHLCV in one file.

Why this exists, alongside the yfinance-backed BacktestData
-------------------------------------------------------------
The backtest/band-study replays a DATE RANGE across the WHOLE exchange
(~2,000 symbols). Doing that via yfinance means ~20 batched per-symbol
requests — Yahoo's unofficial endpoint throttles under that kind of repeated
load (verified: a 200-symbol batch dropped to 22% success after a day of
heavy use). NSE's bhavcopy is the opposite shape: ONE HTTP request per
TRADING DAY returns every listed stock's full day (open/high/low/close/prev
close/volume) at once — a month of data is ~20 requests total, not ~2,000,
and it's the exchange's own authoritative file rather than a third-party
scrape.

This module implements the same `BacktestData` protocol (see engine/backtest.py)
so it's a drop-in replacement for YFinanceBacktestData — nothing in the
scan/walk-forward logic needs to change, only which provider is passed in.

Known limitation, on purpose left unfixed here
------------------------------------------------
Bhavcopy prices are NOT split/bonus-adjusted (yfinance's are, via
auto_adjust=True). A stock that split 1:5 during the date range will show a
mechanical ~80% "crash" in raw bhavcopy that never really happened. This
module does not correct for that — the caller (the band-study scan) is
expected to cross-check any qualifying touch against yfinance's adjusted
price for the same date and discard/flag ones that disagree sharply, since
that divergence IS the signal that something mechanical (not a real market
move) happened. Keeping that check at the call site, not here, is deliberate:
this module's only job is "what NSE's own tape says," unmodified.
"""

from __future__ import annotations

import csv
import io
import math
import os
import tempfile
from pathlib import Path
from datetime import date, datetime, timedelta

NSE_BHAVCOPY_URL = "https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_{ddmmyyyy}.csv"

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/122.0 Safari/537.36"
    ),
    "Accept": "text/csv,application/csv,*/*",
}


def _cache_path(cache_dir: str, d: date) -> str:
    return os.path.join(cache_dir, f"{d.isoformat()}.csv")


class BhavcopyUnavailable(Exception):
    """A required date is unresolved and must interrupt a trading-day window."""

    def __init__(self, status: str):
        super().__init__(status)
        self.status = status


def _validated_rows(text: str, requested: date, *, from_archive: bool) -> list[dict]:
    """A valid matching file takes precedence even on special weekend sessions."""
    eq = []
    dates = set()
    symbols = set()
    try:
        reader = csv.DictReader(io.StringIO(text), strict=True)
        for raw in reader:
            row = {k.strip(): v.strip() for k, v in raw.items()}
            dates.add(row["DATE1"])
            if row["SERIES"].upper() != "EQ":
                continue
            symbol = row["SYMBOL"].upper()
            if not symbol or symbol in symbols:
                raise ValueError("missing or duplicate symbol")
            symbols.add(symbol)
            prices = [float(row[k]) for k in ("OPEN_PRICE", "HIGH_PRICE", "LOW_PRICE", "CLOSE_PRICE")]
            previous = float(row["PREV_CLOSE"])
            volume = float(row["TTL_TRD_QNTY"])
            if (not all(math.isfinite(x) and x > 0 for x in prices)
                    or not math.isfinite(previous) or previous < 0
                    or not volume.is_integer() or volume < 0):
                raise ValueError("invalid daily bar")
            op, high, low, close = prices
            if low > min(op, close) or high < max(op, close):
                raise ValueError("inconsistent daily bar")
            eq.append(row)
        if not eq or len(dates) != 1:
            raise ValueError("empty or mixed-date file")
        actual = datetime.strptime(dates.pop(), "%d-%b-%Y").date()
    except (KeyError, AttributeError, ValueError, csv.Error) as exc:
        raise BhavcopyUnavailable("DATA_INVALID") from exc
    if actual == requested:
        return eq
    # A stale payload on an ordinary weekday could be a publication error.
    # Use the archive's prior-session response only on regular closure dates.
    regular_closure = requested.weekday() >= 5 or (requested.month, requested.day) in {
        (1, 26), (8, 15), (10, 2),
    }
    if from_archive and regular_closure and 0 < (requested - actual).days <= 7:
        return []
    raise BhavcopyUnavailable("DATA_INVALID")


def _parse_bhavcopy_csv(text: str, requested_date: date) -> list[dict] | None:
    try:
        return _validated_rows(text, requested_date, from_archive=True) or None
    except BhavcopyUnavailable:
        return None


def _write_cache(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode="w",
                                     newline="", encoding="utf-8") as f:
        tmp = Path(f.name)
        try:
            if rows:
                writer = csv.DictWriter(f, fieldnames=rows[0].keys())
                writer.writeheader()
                writer.writerows(rows)
            else:
                f.write("NON_TRADING_DAY")
        except BaseException:
            f.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def _read_day(cache_dir: str, d: date, force_refresh: bool = False) -> list[dict]:
    import requests

    path = Path(_cache_path(cache_dir, d))
    marker = Path(str(path) + ".empty")
    if not force_refresh:
        try:
            if path.exists():
                return _validated_rows(path.read_text(encoding="utf-8-sig"), d, from_archive=False)
            if marker.exists() and marker.read_bytes() == b"NON_TRADING_DAY":
                return []
        except (OSError, UnicodeError) as exc:
            raise BhavcopyUnavailable("DATA_INVALID") from exc
    if d > date.today():
        raise BhavcopyUnavailable("DOWNLOAD_FAILED")
    try:
        response = requests.get(NSE_BHAVCOPY_URL.format(ddmmyyyy=d.strftime("%d%m%Y")),
                                headers=_HEADERS, timeout=20)
        response.raise_for_status()
    except (requests.RequestException, OSError) as exc:
        raise BhavcopyUnavailable("DOWNLOAD_FAILED") from exc
    rows = _validated_rows(response.text, d, from_archive=True)
    _write_cache(path if rows else marker, rows)
    return rows


def fetch_day(cache_dir: str, d: date, force_refresh: bool = False) -> list[dict] | None:
    """Compatibility interface for quote history, calendar warmup and CSV export."""
    if not force_refresh and os.path.isfile(_cache_path(cache_dir, d) + ".empty") and not os.path.isfile(_cache_path(cache_dir, d)):
        return None
    try:
        return _read_day(cache_dir, d, force_refresh) or None
    except BhavcopyUnavailable:
        return None


class NSEBhavcopyData:
    """BacktestData backed by NSE's own daily bhavcopy files — see module
    docstring for why this exists alongside YFinanceBacktestData."""

    def __init__(self, cache_dir: str):
        self.cache_dir = cache_dir

    def history(self, tickers: list[str], start: date, end: date) -> dict[str, list[dict]]:
        wanted = set(t.strip().upper() for t in tickers)
        out: dict[str, list[dict]] = {t: [] for t in wanted}

        d = start
        while d <= end:
            rows = fetch_day(self.cache_dir, d)
            if rows:
                for row in rows:
                    sym = row.get("SYMBOL", "").strip().upper()
                    if sym not in wanted:
                        continue
                    try:
                        out[sym].append(
                            {
                                "date": d.isoformat(),
                                "open": float(row["OPEN_PRICE"]),
                                "high": float(row["HIGH_PRICE"]),
                                "low": float(row["LOW_PRICE"]),
                                "close": float(row["CLOSE_PRICE"]),
                                "prev_close": float(row["PREV_CLOSE"]),
                                "volume": int(float(row["TTL_TRD_QNTY"])),
                            }
                        )
                    except (KeyError, ValueError):
                        continue
            d += timedelta(days=1)

        return {sym: bars for sym, bars in out.items() if bars}

    def full_day(self, d: date) -> list[dict]:
        """Every EQ-series row for one day, shaped like history()'s per-bar
        dicts plus `symbol`/`name` — used by the band-study scan to read the
        WHOLE market for a day at once instead of one symbol at a time."""
        rows = _read_day(self.cache_dir, d)
        return [
            {
                "symbol": row["SYMBOL"].upper(),
                "date": d.isoformat(),
                "open": float(row["OPEN_PRICE"]),
                "high": float(row["HIGH_PRICE"]),
                "low": float(row["LOW_PRICE"]),
                "close": float(row["CLOSE_PRICE"]),
                "prev_close": float(row["PREV_CLOSE"]),
                "volume": int(float(row["TTL_TRD_QNTY"])),
            }
            for row in rows
        ]
