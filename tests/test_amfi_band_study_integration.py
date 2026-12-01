"""Tests verifying that Band Study properly attaches historical AMFI market cap classifications."""

from datetime import date, timedelta
import pytest

from engine.backtest import scan_band_touches
from engine.amfi_historical import load_amfi_historical_index

class FakeOhlcData:
    def __init__(self, bars):
        self.bars = bars

    def history(self, tickers, start, end):
        out = {}
        for t in tickers:
            if t not in self.bars:
                continue
            out[t] = [b for b in self.bars[t] if start.isoformat() <= b["date"] <= end.isoformat()]
        return out

def _bar(d, o, h, lo, c, v=200_000):
    return {"date": d.isoformat(), "open": o, "high": h, "low": lo, "close": c, "volume": v}

def _days(start_date, n):
    return [start_date - timedelta(days=i) for i in range(n, 0, -1)]

def test_large_cap_classification_attached():
    start_d = date(2024, 8, 1)
    end_d = date(2024, 8, 31)
    lead_in = [_bar(d, 100, 101, 99, 100) for d in _days(start_d, 5)]
    spike = [_bar(date(2024, 8, 15), 100, 119.5, 99, 115)]
    bars = {"RELIANCE": lead_in + spike}
    
    result = scan_band_touches([{"symbol": "RELIANCE", "name": "Reliance"}], FakeOhlcData(bars), start_d, end_d)
    assert len(result.touches) == 1
    assert result.touches[0].market_cap_classification == "Large Cap"
    assert result.touches[0].touch_pct == 19.5 # Unchanged calculation

def test_mid_cap_classification_attached():
    start_d = date(2024, 8, 1)
    end_d = date(2024, 8, 31)
    lead_in = [_bar(d, 100, 101, 99, 100) for d in _days(start_d, 5)]
    spike = [_bar(date(2024, 8, 15), 100, 119.5, 99, 115)]
    bars = {"RVNL": lead_in + spike}
    
    result = scan_band_touches([{"symbol": "RVNL", "name": "RVNL"}], FakeOhlcData(bars), start_d, end_d)
    assert len(result.touches) == 1
    assert result.touches[0].market_cap_classification == "Mid Cap"

def test_small_cap_classification_attached():
    start_d = date(2024, 8, 1)
    end_d = date(2024, 8, 31)
    lead_in = [_bar(d, 100, 101, 99, 100) for d in _days(start_d, 5)]
    spike = [_bar(date(2024, 8, 15), 100, 119.5, 99, 115)]
    bars = {"ACCELYA": lead_in + spike}
    
    result = scan_band_touches([{"symbol": "ACCELYA", "name": "ACCELYA"}], FakeOhlcData(bars), start_d, end_d)
    assert len(result.touches) == 1
    assert result.touches[0].market_cap_classification == "Small Cap"

def test_missing_symbol_receives_none():
    start_d = date(2024, 8, 1)
    end_d = date(2024, 8, 31)
    lead_in = [_bar(d, 100, 101, 99, 100) for d in _days(start_d, 5)]
    spike = [_bar(date(2024, 8, 15), 100, 119.5, 99, 115)]
    bars = {"FAKESYMBOL": lead_in + spike}
    
    result = scan_band_touches([{"symbol": "FAKESYMBOL", "name": "Fake"}], FakeOhlcData(bars), start_d, end_d)
    assert len(result.touches) == 1
    assert result.touches[0].market_cap_classification is None

def test_historical_classification_change():
    """Verify that a touch on 2024-12-31 gets Mid Cap and 2025-01-01 gets Large Cap (CUMMINSIND)."""
    
    # 1. Test 2024-12-31 (Mid Cap period)
    start_d = date(2024, 12, 20)
    end_d = date(2024, 12, 31)
    lead_in = [_bar(d, 100, 101, 99, 100) for d in _days(start_d, 5)]
    spike = [_bar(date(2024, 12, 31), 100, 119.5, 99, 115)]
    bars = {"CUMMINSIND": lead_in + spike}
    
    result = scan_band_touches([{"symbol": "CUMMINSIND", "name": "Cummins"}], FakeOhlcData(bars), start_d, end_d)
    assert len(result.touches) == 1
    assert result.touches[0].date == "2024-12-31"
    assert result.touches[0].market_cap_classification == "Mid Cap"

    # 2. Test 2025-01-01 (Large Cap period)
    start_d = date(2025, 1, 1)
    end_d = date(2025, 1, 10)
    lead_in = [_bar(d, 100, 101, 99, 100) for d in _days(start_d, 5)]
    spike = [_bar(date(2025, 1, 1), 100, 119.5, 99, 115)]
    bars = {"CUMMINSIND": lead_in + spike}
    
    result = scan_band_touches([{"symbol": "CUMMINSIND", "name": "Cummins"}], FakeOhlcData(bars), start_d, end_d)
    assert len(result.touches) == 1
    assert result.touches[0].date == "2025-01-01"
    assert result.touches[0].market_cap_classification == "Large Cap"


@pytest.mark.parametrize("source", ["yahoo", "bhavcopy"])
def test_missing_amfi_preserves_price_result_and_reports_setup(tmp_path, monkeypatch, source):
    from engine.backtest import scan_band_touches_bhavcopy
    from tests.test_band_study_bhavcopy import FakeBhav

    monkeypatch.setattr("engine.amfi_historical.DEFAULT_AMFI_CSV_PATH", str(tmp_path / "missing.csv"))
    day = date(2021, 1, 5)
    touch = _bar(day, 100, 119.5, 99, 110)
    symbols = [{"symbol": "ORIGINAL"}]
    if source == "yahoo":
        previous = _bar(day - timedelta(days=1), 100, 101, 99, 100)
        result = scan_band_touches(symbols, FakeOhlcData({"ORIGINAL": [previous, touch]}), day, day)
    else:
        provider = FakeBhav({day.isoformat(): [dict(touch, symbol="ORIGINAL", prev_close=100)]})
        result = scan_band_touches_bhavcopy(symbols, provider, None, day, day, follow_days=0)
    observed, = result.touches
    assert (observed.symbol, observed.touch_pct, observed.market_cap_classification) == ("ORIGINAL", 19.5, None)
    assert "normalize_amfi" in result.amfi_warning

def test_saved_run_rank_api_preserves_event_dates_and_symbols(tmp_path, monkeypatch):
    from api import create_app
    from engine.backtest import BandStudyResult, BandTouch
    from engine.repository import BandStudyRepository

    path = tmp_path / "amfi.csv"
    path.write_text("nse_symbol,effective_start,effective_end,classification,amfi_rank\n"
                    "TCS,2021-01-01,2021-06-30,Large Cap,2\n"
                    "TCS,2026-07-01,2026-12-31,Large Cap,6\n")
    monkeypatch.setattr("engine.amfi_historical.DEFAULT_AMFI_CSV_PATH", str(path))
    client = create_app(str(tmp_path), price_source_mode="manual").test_client()
    token = client.post("/auth/register", json={"username": "tester", "password": "password123"}).json["token"]
    client.environ_base["HTTP_AUTHORIZATION"] = f"Bearer {token}"
    repo = BandStudyRepository(str(tmp_path / "papertrading.db"))
    first, last = "2021-02-02", "2026-08-02"
    run_id = repo.create_run(first, last, 19, 20, "up")
    touches = [BandTouch(sym, sym, day, "up", 100, 120, 99, 20, 115, 15, 200000)
               for sym, day in [("TCS", first), ("TCS", last), ("DELPHI", last)]]
    repo.finish_run(run_id, BandStudyResult(first, last, 19, 20, "up", 2, touches))
    url = f"/band-study/runs/{run_id}"
    detail = client.get(url).json
    assert {(t["symbol"], t["date"]): t["amfi_rank"] for t in detail["touches"]} == {
        ("TCS", first): 2, ("TCS", last): 6, ("DELPHI", last): None}
    ranks = client.get(url + "/ranks").json
    assert ranks["ranks_by_touch"][f"TCS|{first}"] == 2
    assert ranks["ranks"].get("TCS") is None
    path.unlink()
    reread = client.get(url).json
    assert len(reread["touches"]) == 3
    assert "normalize_amfi" in reread["run"]["amfi_warning"]
    assert all(t["amfi_rank"] is None for t in reread["touches"])
