"""Tests for PREV CLOSE correctness in the Band Study data flow.

PREV CLOSE represents the percentage change for the trading day immediately
before the touch date relative to the trading day before that:
    ((previous trading day’s close − the trading day before that close) / the trading day before that close) * 100

Example:
    If the prior trading day closed at ₹20 and the close before it was ₹18, show +11.11%.

Actual previous trading sessions must be used (not calendar days, skipping weekends and exchange holidays).
If required historical close data is unavailable, it is null ("—"), without assuming 0 or estimating.
"""

from __future__ import annotations

from datetime import date, timedelta
import pytest

from engine.backtest import (
    BandTouch,
    FollowDay,
    _build_before_days,
    scan_band_touches,
    scan_band_touches_bhavcopy,
)


# ---------------------------------------------------------------------------
# Minimal fake providers (mirroring test_next_open.py)
# ---------------------------------------------------------------------------

class FakeBhav:
    def __init__(self, days: dict):
        self.days = days

    def full_day(self, d: date) -> list:
        return self.days.get(d.isoformat(), [])


class FakeOhlcData:
    def __init__(self, bars: dict):
        self.bars = bars

    def history(self, tickers, start, end):
        out = {}
        for t in tickers:
            if t not in self.bars:
                continue
            out[t] = [b for b in self.bars[t] if start.isoformat() <= b["date"] <= end.isoformat()]
        return out


def _brow(symbol, o, h, lo, c, prev, v=200_000):
    return {"symbol": symbol, "open": o, "high": h, "low": lo, "close": c, "prev_close": prev, "volume": v}


def _bar(d, o, h, lo, c, v=200_000):
    return {"date": d.isoformat(), "open": o, "high": h, "low": lo, "close": c, "volume": v}


def calculate_prev_close_pct(t: BandTouch) -> float | None:
    """Helper mirroring the frontend prevClosePct logic."""
    d1 = next((d for d in t.before_days if d.offset == -1), None)
    d2 = next((d for d in t.before_days if d.offset == -2), None)
    prev_close = d1.close if d1 else t.prev_close
    prior_close = d2.close if d2 else None
    if prev_close is None or prior_close is None or prior_close <= 0:
        return None
    return round(((prev_close - prior_close) / prior_close) * 100, 2)


# ---------------------------------------------------------------------------
# 1. Calculation tests (Formula & Example)
# ---------------------------------------------------------------------------

def test_prev_close_formula_example():
    """Example from specification: prior closed at ₹20, close before that was ₹18 -> +11.11%."""
    touch = BandTouch(
        symbol="X", name="X", date="2026-01-06", direction="up",
        prev_close=20.0, high=24.0, low=19.5, touch_pct=20.0, close=22.0, close_pct=10.0, volume=1000,
        before_days=[
            FollowDay(offset=-1, date="2026-01-05", open=19.0, high=21.0, low=18.5, close=20.0, pct_from_touch=-9.09, pct_from_prev_day=-9.09, open_close_pct=5.26),
            FollowDay(offset=-2, date="2026-01-02", open=18.0, high=19.0, low=17.5, close=18.0, pct_from_touch=-18.18, pct_from_prev_day=11.11, open_close_pct=0.0),
        ],
    )
    pct = calculate_prev_close_pct(touch)
    assert pct == 11.11


def test_prev_close_negative_pct():
    """Negative % change: prior closed at ₹18, close before that was ₹20 -> -10.00%."""
    touch = BandTouch(
        symbol="X", name="X", date="2026-01-06", direction="up",
        prev_close=18.0, high=22.0, low=17.5, touch_pct=22.22, close=21.0, close_pct=16.67, volume=1000,
        before_days=[
            FollowDay(offset=-1, date="2026-01-05", open=20.0, high=20.5, low=17.8, close=18.0, pct_from_touch=-14.29, pct_from_prev_day=-14.29, open_close_pct=-10.0),
            FollowDay(offset=-2, date="2026-01-02", open=19.5, high=20.5, low=19.0, close=20.0, pct_from_touch=-4.76, pct_from_prev_day=-10.0, open_close_pct=2.56),
        ],
    )
    pct = calculate_prev_close_pct(touch)
    assert pct == -10.00


def test_prev_close_zero_pct():
    """Zero % change: prior closed at ₹20, close before that was ₹20 -> 0.00%."""
    touch = BandTouch(
        symbol="X", name="X", date="2026-01-06", direction="up",
        prev_close=20.0, high=24.0, low=19.5, touch_pct=20.0, close=22.0, close_pct=10.0, volume=1000,
        before_days=[
            FollowDay(offset=-1, date="2026-01-05", open=20.0, high=20.5, low=19.5, close=20.0, pct_from_touch=-9.09, pct_from_prev_day=-9.09, open_close_pct=0.0),
            FollowDay(offset=-2, date="2026-01-02", open=20.0, high=20.5, low=19.5, close=20.0, pct_from_touch=-9.09, pct_from_prev_day=0.0, open_close_pct=0.0),
        ],
    )
    pct = calculate_prev_close_pct(touch)
    assert pct == 0.00


# ---------------------------------------------------------------------------
# 2. Missing data tests (Unavailable -> None / "—")
# ---------------------------------------------------------------------------

def test_prev_close_missing_when_before_days_is_zero():
    """When a scan ran with before_days=0, no D-2 close is available -> None."""
    touch = BandTouch(
        symbol="X", name="X", date="2026-01-06", direction="up",
        prev_close=20.0, high=24.0, low=19.5, touch_pct=20.0, close=22.0, close_pct=10.0, volume=1000,
        before_days=[],
    )
    assert calculate_prev_close_pct(touch) is None


def test_prev_close_missing_when_only_one_before_day():
    """When only D-1 is available (e.g. before_days=1), D-2 is missing -> None."""
    touch = BandTouch(
        symbol="X", name="X", date="2026-01-06", direction="up",
        prev_close=20.0, high=24.0, low=19.5, touch_pct=20.0, close=22.0, close_pct=10.0, volume=1000,
        before_days=[
            FollowDay(offset=-1, date="2026-01-05", open=19.0, high=21.0, low=18.5, close=20.0, pct_from_touch=-9.09, pct_from_prev_day=-9.09, open_close_pct=5.26),
        ],
    )
    assert calculate_prev_close_pct(touch) is None


# ---------------------------------------------------------------------------
# 3. Actual trading sessions via Bhavcopy (skipping weekends & holidays)
# ---------------------------------------------------------------------------

def test_prev_close_actual_trading_sessions_skips_weekend():
    """Tuesday touch uses Monday (D-1) and Friday (D-2), skipping Sat/Sun."""
    thursday  = date(2026, 1, 1)
    friday    = date(2026, 1, 2)
    # Sat Jan 3, Sun Jan 4: weekend
    monday    = date(2026, 1, 5)
    tuesday   = date(2026, 1, 6)
    wednesday = date(2026, 1, 7)

    days = {
        thursday.isoformat():  [_brow("X", 17, 18, 16.5, 17, 16)],
        friday.isoformat():    [_brow("X", 17, 19, 17, 18, 17)],          # D-2 close = 18
        monday.isoformat():    [_brow("X", 18.5, 21, 18, 20, 18)],        # D-1 close = 20
        tuesday.isoformat():   [_brow("X", 20.5, 23.95, 20, 23, 20)],     # Touch day (23.95 vs 20 = +19.75%, qualifies for 19-20% band)
        wednesday.isoformat(): [_brow("X", 23, 24, 22.5, 23.5, 23)],      # D+1 follow day
    }

    res = scan_band_touches_bhavcopy(
        [{"symbol": "X", "name": "X"}], FakeBhav(days), None,
        tuesday, tuesday, follow_days=1, before_days=2,
    )
    assert len(res.touches) == 1
    t = res.touches[0]
    assert len(t.before_days) == 2
    d1 = t.before_days[0]
    d2 = t.before_days[1]
    assert d1.offset == -1
    assert d1.date == "2026-01-05"
    assert d1.close == 20.0
    assert d2.offset == -2
    assert d2.date == "2026-01-02"
    assert d2.close == 18.0

    pct = calculate_prev_close_pct(t)
    assert pct == 11.11
