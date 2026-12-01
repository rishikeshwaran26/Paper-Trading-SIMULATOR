"""Tests for NEXT OPEN correctness in the Band Study data flow.

NEXT OPEN is the OPEN_PRICE from the next actual trading session after the
touch date (Day+1 open).  It lives in `touch.follow_days[0].open` (offset=1)
and is a display/analysis field only -- it must never influence touch detection,
prediction calculations, filters, or strategy signals.

All tests are zero-network; data comes from the same FakeBhav / FakeOhlcData
providers used by the rest of the test suite.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from engine.backtest import (
    BandTouch,
    FollowDay,
    _build_follow_days,
    scan_band_touches,
    scan_band_touches_bhavcopy,
)


# ---------------------------------------------------------------------------
# Minimal fake providers (identical convention as test_band_study_bhavcopy.py)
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


def _row(symbol, o, h, lo, c, prev, v=200_000):
    return {"symbol": symbol, "open": o, "high": h, "low": lo, "close": c, "prev_close": prev, "volume": v}


def _bar(d, o, h, lo, c, v=200_000):
    return {"date": d.isoformat(), "open": o, "high": h, "low": lo, "close": c, "volume": v}


# ---------------------------------------------------------------------------
# 1. Correct next-day open via bhavcopy path
# ---------------------------------------------------------------------------

def test_next_open_is_day1_open_bhavcopy():
    touch_date = date(2026, 1, 5)
    next_date   = date(2026, 1, 6)
    days = {
        touch_date.isoformat(): [_row("X", 100, 119.5, 99, 115, 100)],
        next_date.isoformat():  [_row("X", 116, 120, 110, 112, 115)],
    }
    result = scan_band_touches_bhavcopy(
        [{"symbol": "X", "name": "X Ltd"}], FakeBhav(days), None,
        touch_date, touch_date,
    )
    assert len(result.touches) == 1
    t = result.touches[0]
    assert t.has_day2
    day1 = t.follow_days[0]
    assert day1.offset == 1
    assert day1.date == next_date.isoformat()
    assert day1.open == 116.0


def test_next_open_is_day1_open_yahoo():
    lead  = [_bar(date(2026, 1, 3) - timedelta(days=i), 100, 101, 99, 100) for i in range(5, 0, -1)]
    spike = _bar(date(2026, 1, 3), 100, 119.5, 99, 115)
    day1  = _bar(date(2026, 1, 4), 117, 120, 110, 112)
    bars  = {"Y": lead + [spike, day1]}
    result = scan_band_touches(
        [{"symbol": "Y", "name": "Y"}], FakeOhlcData(bars),
        date(2026, 1, 3), date(2026, 1, 3),
    )
    assert len(result.touches) == 1
    t = result.touches[0]
    assert t.has_day2
    assert t.follow_days[0].open == 117.0


def test_next_open_skips_weekend_bhavcopy():
    friday = date(2026, 1, 9)
    monday = date(2026, 1, 12)
    days = {
        friday.isoformat(): [_row("Z", 100, 120, 99, 118, 100)],
        monday.isoformat(): [_row("Z", 119, 125, 115, 120, 118)],
    }
    result = scan_band_touches_bhavcopy(
        [{"symbol": "Z", "name": "Z"}], FakeBhav(days), None,
        friday, friday,
    )
    t = result.touches[0]
    assert t.has_day2
    day1 = t.follow_days[0]
    assert day1.date == monday.isoformat()
    assert day1.open == 119.0


def test_next_open_skips_market_holiday_bhavcopy():
    mon = date(2026, 1, 5)
    wed = date(2026, 1, 7)
    days = {
        mon.isoformat(): [_row("H", 100, 120, 99, 118, 100)],
        wed.isoformat(): [_row("H", 121, 126, 116, 123, 118)],
    }
    result = scan_band_touches_bhavcopy(
        [{"symbol": "H", "name": "H"}], FakeBhav(days), None,
        mon, mon,
    )
    t = result.touches[0]
    assert t.has_day2
    day1 = t.follow_days[0]
    assert day1.date == wed.isoformat()
    assert day1.open == 121.0


def test_next_open_is_none_when_no_day1_data_bhavcopy():
    touch_date = date(2026, 1, 5)
    days = {touch_date.isoformat(): [_row("M", 100, 120, 99, 118, 100)]}
    result = scan_band_touches_bhavcopy(
        [{"symbol": "M", "name": "M"}], FakeBhav(days), None,
        touch_date, touch_date,
    )
    t = result.touches[0]
    assert not t.has_day2
    assert len(t.follow_days) == 0
    day1 = next((d for d in t.follow_days if d.offset == 1), None)
    assert day1 is None


def test_next_open_is_none_when_no_day1_data_yahoo():
    lead  = [_bar(date(2026, 1, 3) - timedelta(days=i), 100, 101, 99, 100) for i in range(5, 0, -1)]
    spike = _bar(date(2026, 1, 3), 100, 119.5, 99, 115)
    bars  = {"N": lead + [spike]}
    result = scan_band_touches(
        [{"symbol": "N", "name": "N"}], FakeOhlcData(bars),
        date(2026, 1, 3), date(2026, 1, 3),
    )
    t = result.touches[0]
    assert not t.has_day2
    day1 = next((d for d in t.follow_days if d.offset == 1), None)
    assert day1 is None


def test_next_open_symbol_matching_bhavcopy():
    touch_date = date(2026, 1, 5)
    next_date   = date(2026, 1, 6)
    days = {
        touch_date.isoformat(): [
            _row("AA", 100, 119.5, 99, 115, 100),
            _row("BB", 100, 119.5, 99, 116, 100),
        ],
        next_date.isoformat(): [
            _row("AA", 200, 210, 195, 205, 115),
            _row("BB", 300, 310, 295, 305, 116),
        ],
    }
    result = scan_band_touches_bhavcopy(
        [{"symbol": "AA", "name": "AA"}, {"symbol": "BB", "name": "BB"}],
        FakeBhav(days), None, touch_date, touch_date,
    )
    assert len(result.touches) == 2
    by_sym = {t.symbol: t for t in result.touches}
    assert by_sym["AA"].follow_days[0].open == 200.0
    assert by_sym["BB"].follow_days[0].open == 300.0


def test_touch_calculations_unchanged_bhavcopy():
    touch_date = date(2026, 1, 5)
    next_date   = date(2026, 1, 6)
    days = {
        touch_date.isoformat(): [_row("TC", 100, 119.5, 99, 115, 100)],
        next_date.isoformat():  [_row("TC", 999, 999, 999, 999, 115)],
    }
    result = scan_band_touches_bhavcopy(
        [{"symbol": "TC", "name": "TC"}], FakeBhav(days), None,
        touch_date, touch_date,
    )
    t = result.touches[0]
    assert t.date == touch_date.isoformat()
    assert t.touch_pct == 19.5
    assert t.close == 115.0
    assert t.prev_close == 100.0
    assert t.close_pct == round((115 - 100) / 100 * 100, 2)


def test_no_future_data_leakage_touch_detection():
    touch_date = date(2026, 1, 5)
    next_date   = date(2026, 1, 6)
    days = {
        touch_date.isoformat(): [_row("LK", 100, 119.5, 99, 115, 100)],
        next_date.isoformat():  [_row("LK", 99999, 99999, 99999, 99999, 115)],
    }
    result = scan_band_touches_bhavcopy(
        [{"symbol": "LK", "name": "LK"}], FakeBhav(days), None,
        touch_date, touch_date,
    )
    t = result.touches[0]
    assert t.touch_pct == 19.5
    assert t.close_pct == round((115 - 100) / 100 * 100, 2)
    assert t.close == 115.0
    assert t.follow_days[0].open == 99999.0
    assert t.high == 119.5
    assert t.low == 99.0


def test_no_future_data_leakage_follow_day_pct():
    touch_date = date(2026, 1, 5)
    next_date   = date(2026, 1, 6)
    days = {
        touch_date.isoformat(): [_row("FD", 100, 119.5, 99, 115, 100)],
        next_date.isoformat():  [_row("FD", 200, 210, 108, 112, 115)],
    }
    result = scan_band_touches_bhavcopy(
        [{"symbol": "FD", "name": "FD"}], FakeBhav(days), None,
        touch_date, touch_date,
    )
    t = result.touches[0]
    day1 = t.follow_days[0]
    expected_pct_from_touch = round((112 - 115) / 115 * 100, 2)
    assert day1.pct_from_touch == expected_pct_from_touch
    expected_open_close = round((112 - 200) / 200 * 100, 2)
    assert day1.open_close_pct == expected_open_close
    assert day1.open == 200.0


# ---------------------------------------------------------------------------
# NEXT OPEN percentage tests (positive, negative, zero, missing)
# Formula: ((next_open - touch_day_close) / touch_day_close) * 100
# ---------------------------------------------------------------------------

def _calc_next_open_pct(next_open: float | None, touch_close: float | None) -> float | None:
    if next_open is None or touch_close is None or touch_close == 0:
        return None
    return ((next_open - touch_close) / touch_close) * 100


def test_next_open_pct_positive():
    touch_date = date(2026, 1, 5)
    next_date   = date(2026, 1, 6)
    # Touch close = 100, Next open = 105 -> +5.00%
    days = {
        touch_date.isoformat(): [_row("POS", 100, 119.5, 99, 100, 100)],
        next_date.isoformat():  [_row("POS", 105, 110, 104, 108, 100)],
    }
    result = scan_band_touches_bhavcopy(
        [{"symbol": "POS", "name": "POS"}], FakeBhav(days), None,
        touch_date, touch_date,
    )
    t = result.touches[0]
    assert t.close == 100.0
    assert t.follow_days[0].open == 105.0
    pct = _calc_next_open_pct(t.follow_days[0].open, t.close)
    assert pct == 5.0


def test_next_open_pct_negative():
    touch_date = date(2026, 1, 5)
    next_date   = date(2026, 1, 6)
    # Touch close = 100, Next open = 95 -> -5.00%
    days = {
        touch_date.isoformat(): [_row("NEG", 100, 119.5, 99, 100, 100)],
        next_date.isoformat():  [_row("NEG", 95, 100, 90, 92, 100)],
    }
    result = scan_band_touches_bhavcopy(
        [{"symbol": "NEG", "name": "NEG"}], FakeBhav(days), None,
        touch_date, touch_date,
    )
    t = result.touches[0]
    assert t.close == 100.0
    assert t.follow_days[0].open == 95.0
    pct = _calc_next_open_pct(t.follow_days[0].open, t.close)
    assert pct == -5.0


def test_next_open_pct_zero():
    touch_date = date(2026, 1, 5)
    next_date   = date(2026, 1, 6)
    # Touch close = 100, Next open = 100 -> 0.00%
    days = {
        touch_date.isoformat(): [_row("ZERO", 100, 119.5, 99, 100, 100)],
        next_date.isoformat():  [_row("ZERO", 100, 105, 99, 102, 100)],
    }
    result = scan_band_touches_bhavcopy(
        [{"symbol": "ZERO", "name": "ZERO"}], FakeBhav(days), None,
        touch_date, touch_date,
    )
    t = result.touches[0]
    assert t.close == 100.0
    assert t.follow_days[0].open == 100.0
    pct = _calc_next_open_pct(t.follow_days[0].open, t.close)
    assert pct == 0.0


def test_next_open_pct_missing_when_no_next_session():
    touch_date = date(2026, 1, 5)
    days = {
        touch_date.isoformat(): [_row("MISS", 100, 119.5, 99, 100, 100)],
    }
    result = scan_band_touches_bhavcopy(
        [{"symbol": "MISS", "name": "MISS"}], FakeBhav(days), None,
        touch_date, touch_date,
    )
    t = result.touches[0]
    assert len(t.follow_days) == 0
    next_open = t.follow_days[0].open if t.follow_days else None
    assert next_open is None
    pct = _calc_next_open_pct(next_open, t.close)
    assert pct is None

