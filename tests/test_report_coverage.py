from engine import report


def test_coverage_reports_daily_and_minute_ranges(tmp_path, monkeypatch):
    cache = tmp_path / "bhavcopy_cache"
    cache.mkdir()
    (cache / "2024-01-02.csv").write_text(
        "SYMBOL,SERIES\nRELIANCE,EQ\nTCS,EQ\nNIFTY,INDEX\n", encoding="utf8"
    )
    (cache / "2024-01-03.csv").write_text(
        "SYMBOL,SERIES\nRELIANCE,EQ\nNIFTY,INDEX\n", encoding="utf8"
    )
    (cache / "2024-01-04.csv.empty").write_text("NON_TRADING_DAY", encoding="utf8")
    monkeypatch.setattr(report, "manifest", lambda root, name: (
        [{"date": "2022-01-03"}, {"date": "2022-01-04"}]
        if name == "calendar" else
        [{"type": "EQ", "minute_rows": "10", "minute_first": "2022-01-03T03:45:00Z", "minute_last": "2022-01-04T09:59:00Z"}]
    ))

    result = report.coverage(str(tmp_path))
    daily, minute = result["sources"]
    assert daily["start"] == "2024-01-02"
    assert daily["latest"] == "2024-01-03"
    assert daily["sessions"] == 2
    assert daily["instruments_latest"] == 2
    assert daily["stocks_latest"] == 1
    assert minute["start"] == "2022-01-03"
    assert minute["latest"] == "2022-01-04"
    assert minute["sessions"] == 2
    assert minute["stocks"] == 1
    assert result["start"] == "2022-01-03"
    assert result["latest"] == "2024-01-03"


def test_coverage_handles_empty_sources(tmp_path, monkeypatch):
    monkeypatch.setattr(report, "manifest", lambda root, name: [])
    result = report.coverage(str(tmp_path))
    assert result["start"] is None
    assert all(source["status"] == "unavailable" for source in result["sources"])
