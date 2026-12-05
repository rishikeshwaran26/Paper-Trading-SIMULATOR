import numpy as np
import pytest

from api import create_app
from engine.core_time_analysis import MINUTES, summarize, time_analysis


def test_time_tables_use_one_cohort_and_distinguish_window_entry():
    opening = np.full((3, MINUTES), 10000)
    opening[0, 1] = 10200
    close = opening.copy()
    close[0, 1] = 10100
    low = np.minimum(opening, close)
    low[0, :3] = [9900, 10000, 9800]
    values = {"date": np.array(["2025-12-31", "2026-01-02", "2026-01-05", "2026-01-06"]),
              "gap": np.array([6., 7., 8., 10.]), "cap": np.array(["Small Cap", "", "Mid Cap", "Large Cap"]),
              "ids": np.array([0, 1, 3]), "open": opening, "low": low, "close": close}
    report = summarize(values, "5-10", "all", "all")
    assert (report["eligible"], report["total"]) == (3, 2)
    assert report["drops"][0] == {"minutes": 1, "mean": .5, "median": .5, "one": 1, "two": 0}
    assert report["drops"][2] == {"minutes": 3, "mean": 1., "median": 1., "one": 1, "two": 1}
    assert report["below"][1] == 0 and report["dipped"][1] == 1
    assert report["window_closes"][1] == [0, 1]
    assert report["window_touches"][1] == [1, 0]
    assert sum(map(len, report["window_closes"])) == 70500
    assert summarize(values, "5-10", "Small Cap", "pre2026")["total"] == 1
    assert summarize(values, "5-10", "Mid Cap", "2026") == {"available": True, "total": 0, "eligible": 1}
    assert summarize(values, "1-20", "all", "2026")["total"] == 2
    assert summarize(values, "1-2", "all", "all")["eligible"] == 0


def test_time_route_missing_archive_and_invalid_filters(tmp_path):
    app = create_app(str(tmp_path), price_source_mode="manual")
    client = app.test_client()
    path = "/core/report/time-analysis"
    assert client.get(path).status_code == 401
    token = client.post("/auth/register", json={"username": "timing", "password": "testing123"}).json["token"]
    headers = {"Authorization": "Bearer " + token}
    assert client.get(path, headers=headers).json == {"available": False}
    for field in ("gap", "cap", "period"):
        assert client.get(path, headers=headers, query_string={field: "invalid"}).status_code == 400
    with pytest.raises(ValueError):
        time_analysis(tmp_path, "5-6")
