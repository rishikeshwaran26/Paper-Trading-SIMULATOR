from datetime import date, timedelta
from unittest.mock import Mock

import pytest
import requests

from api import create_app
from engine.backtest import scan_band_touches_bhavcopy
from engine.bhavcopy import NSEBhavcopyData
from tests.test_bhavcopy import _csv, _row

MON = date(2026, 1, 5)
TUE = MON + timedelta(days=1)
WED = TUE + timedelta(days=1)
THU = WED + timedelta(days=1)


def csv_day(day, high=110, symbol="X"):
    return _csv([_row(symbol, "EQ", day.strftime("%d-%b-%Y"), 100, 100, high, 99, 105, 200000)])


@pytest.fixture
def study(tmp_path, monkeypatch):
    monkeypatch.setattr("engine.amfi_historical.DEFAULT_AMFI_CSV_PATH", str(tmp_path / "absent.csv"))
    def run(payloads, start=MON, end=MON, before=0):
        def get(url, **kwargs):
            day = next((d for d in payloads if d.strftime("%d%m%Y") in url), None)
            assert day in payloads, f"unexpected download {url}"
            payload = payloads[day]
            if isinstance(payload, Exception):
                raise payload
            return Mock(text=payload)
        monkeypatch.setattr(requests, "get", get)
        return scan_band_touches_bhavcopy(
            [{"symbol": "X"}], NSEBhavcopyData(str(tmp_path)), None, start, end,
            follow_days=1, before_days=before,
        )
    return run


@pytest.mark.parametrize("bad,status", [
    (requests.Timeout(), "DOWNLOAD_FAILED"),
    ("<html>Unavailable</html>", "DATA_INVALID"),
    ("", "DATA_INVALID"),
    (csv_day(MON), "DATA_INVALID"),  # stale Monday file on ordinary Tuesday
    (csv_day(TUE).replace(" 110,", " nan,"), "DATA_INVALID"),
])
def test_gap_preserves_other_results_and_never_relabels_wednesday(study, tmp_path, bad, status):
    (tmp_path / "2026-01-06.csv.empty").touch()  # ambiguous pre-upgrade marker
    result = study({MON: csv_day(MON, 120), TUE: bad, WED: csv_day(WED, 120),
                    THU: csv_day(THU)}, end=WED)
    monday, wednesday = result.touches
    assert monday.day2_date is None and monday.follow_days == []
    assert wednesday.day2_date == THU.isoformat()
    assert result.completion_status == "incomplete"
    assert result.date_status[TUE.isoformat()] == status
    assert result.missing_symbols == ["X"]
    assert result.missing_symbol_dates == {TUE.isoformat(): ["X"]}
    assert (tmp_path / "2026-01-06.csv.empty").read_bytes() == b""
    assert not (tmp_path / "2026-01-06.csv").exists()


def test_failed_scan_without_a_touch_reports_date_and_unavailable_universe(study):
    result = study({MON: requests.ConnectionError()})
    assert result.date_status == {MON.isoformat(): "DOWNLOAD_FAILED"}
    assert result.completion_status == "incomplete"
    assert result.missing_symbols == ["X"]


def test_valid_file_missing_touch_symbol_records_specific_gap(study):
    result = study({MON: csv_day(MON, 120), TUE: csv_day(TUE, symbol="Y")})
    assert result.date_status[TUE.isoformat()] == "SUCCESS"
    assert result.missing_symbol_dates == {TUE.isoformat(): ["X"]}
    assert result.touches[0].follow_days == []
    assert result.completion_status == "incomplete"


def test_closures_skip_to_next_confirmed_session(study):
    friday = date(2026, 1, 23)
    days = [friday + timedelta(days=n) for n in range(5)]
    payloads = dict.fromkeys(days, csv_day(friday, 120))
    payloads[days[-1]] = csv_day(days[-1])
    result = study(payloads, start=friday, end=friday)
    assert result.date_status == {d.isoformat(): ("SUCCESS" if d in (days[0], days[-1])
                                                   else "NON_TRADING_DAY") for d in days}
    assert result.touches[0].day2_date == days[-1].isoformat()
    assert result.completion_status == "done"


def test_backward_window_stops_at_failed_session(study):
    result = study({TUE: requests.Timeout(), WED: csv_day(WED, 120), THU: csv_day(THU)},
                   start=WED, end=WED, before=1)
    assert result.touches[0].before_days == []
    assert result.touches[0].day2_date == THU.isoformat()
    assert result.missing_symbol_dates == {TUE.isoformat(): ["X"]}


@pytest.mark.parametrize("fails", [False, True])
def test_api_persists_terminal_status_and_coverage_after_restart(tmp_path, monkeypatch, fails):
    monkeypatch.setattr("engine.amfi_historical.DEFAULT_AMFI_CSV_PATH", str(tmp_path / "absent.csv"))
    monkeypatch.setattr("engine.amfi_rank.get_amfi_rank", lambda *_: None)
    monkeypatch.setattr("engine.universe.load_universe", lambda _: ([{"symbol": "X"}], "fixture"))
    def get(url, **kwargs):
        if "05012026" in url:
            return Mock(text=csv_day(MON, 120))
        assert "06012026" in url
        if fails:
            raise requests.Timeout()
        return Mock(text=csv_day(TUE))
    monkeypatch.setattr(requests, "get", get)
    app = create_app(str(tmp_path), price_source_mode="manual")
    client = app.test_client()
    token = client.post("/auth/register", json={"username": "tester", "password": "password123"}).json["token"]
    headers = {"Authorization": f"Bearer {token}"}
    resp = client.post("/band-study/run", headers=headers, json={
        "start_date": MON.isoformat(), "end_date": MON.isoformat(), "follow_days": 1,
    })
    assert resp.status_code == 202
    app.config["BAND_STUDY_SERVICE"]._thread.join(5)
    progress = client.get("/band-study/status", headers=headers).json
    expected = "incomplete" if fails else "done"
    assert progress["status"] == expected
    fresh = create_app(str(tmp_path), price_source_mode="manual").test_client()
    saved = fresh.get(f"/band-study/runs/{progress['run_id']}", headers=headers).json
    assert saved["run"]["status"] == expected
    assert saved["run"]["coverage"]["dates"][TUE.isoformat()] == ("DOWNLOAD_FAILED" if fails else "SUCCESS")
    assert saved["touches"][0]["day2_date"] == (None if fails else TUE.isoformat())
