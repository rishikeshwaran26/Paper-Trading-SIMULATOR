import csv

from datetime import date

from engine.top_gainers import analyze


def write_day(folder, day, rows):
    path = folder / f"{day}.csv"
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=["SYMBOL", "SERIES", "CLOSE_PRICE", "HIGH_PRICE", "LOW_PRICE"])
        writer.writeheader()
        writer.writerows(rows)


def test_top_gainers_use_first_and_last_available_closes_and_rank_by_change(tmp_path):
    cache = tmp_path / "bhavcopy_cache"
    cache.mkdir()
    write_day(cache, "2025-01-02", [
        {"SYMBOL": "AAA", "SERIES": "EQ", "CLOSE_PRICE": 100, "HIGH_PRICE": 110, "LOW_PRICE": 90},
        {"SYMBOL": "BBB", "SERIES": "EQ", "CLOSE_PRICE": 50, "HIGH_PRICE": 55, "LOW_PRICE": 45},
        {"SYMBOL": "FUND", "SERIES": "MF", "CLOSE_PRICE": 10, "HIGH_PRICE": 10, "LOW_PRICE": 10},
    ])
    write_day(cache, "2025-12-30", [
        {"SYMBOL": "AAA", "SERIES": "EQ", "CLOSE_PRICE": 150, "HIGH_PRICE": 160, "LOW_PRICE": 140},
        {"SYMBOL": "BBB", "SERIES": "EQ", "CLOSE_PRICE": 100, "HIGH_PRICE": 110, "LOW_PRICE": 90},
    ])

    result = analyze(str(tmp_path), date(2025, 1, 1), date(2025, 12, 31), min_trading_days=2)

    assert result["eligible"] == 2
    assert result["rows"][0]["symbol"] == "BBB"
    assert result["rows"][0]["start_close"] == 50
    assert result["rows"][0]["end_close"] == 100
    assert result["rows"][0]["change_pct"] == 100
    assert result["rows"][1]["change_pct"] == 50


def test_minimum_trading_days_filters_symbols(tmp_path):
    cache = tmp_path / "bhavcopy_cache"
    cache.mkdir()
    write_day(cache, "2025-01-02", [{"SYMBOL": "AAA", "SERIES": "EQ", "CLOSE_PRICE": 100, "HIGH_PRICE": 110, "LOW_PRICE": 90}])
    result = analyze(str(tmp_path), date(2025, 1, 1), date(2025, 12, 31), min_trading_days=2)
    assert result["eligible"] == 0
    assert result["rows"] == []
