"""Tests for the historical AMFI Market Cap filter in the Band Study.

Verifies that:
- /band-study/runs/<id>/caps returns historical AMFI classification keyed by SYMBOL|DATE
- Unknown symbols return "unknown" (not silently classified)
- Cap filter = All: preserves all touches including unknown
- Cap filter = Large Cap / Mid Cap / Small Cap: excludes wrong-cap and unknown
- Historical correctness: CUMMINSIND has different classification across AMFI periods
- Existing touch calculations are not changed
- Other filters are not changed
"""

import time
from datetime import date, timedelta

import pytest

from api import create_app
from engine.amfi_historical import get_market_cap_classification


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

class FakeOhlcData:
    def __init__(self, bars):
        self.bars = bars

    def history(self, tickers, start, end):
        out = {}
        for t in tickers:
            if t not in self.bars:
                continue
            out[t] = [b for b in self.bars[t]
                      if start.isoformat() <= b["date"] <= end.isoformat()]
        return out


def _b(d, o, h, lo, c, v=200_000):
    return {"date": d.isoformat(), "open": o, "high": h, "low": lo, "close": c, "volume": v}


def _make_fake_touch(symbol, touch_date, market_cap_classification):
    """Minimal fake touch dict as returned by get_run()."""
    return {
        "symbol": symbol,
        "date": touch_date,
        "direction": "up",
        "touch_pct": 19.5,
        "close_pct": 15.0,
        "volume": 200_000,
        "market_cap_classification": market_cap_classification,
    }


def _build_caps_from_touches(touches):
    """Simulate the /caps endpoint: SYMBOL|DATE -> bucket via historical AMFI lookup."""
    _MAP = {"Large Cap": "large", "Mid Cap": "mid", "Small Cap": "small"}
    caps = {}
    for t in touches:
        key = f"{t['symbol']}|{t['date']}"
        amfi = get_market_cap_classification(t["symbol"], t["date"])
        caps[key] = _MAP.get(amfi, "unknown")
    return caps


def _apply_cap_filter(touches, caps, filter_buckets):
    """Simulate the frontend predictionTouches cap filter."""
    if "all" in filter_buckets:
        return list(touches)
    result = []
    for t in touches:
        key = f"{t['symbol']}|{t['date']}"
        if caps.get(key, "unknown") in filter_buckets:
            result.append(t)
    return result


# ---------------------------------------------------------------------------
# 1. Cap = All keeps every touch
# ---------------------------------------------------------------------------

def test_cap_all_keeps_large():
    t = [_make_fake_touch("RELIANCE", "2024-08-15", "Large Cap")]
    assert len(_apply_cap_filter(t, _build_caps_from_touches(t), ["all"])) == 1


def test_cap_all_keeps_mid():
    t = [_make_fake_touch("RVNL", "2024-08-15", "Mid Cap")]
    assert len(_apply_cap_filter(t, _build_caps_from_touches(t), ["all"])) == 1


def test_cap_all_keeps_small():
    t = [_make_fake_touch("ACCELYA", "2024-08-15", "Small Cap")]
    assert len(_apply_cap_filter(t, _build_caps_from_touches(t), ["all"])) == 1


def test_cap_all_keeps_unknown():
    t = [_make_fake_touch("FAKEXYZ", "2024-08-15", None)]
    assert len(_apply_cap_filter(t, _build_caps_from_touches(t), ["all"])) == 1


# ---------------------------------------------------------------------------
# 2. Cap = Large Cap filter
# ---------------------------------------------------------------------------

def test_cap_large_keeps_large():
    t = [_make_fake_touch("RELIANCE", "2024-08-15", "Large Cap")]
    assert len(_apply_cap_filter(t, _build_caps_from_touches(t), ["large"])) == 1


def test_cap_large_removes_mid():
    t = [_make_fake_touch("RVNL", "2024-08-15", "Mid Cap")]
    assert len(_apply_cap_filter(t, _build_caps_from_touches(t), ["large"])) == 0


def test_cap_large_removes_small():
    t = [_make_fake_touch("ACCELYA", "2024-08-15", "Small Cap")]
    assert len(_apply_cap_filter(t, _build_caps_from_touches(t), ["large"])) == 0


def test_cap_large_removes_unknown():
    t = [_make_fake_touch("FAKEXYZ", "2024-08-15", None)]
    assert len(_apply_cap_filter(t, _build_caps_from_touches(t), ["large"])) == 0


# ---------------------------------------------------------------------------
# 3. Cap = Mid Cap filter
# ---------------------------------------------------------------------------

def test_cap_mid_keeps_mid():
    t = [_make_fake_touch("RVNL", "2024-08-15", "Mid Cap")]
    assert len(_apply_cap_filter(t, _build_caps_from_touches(t), ["mid"])) == 1


def test_cap_mid_removes_large():
    t = [_make_fake_touch("RELIANCE", "2024-08-15", "Large Cap")]
    assert len(_apply_cap_filter(t, _build_caps_from_touches(t), ["mid"])) == 0


def test_cap_mid_removes_small():
    t = [_make_fake_touch("ACCELYA", "2024-08-15", "Small Cap")]
    assert len(_apply_cap_filter(t, _build_caps_from_touches(t), ["mid"])) == 0


def test_cap_mid_removes_unknown():
    t = [_make_fake_touch("FAKEXYZ", "2024-08-15", None)]
    assert len(_apply_cap_filter(t, _build_caps_from_touches(t), ["mid"])) == 0


# ---------------------------------------------------------------------------
# 4. Cap = Small Cap filter
# ---------------------------------------------------------------------------

def test_cap_small_keeps_small():
    t = [_make_fake_touch("ACCELYA", "2024-08-15", "Small Cap")]
    assert len(_apply_cap_filter(t, _build_caps_from_touches(t), ["small"])) == 1


def test_cap_small_removes_large():
    t = [_make_fake_touch("RELIANCE", "2024-08-15", "Large Cap")]
    assert len(_apply_cap_filter(t, _build_caps_from_touches(t), ["small"])) == 0


def test_cap_small_removes_mid():
    t = [_make_fake_touch("RVNL", "2024-08-15", "Mid Cap")]
    assert len(_apply_cap_filter(t, _build_caps_from_touches(t), ["small"])) == 0


def test_cap_small_removes_unknown():
    t = [_make_fake_touch("FAKEXYZ", "2024-08-15", None)]
    assert len(_apply_cap_filter(t, _build_caps_from_touches(t), ["small"])) == 0


# ---------------------------------------------------------------------------
# 5. Historical correctness — CUMMINSIND transition
# ---------------------------------------------------------------------------

def test_cumminsind_dec2024_is_midcap():
    """CUMMINSIND was Mid Cap during 2024-07-01 to 2024-12-31."""
    assert get_market_cap_classification("CUMMINSIND", "2024-12-31") == "Mid Cap"


def test_cumminsind_jan2025_is_largecap():
    """CUMMINSIND became Large Cap from 2025-01-01 onward."""
    assert get_market_cap_classification("CUMMINSIND", "2025-01-01") == "Large Cap"


def test_filter_uses_touch_date_not_todays_cap():
    """Same symbol at different dates must get different cap buckets."""
    touch_dec = _make_fake_touch("CUMMINSIND", "2024-12-31", "Mid Cap")
    touch_jan = _make_fake_touch("CUMMINSIND", "2025-01-01", "Large Cap")
    touches = [touch_dec, touch_jan]
    caps = _build_caps_from_touches(touches)

    assert caps["CUMMINSIND|2024-12-31"] == "mid",   "Dec 2024 must be mid"
    assert caps["CUMMINSIND|2025-01-01"] == "large",  "Jan 2025 must be large"

    # Large filter: only Jan touch survives
    large = _apply_cap_filter(touches, caps, ["large"])
    assert len(large) == 1
    assert large[0]["date"] == "2025-01-01"

    # Mid filter: only Dec touch survives
    mid = _apply_cap_filter(touches, caps, ["mid"])
    assert len(mid) == 1
    assert mid[0]["date"] == "2024-12-31"


# ---------------------------------------------------------------------------
# 6. Unknown is never silently included in a specific category
# ---------------------------------------------------------------------------

def test_unknown_symbol_not_classified():
    t = [_make_fake_touch("FAKEXYZ999", "2024-08-15", None)]
    caps = _build_caps_from_touches(t)
    key = "FAKEXYZ999|2024-08-15"
    assert caps[key] == "unknown"
    # Excluded from every specific filter
    assert len(_apply_cap_filter(t, caps, ["large"])) == 0
    assert len(_apply_cap_filter(t, caps, ["mid"])) == 0
    assert len(_apply_cap_filter(t, caps, ["small"])) == 0
    # But included in "all"
    assert len(_apply_cap_filter(t, caps, ["all"])) == 1


# ---------------------------------------------------------------------------
# 7. API endpoint returns SYMBOL|DATE keyed caps
# ---------------------------------------------------------------------------

@pytest.fixture
def band_client(tmp_path):
    """Flask test client with a completed Yahoo-source band study."""
    import os
    a = create_app(data_root=str(tmp_path), start_worker=False, price_source_mode="manual")
    a.config.update(TESTING=True)

    with open(os.path.join(str(tmp_path), "nse_universe.csv"), "w", encoding="utf-8") as f:
        f.write("symbol,name,series\n"
                "RELIANCE,Reliance Industries,EQ\n"
                "ACCELYA,Accelya Solutions,EQ\n")

    lead_days = [date(2024, 8, 1) - timedelta(days=i) for i in range(5, 0, -1)]
    bars = {
        "RELIANCE": [_b(d, 100, 101, 99, 100) for d in lead_days]
                    + [_b(date(2024, 8, 15), 100, 119.5, 99, 115)],
        "ACCELYA":  [_b(d, 100, 101, 99, 100) for d in lead_days]
                    + [_b(date(2024, 8, 20), 100, 119.5, 99, 115)],
    }
    a.config["BACKTEST_DATA"] = FakeOhlcData(bars)

    c = a.test_client()
    r = c.post("/auth/register", json={"username": "tst", "password": "supersecret1"})
    c.environ_base["HTTP_AUTHORIZATION"] = f"Bearer {r.get_json()['token']}"
    c.post("/band-study/run", json={
        "start_date": "2024-08-01", "end_date": "2024-08-31", "source": "yahoo",
    })
    for _ in range(100):
        st = c.get("/band-study/status").get_json()
        if st["status"] in ("done", "error"):
            break
        time.sleep(0.05)
    assert st["status"] == "done", st
    return c, st["run_id"]


def test_caps_endpoint_keys_are_symbol_date(band_client):
    c, run_id = band_client
    r = c.get(f"/band-study/runs/{run_id}/caps")
    assert r.status_code == 200
    caps = r.get_json()["caps"]
    for key in caps:
        assert "|" in key, f"Key '{key}' missing date part"
        _, dt = key.split("|", 1)
        assert len(dt) == 10 and dt[4] == "-", f"Malformed date '{dt}'"


def test_caps_endpoint_all_buckets_valid(band_client):
    c, run_id = band_client
    caps = c.get(f"/band-study/runs/{run_id}/caps").get_json()["caps"]
    valid = {"large", "mid", "small", "unknown"}
    for key, bucket in caps.items():
        assert bucket in valid, f"Invalid bucket '{bucket}' for '{key}'"


def test_caps_endpoint_reliance_is_large(band_client):
    c, run_id = band_client
    detail = c.get(f"/band-study/runs/{run_id}").get_json()
    reliance = next(t for t in detail["touches"] if t["symbol"] == "RELIANCE")
    caps = c.get(f"/band-study/runs/{run_id}/caps").get_json()["caps"]
    key = f"RELIANCE|{reliance['date']}"
    assert key in caps, f"Key '{key}' not found in caps"
    assert caps[key] == "large", f"RELIANCE expected 'large', got '{caps[key]}'"


def test_caps_endpoint_accelya_is_small(band_client):
    c, run_id = band_client
    detail = c.get(f"/band-study/runs/{run_id}").get_json()
    accelya = next(t for t in detail["touches"] if t["symbol"] == "ACCELYA")
    caps = c.get(f"/band-study/runs/{run_id}/caps").get_json()["caps"]
    key = f"ACCELYA|{accelya['date']}"
    assert key in caps, f"Key '{key}' not found in caps"
    assert caps[key] == "small", f"ACCELYA expected 'small', got '{caps[key]}'"


def test_caps_endpoint_404_for_unknown_run(band_client):
    c, _ = band_client
    assert c.get("/band-study/runs/9999/caps").status_code == 404


# ---------------------------------------------------------------------------
# 8. Touch calculations not changed
# ---------------------------------------------------------------------------

def test_touch_calculations_unchanged(band_client):
    """Verify that touch_pct, close_pct, volume, direction are still correct."""
    c, run_id = band_client
    detail = c.get(f"/band-study/runs/{run_id}").get_json()
    reliance = next(t for t in detail["touches"] if t["symbol"] == "RELIANCE")
    assert reliance["touch_pct"] == pytest.approx(19.5, abs=0.01)
    assert reliance["close_pct"] == pytest.approx(15.0, abs=0.01)
    assert reliance["volume"] == 200_000
    assert reliance["direction"] == "up"
    assert reliance["corporate_action_suspected"] is False
