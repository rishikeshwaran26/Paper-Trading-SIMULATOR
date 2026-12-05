from datetime import datetime, timedelta, timezone

import pytest

from engine.core_intraday import _scan, opening_windows, window_moves
from engine.core_report import first_analysis


def test_opening_analyses_apply_exact_five_and_ten_percent_boundaries(tmp_path):
    cache = tmp_path / "bhavcopy_cache"
    cache.mkdir()
    header = "SYMBOL,SERIES,PREV_CLOSE,OPEN_PRICE,HIGH_PRICE,LOW_PRICE,CLOSE_PRICE\n"
    (cache / "2024-01-05.csv").write_text(header + "".join(
        f"{symbol},EQ,100,105,120,105,120\n"
        for symbol in ("BELOW", "EXACT", "ABOVE", "MISSING", "NO_CLOSE", "AT_TEN", "OVER_TEN", "FLAT", "NEGATIVE")
    ))
    (cache / "2024-01-08.csv").write_text(header
        + "BELOW,EQ,120,125.99,130,122,125\n"
        + "EXACT,EQ,120,126,130,122,125\n"
        + "ABOVE,EQ,120,126.01,130,122,125\n"
        + "NO_CLOSE,EQ,120,127,130,122,\n"
        + "AT_TEN,EQ,120,132,140,122,130\n"
        + "OVER_TEN,EQ,120,132.01,140,122,130\n"
        + "FLAT,EQ,120,120,130,110,125\n"
        + "NEGATIVE,EQ,120,119.99,130,110,125\n")

    report = first_analysis(str(tmp_path))
    matches = {match["symbol"]: match for match in report["days"][0]["matches"]}
    assert len(matches) == 9
    assert matches["BELOW"]["opens_above_five_pct"] is False
    assert matches["EXACT"]["opens_above_five_pct"] is False
    assert matches["MISSING"]["opens_above_five_pct"] is None
    assert {symbol for symbol, match in matches.items() if match["opens_above_five_pct"]} == {
        "ABOVE", "NO_CLOSE", "AT_TEN", "OVER_TEN",
    }
    assert {symbol for symbol, match in matches.items() if match["opens_five_to_ten_pct"]} == {
        "ABOVE", "NO_CLOSE", "AT_TEN",
    }
    assert matches["MISSING"]["opens_five_to_ten_pct"] is None
    assert {symbol for symbol, match in matches.items() if match["opens_below_five_pct"]} == {
        "BELOW", "FLAT", "NEGATIVE",
    }
    assert matches["EXACT"]["opens_below_five_pct"] is False
    assert matches["MISSING"]["opens_below_five_pct"] is None
    assert {symbol for symbol, match in matches.items() if match["opens_above_ten_pct"]} == {"OVER_TEN"}
    assert matches["AT_TEN"]["opens_above_ten_pct"] is False
    assert matches["MISSING"]["opens_above_ten_pct"] is None
    assert matches["ABOVE"]["next_date"] == "2024-01-08"
    assert matches["ABOVE"]["next_close_pct"] < matches["ABOVE"]["next_open_pct"]
    assert matches["NO_CLOSE"]["next_close_pct"] is None
    assert {symbol: match["main_gap_band"] for symbol, match in matches.items()
            if match["main_gap_band"] is not None} == {"ABOVE": 6, "NO_CLOSE": 6}


@pytest.mark.parametrize("limit", range(6, 11))
def test_opening_range_includes_its_upper_limit(tmp_path, limit):
    cache = tmp_path / "bhavcopy_cache"
    cache.mkdir()
    header = "SYMBOL,SERIES,PREV_CLOSE,OPEN_PRICE,HIGH_PRICE,LOW_PRICE,CLOSE_PRICE\n"
    (cache / "2024-01-05.csv").write_text(header
        + "EXACT,EQ,100,105,120,105,120\n"
        + "ABOVE,EQ,100,105,120,105,120\n")
    opening_cents = 120 * (100 + limit)
    exact = f"{opening_cents // 100}.{opening_cents % 100:02}"
    above = f"{(opening_cents + 1) // 100}.{(opening_cents + 1) % 100:02}"
    (cache / "2024-01-08.csv").write_text(header
        + f"EXACT,EQ,120,{exact},140,122,130\n"
        + f"ABOVE,EQ,120,{above},140,122,130\n")

    matches = first_analysis(str(tmp_path))["days"][0]["matches"]
    included = [m["symbol"] for m in matches
                if m["open_gap_ceiling"] is not None and m["open_gap_ceiling"] <= limit]
    assert included == ["EXACT"]
    assert {m["symbol"]: m["main_gap_band"] for m in matches} == {
        "EXACT": limit if limit < 10 else None,
        "ABOVE": limit + 1 if limit < 10 else None,
    }


def test_market_cap_uses_freeze_date_and_preserves_unclassified_matches(tmp_path):
    cache = tmp_path / "bhavcopy_cache"
    cache.mkdir()
    header = "SYMBOL,SERIES,PREV_CLOSE,OPEN_PRICE,HIGH_PRICE,LOW_PRICE,CLOSE_PRICE\n"
    for session in ("2024-06-28", "2024-07-01"):
        (cache / f"{session}.csv").write_text(header
            + "CHANGES,EQ,100,105,120,105,120\n"
            + "NO_AMFI,EQ,100,105,120,105,120\n")

    original = first_analysis(str(tmp_path))
    assert original["market_cap_available"] is False
    assert original["total_count"] == 4
    amfi = tmp_path / "amfi_historical.csv"
    amfi.write_text("nse_symbol,effective_start,effective_end,classification,amfi_rank\n"
                    "CHANGES,2024-01-01,2024-06-30,Large Cap,45\n"
                    "CHANGES,2024-07-01,2024-12-31,Mid Cap,140\n")
    report = first_analysis(str(tmp_path))
    assert report["market_cap_available"] is True
    assert report["total_count"] == original["total_count"]
    assert report["days"][0]["matches"][0]["next_date"] == "2024-07-01"
    assert [
        {m["symbol"]: m["market_cap"] for m in day["matches"]} for day in report["days"]
    ] == [
        {"CHANGES": "Large Cap", "NO_AMFI": None},
        {"CHANGES": "Mid Cap", "NO_AMFI": None},
    ]
    assert original["days"][0]["matches"][0]["market_cap"] is None


def test_opening_windows_use_last_included_close_and_running_low():
    bars = [(i * 60, 106, 110, 103, 108) for i in range(61)]
    bars[29] = (29 * 60, 106, 110, 101, 105)
    bars[30] = (30 * 60, 106, 110, 98, 109)
    bars[59] = (59 * 60, 106, 110, 102, 104)
    bars[60] = (60 * 60, 106, 110, 90, 91)
    actual = window_moves(bars, 106, 100)
    assert actual["30"] == {"close": 5, "low": 1}
    assert actual["60"] == {"close": 4, "low": -2}
    assert "60" not in window_moves(bars[:30] + bars[31:], 106, 100)
    assert window_moves(bars, 53, 100) == {}


@pytest.mark.parametrize("minutes", [1, 2, 5, 10])
def test_short_opening_window_excludes_the_cutoff_candle(minutes):
    bars = [(i * 60, 106, 110, 103, 108) for i in range(minutes)]
    bars[-1] = ((minutes - 1) * 60, 106, 110, 101, 104)
    bars.append((minutes * 60, 106, 110, 80, 85))
    assert window_moves(bars, 106, 100)[str(minutes)] == {"close": 4, "low": 1}
    assert str(minutes) not in window_moves(bars[:minutes - 1], 106, 100)


def test_opening_window_scan_joins_shards_and_skips_missing_sessions(tmp_path):
    import duckdb

    start = datetime(2025, 1, 3, 3, 45, tzinfo=timezone.utc)
    files = [tmp_path / "part1.parquet", tmp_path / "part2.parquet"]
    with duckdb.connect() as db:
        db.execute("CREATE TABLE bars(symbol VARCHAR, timestamp TIMESTAMPTZ, open DOUBLE, high DOUBLE, low DOUBLE, close DOUBLE)")
        for file, minutes in zip(files, (range(-1, 20), range(20, 31))):
            db.execute("DELETE FROM bars")
            db.executemany("INSERT INTO bars VALUES (?, ?, ?, ?, ?, ?)", [
                ("A", start + timedelta(minutes=i), 106, 110, 102 if 0 <= i < 30 else 80, 105)
                for i in minutes
            ])
            db.execute("COPY bars TO ? (FORMAT PARQUET)", [str(file)])
    wanted = {
        ("A", int(start.timestamp())): ("2025-01-03", 106, 100),
        ("MISSING", int(start.timestamp())): ("2025-01-03", 106, 100),
    }
    actual = _scan(files, wanted)
    assert set(actual) == {"A|2025-01-03"}
    assert actual["A|2025-01-03"]["30"] == {"close": 5, "low": 2}
    assert "60" not in actual["A|2025-01-03"]
    assert opening_windows(str(tmp_path)) == {"archive_available": False, "windows": {}}
