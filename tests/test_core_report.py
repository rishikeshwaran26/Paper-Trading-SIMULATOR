from engine.core_report import first_analysis


def test_opening_analyses_apply_exact_five_and_ten_percent_boundaries(tmp_path):
    cache = tmp_path / "bhavcopy_cache"
    cache.mkdir()
    header = "SYMBOL,SERIES,PREV_CLOSE,OPEN_PRICE,HIGH_PRICE,LOW_PRICE,CLOSE_PRICE\n"
    (cache / "2024-01-05.csv").write_text(header + "".join(
        f"{symbol},EQ,100,105,120,105,120\n"
        for symbol in ("BELOW", "EXACT", "ABOVE", "MISSING", "NO_CLOSE", "AT_TEN", "OVER_TEN")
    ))
    (cache / "2024-01-08.csv").write_text(header
        + "BELOW,EQ,120,125.99,130,122,125\n"
        + "EXACT,EQ,120,126,130,122,125\n"
        + "ABOVE,EQ,120,126.01,130,122,125\n"
        + "NO_CLOSE,EQ,120,127,130,122,\n"
        + "AT_TEN,EQ,120,132,140,122,130\n"
        + "OVER_TEN,EQ,120,132.01,140,122,130\n")

    report = first_analysis(str(tmp_path))
    matches = {match["symbol"]: match for match in report["days"][0]["matches"]}
    assert len(matches) == 7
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
    assert matches["ABOVE"]["next_date"] == "2024-01-08"
    assert matches["ABOVE"]["next_close_pct"] < matches["ABOVE"]["next_open_pct"]
    assert matches["NO_CLOSE"]["next_close_pct"] is None
