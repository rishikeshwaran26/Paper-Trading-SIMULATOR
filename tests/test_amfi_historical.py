"""Focused unit and integration tests for backend AMFI historical market-cap lookup."""

import os
from datetime import date, datetime
import pytest

from engine.amfi_historical import (
    AmfiDataIntegrityError,
    clear_amfi_cache,
    get_market_cap_classification,
    load_amfi_historical_index,
)


@pytest.fixture(autouse=True)
def reset_cache():
    """Ensure in-memory cache is fresh before each test."""
    clear_amfi_cache()
    yield
    clear_amfi_cache()


# ---------------------------------------------------------------------------
# Real Data Integration Tests (using data/amfi_historical.csv)
# ---------------------------------------------------------------------------


def test_exact_symbol_match_real_data():
    """Verify exact symbol match against real historical AMFI dataset."""
    result = get_market_cap_classification("RELIANCE", "2024-08-15")
    assert result == "Large Cap"


def test_whitespace_around_symbol():
    """Verify leading and trailing whitespace around symbol is stripped."""
    assert get_market_cap_classification("  RELIANCE  ", "2024-08-15") == "Large Cap"
    assert get_market_cap_classification("\tTCS\n", "2024-08-15") == "Large Cap"
    assert get_market_cap_classification("   INFY   ", "2024-08-15") == "Large Cap"


def test_correct_historical_period():
    """Verify symbol moving tiers between historical periods returns the period-accurate tier."""
    # CUMMINSIND was Mid Cap in 2024-H1 file (effective 2024-07-01 to 2024-12-31)
    # and was promoted to Large Cap in 2024-H2 file (effective 2025-01-01 to 2025-06-30)
    mid_cap_period = get_market_cap_classification("CUMMINSIND", "2024-09-15")
    assert mid_cap_period == "Mid Cap"

    large_cap_period = get_market_cap_classification("CUMMINSIND", "2025-03-15")
    assert large_cap_period == "Large Cap"


def test_date_exactly_equal_to_effective_start():
    """Verify trade date on the exact boundary effective_start matches correctly."""
    # Effective period 2025-01-01 to 2025-06-30 starts exactly on 2025-01-01
    assert get_market_cap_classification("RELIANCE", "2025-01-01") == "Large Cap"
    assert get_market_cap_classification("CUMMINSIND", "2025-01-01") == "Large Cap"


def test_date_exactly_equal_to_effective_end():
    """Verify trade date on the exact boundary effective_end matches correctly."""
    # Effective period 2024-07-01 to 2024-12-31 ends exactly on 2024-12-31
    assert get_market_cap_classification("RELIANCE", "2024-12-31") == "Large Cap"
    assert get_market_cap_classification("CUMMINSIND", "2024-12-31") == "Mid Cap"


def test_date_outside_period():
    """Verify dates before earliest dataset or after latest dataset return None."""
    # Date prior to earliest effective period (2020-01-01)
    assert get_market_cap_classification("RELIANCE", "2018-05-10") is None
    # Date beyond latest effective period (2026-12-31)
    assert get_market_cap_classification("RELIANCE", "2028-01-01") is None


def test_symbol_not_found():
    """Verify unknown or unlisted ticker returns None."""
    assert get_market_cap_classification("NONEXISTENT_TICKER_XYZ", "2024-08-15") is None


def test_known_large_cap():
    """Verify established large cap companies return 'Large Cap'."""
    assert get_market_cap_classification("TCS", "2024-08-15") == "Large Cap"
    assert get_market_cap_classification("HDFCBANK", "2024-08-15") == "Large Cap"
    assert get_market_cap_classification("INFY", "2024-08-15") == "Large Cap"
    assert get_market_cap_classification("SBIN", "2024-08-15") == "Large Cap"


def test_known_mid_cap():
    """Verify known mid cap companies return 'Mid Cap'."""
    # RVNL in 2024-H2 (effective 2024-07-01 to 2024-12-31) was Rank 137 -> Mid Cap
    assert get_market_cap_classification("RVNL", "2024-08-15") == "Mid Cap"
    assert get_market_cap_classification("POLYCAB", "2024-08-15") == "Mid Cap"


def test_known_small_cap():
    """Verify known small cap companies return 'Small Cap'."""
    assert get_market_cap_classification("20MICRONS", "2024-08-15") == "Small Cap"
    assert get_market_cap_classification("ACCELYA", "2024-08-15") == "Small Cap"
    assert get_market_cap_classification("DPSCLTD", "2024-08-15") == "Small Cap"
    assert get_market_cap_classification("3IINFOTECH", "2020-03-15") == "Small Cap"


def test_no_guessing_for_unknown_symbols():
    """Verify function returns None without guessing for ETF or non-equity symbols."""
    # ETFs trade in Bhav Copy with SERIES='EQ' but are not categorized by AMFI
    assert get_market_cap_classification("BANKBEES", "2024-08-15") is None
    assert get_market_cap_classification("NIFTYBEES", "2024-08-15") is None
    assert get_market_cap_classification("CPSEETF", "2024-08-15") is None


def test_date_type_support():
    """Verify function accepts str, date, and datetime objects."""
    dt_str = "2024-08-15"
    d_obj = date(2024, 8, 15)
    dt_obj = datetime(2024, 8, 15, 14, 30, 0)

    res_str = get_market_cap_classification("RELIANCE", dt_str)
    res_date = get_market_cap_classification("RELIANCE", d_obj)
    res_dt = get_market_cap_classification("RELIANCE", dt_obj)

    assert res_str == "Large Cap"
    assert res_date == "Large Cap"
    assert res_dt == "Large Cap"


def test_invalid_symbol_or_date_inputs():
    """Verify empty/None symbol or date gracefully returns None."""
    assert get_market_cap_classification("", "2024-08-15") is None
    assert get_market_cap_classification("   ", "2024-08-15") is None
    assert get_market_cap_classification(None, "2024-08-15") is None
    assert get_market_cap_classification("RELIANCE", None) is None
    assert get_market_cap_classification("RELIANCE", "") is None


# ---------------------------------------------------------------------------
# Controlled Fixture Tests (Data Integrity & Error Handling)
# ---------------------------------------------------------------------------


def test_multiple_match_raises_data_integrity_error(tmp_path):
    """Verify that multiple matching rows for the same symbol/date raise an AmfiDataIntegrityError."""
    corrupted_csv = tmp_path / "corrupted_amfi.csv"
    corrupted_csv.write_text(
        "nse_symbol,effective_start,effective_end,classification,avg_market_cap_cr,amfi_file,company_name,isin\n"
        "TESTSYM,2024-07-01,2024-12-31,Large Cap,100000.0,2024-H1.xlsx,Test Company,INE123A01010\n"
        "TESTSYM,2024-07-01,2024-12-31,Mid Cap,50000.0,2024-H1.xlsx,Test Company,INE123A01010\n",
        encoding="utf-8",
    )

    with pytest.raises(AmfiDataIntegrityError, match="Multiple AMFI records"):
        get_market_cap_classification("TESTSYM", "2024-08-15", csv_path=str(corrupted_csv))


def test_custom_csv_path_loading(tmp_path):
    """Verify custom csv_path can be loaded cleanly."""
    custom_csv = tmp_path / "custom_amfi.csv"
    custom_csv.write_text(
        "nse_symbol,effective_start,effective_end,classification,avg_market_cap_cr,amfi_file,company_name,isin\n"
        "MOCKSYM,2025-01-01,2025-06-30,Small Cap,150.0,2024-H2.xlsx,Mock Corp,INE999A01019\n",
        encoding="utf-8",
    )

    assert get_market_cap_classification("MOCKSYM", "2025-02-10", csv_path=str(custom_csv)) == "Small Cap"
    assert get_market_cap_classification("MOCKSYM", "2024-12-31", csv_path=str(custom_csv)) is None

# Synthetic ranks use the event's effective period across all three cap groups.
def test_historical_rank_uses_applicable_dataset_only(tmp_path):
    from engine.amfi_historical import load_amfi_dataset

    path = tmp_path / "test.csv"
    path.write_text(
        "nse_symbol,effective_start,effective_end,classification,amfi_rank\n"
        "LARGE,2026-07-01,2026-12-31,Large Cap,1\n"
        "MID,2026-07-01,2026-12-31,Mid Cap,104\n"
        "SMALL,2026-07-01,2026-12-31,Small Cap,2077\n"
        "LARGE,2021-01-01,2021-06-30,Large Cap,10\n"
        "MID,2021-01-01,2021-06-30,Mid Cap,139\n"
        "SMALL,2021-01-01,2021-06-30,Small Cap,318\n"
        "LARGE,2021-07-01,2021-12-31,Large Cap,4\n"
        "SMALL,2021-07-01,2021-12-31,Small Cap,\n",
        encoding="utf-8",
    )
    history = load_amfi_dataset(str(path))
    assert history.warning is None
    for symbol, date_rank in ((" LARGE ", 10), ("mid", 139), ("SMALL", 318)):
        assert history.rank(symbol, "2021-06-30") == date_rank
        assert history.rank(symbol, "2019-01-01") is None
    assert history.rank("LARGE", "2021-07-01") == 4
    assert history.rank("MID", "2021-07-01") is None  # absent symbol, cannot carry old value
    assert history.rank("SMALL", "2021-07-01") is None  # source rank unavailable
    assert history.rank("LARGE", "2023-06-05") is None
    assert not history.covers("2023-06-05")
    assert history.covers("2021-01-01")
    assert history.classification("DELPHI", "2021-01-01") is None


def test_missing_and_legacy_csv_return_actionable_diagnostics(tmp_path):
    from engine.amfi_historical import load_amfi_dataset

    path = tmp_path / "historical.csv"
    history = load_amfi_dataset(str(path))
    assert history.rank("ABC", "2021-02-01") is None
    assert history.classification("ABC", "2021-02-01") is None
    assert str(path) in history.warning and "scripts.normalize_amfi" in history.warning
    with pytest.raises(FileNotFoundError, match="scripts.normalize_amfi"):
        load_amfi_historical_index(str(path))
    path.write_text(
        "nse_symbol,effective_start,effective_end,classification\n"
        "ABC,2021-01-01,2021-06-30,Small Cap\n", encoding="utf-8",
    )
    legacy = load_amfi_dataset(str(path))
    assert legacy.classification("ABC", "2021-02-01") == "Small Cap"
    assert legacy.rank("ABC", "2021-02-01") is None
    assert "amfi_rank" in legacy.warning
    # Replacing the normalized CSV picks up new rank data in the same process.
    replacement = tmp_path / "rebuilt.csv"
    replacement.write_text(
        "nse_symbol,effective_start,effective_end,classification,amfi_rank\n"
        "ABC,2021-01-01,2021-06-30,Small Cap,333\n", encoding="utf-8",
    )
    replacement.replace(path)
    assert load_amfi_dataset(str(path)).rank("ABC", "2021-02-01") == 333
    path.unlink()
    assert load_amfi_dataset(str(path)).classification("ABC", "2021-02-01") is None


@pytest.mark.parametrize("payload", [
    "symbol,rank\nABC,123\n",
    "nse_symbol,effective_start,effective_end,classification,amfi_rank\n"
    "ABC,2021-01-01,2021-06-30,Small Cap,-1\n",
    "nse_symbol,effective_start,effective_end,classification,amfi_rank\n"
    "ABC,2021-02-31,2021-06-30,Small Cap,123\n",
])
def test_corrupt_dataset_has_diagnostic_and_no_fabricated_results(tmp_path, payload):
    from engine.amfi_historical import load_amfi_dataset

    path = tmp_path / "bad.csv"
    path.write_text(payload, encoding="utf-8")
    history = load_amfi_dataset(str(path))
    assert "scripts.normalize_amfi" in history.warning
    assert history.rank("ABC", "2021-04-04") is None
    assert history.classification("ABC", "2021-04-04") is None
