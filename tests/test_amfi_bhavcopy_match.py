"""Tests for Bhav Copy to AMFI historical symbol and date matching."""

import pytest
from scripts.verify_amfi_bhavcopy_match import lookup_symbol_date, load_amfi_index


@pytest.fixture
def controlled_index():
    """Controlled fixture representing multiple AMFI periods and symbols."""
    return {
        "RELIANCE": [
            {
                "nse_symbol": "RELIANCE",
                "effective_start": "2024-07-01",
                "effective_end": "2024-12-31",
                "classification": "Large Cap",
                "avg_market_cap_cr": 1947848.37,
                "amfi_file": "2024-H1.xlsx",
            },
            {
                "nse_symbol": "RELIANCE",
                "effective_start": "2025-01-01",
                "effective_end": "2025-06-30",
                "classification": "Large Cap",
                "avg_market_cap_cr": 1897034.32,
                "amfi_file": "2024-H2.xlsx",
            },
        ],
        "CUMMINSIND": [
            {
                "nse_symbol": "CUMMINSIND",
                "effective_start": "2024-07-01",
                "effective_end": "2024-12-31",
                "classification": "Mid Cap",
                "avg_market_cap_cr": 82452.90,
                "amfi_file": "2024-H1.xlsx",
            },
            {
                "nse_symbol": "CUMMINSIND",
                "effective_start": "2025-01-01",
                "effective_end": "2025-06-30",
                "classification": "Large Cap",
                "avg_market_cap_cr": 101323.93,
                "amfi_file": "2024-H2.xlsx",
            },
        ],
        "DUPLICATE_SYM": [
            {
                "nse_symbol": "DUPLICATE_SYM",
                "effective_start": "2025-01-01",
                "effective_end": "2025-06-30",
                "classification": "Small Cap",
                "avg_market_cap_cr": 500.0,
                "amfi_file": "2024-H2.xlsx",
            },
            {
                "nse_symbol": "DUPLICATE_SYM",
                "effective_start": "2025-01-01",
                "effective_end": "2025-06-30",
                "classification": "Small Cap",
                "avg_market_cap_cr": 500.0,
                "amfi_file": "2024-H2.xlsx",
            },
        ],
    }


def test_exact_symbol_match(controlled_index):
    """Verify exact symbol match returns MATCHED with correct record."""
    status, rec, count = lookup_symbol_date(controlled_index, "RELIANCE", "2024-08-15")
    assert status == "MATCHED"
    assert count == 1
    assert rec["nse_symbol"] == "RELIANCE"
    assert rec["classification"] == "Large Cap"
    assert rec["amfi_file"] == "2024-H1.xlsx"


def test_correct_date_period_match(controlled_index):
    """Verify period transitions return correct file and classification for same symbol."""
    # In 2024-H1 period (ending 2024-12-31), Cummins was Mid Cap
    status1, rec1, _ = lookup_symbol_date(controlled_index, "CUMMINSIND", "2024-09-15")
    assert status1 == "MATCHED"
    assert rec1["classification"] == "Mid Cap"
    assert rec1["amfi_file"] == "2024-H1.xlsx"

    # In 2024-H2 period (starting 2025-01-01), Cummins was Large Cap
    status2, rec2, _ = lookup_symbol_date(controlled_index, "CUMMINSIND", "2025-03-15")
    assert status2 == "MATCHED"
    assert rec2["classification"] == "Large Cap"
    assert rec2["amfi_file"] == "2024-H2.xlsx"


def test_date_at_effective_start(controlled_index):
    """Verify lookup on exact effective_start date matches correctly."""
    status, rec, count = lookup_symbol_date(controlled_index, "RELIANCE", "2025-01-01")
    assert status == "MATCHED"
    assert count == 1
    assert rec["amfi_file"] == "2024-H2.xlsx"
    assert rec["effective_start"] == "2025-01-01"


def test_date_at_effective_end(controlled_index):
    """Verify lookup on exact effective_end date matches correctly."""
    status, rec, count = lookup_symbol_date(controlled_index, "RELIANCE", "2024-12-31")
    assert status == "MATCHED"
    assert count == 1
    assert rec["amfi_file"] == "2024-H1.xlsx"
    assert rec["effective_end"] == "2024-12-31"


def test_date_outside_period(controlled_index):
    """Verify dates before earliest or after latest period return UNMATCHED."""
    # Before 2024-07-01
    status_before, rec_before, count_before = lookup_symbol_date(controlled_index, "RELIANCE", "2024-06-30")
    assert status_before == "UNMATCHED"
    assert rec_before is None
    assert count_before == 0

    # After 2025-06-30
    status_after, rec_after, count_after = lookup_symbol_date(controlled_index, "RELIANCE", "2025-07-01")
    assert status_after == "UNMATCHED"
    assert rec_after is None
    assert count_after == 0


def test_symbol_not_found(controlled_index):
    """Verify unknown symbol returns UNMATCHED with zero candidates."""
    status, rec, count = lookup_symbol_date(controlled_index, "NONEXISTENT", "2024-10-15")
    assert status == "UNMATCHED"
    assert rec is None
    assert count == 0


def test_duplicate_amfi_match_detection(controlled_index):
    """Verify that multiple matching periods for the same date are detected and flagged."""
    status, rec, count = lookup_symbol_date(controlled_index, "DUPLICATE_SYM", "2025-03-01")
    assert status == "MULTIPLE"
    assert count == 2
    assert rec is None


def test_classification_returned_correctly(controlled_index):
    """Verify classification and market cap values are accurately preserved."""
    status, rec, _ = lookup_symbol_date(controlled_index, "CUMMINSIND", "2025-01-01")
    assert status == "MATCHED"
    assert rec["classification"] == "Large Cap"
    assert rec["avg_market_cap_cr"] == 101323.93


def test_real_amfi_csv_integration():
    """Integration test against actual data/amfi_historical.csv."""
    real_index = load_amfi_index()

    # Bellwether test
    status, rec, _ = lookup_symbol_date(real_index, "TCS", "2024-08-15")
    assert status == "MATCHED"
    assert rec["classification"] == "Large Cap"
    assert rec["amfi_file"] == "2024-H1.xlsx"

    # Mid Cap test
    status_rvnl, rec_rvnl, _ = lookup_symbol_date(real_index, "RVNL", "2024-08-15")
    assert status_rvnl == "MATCHED"
    assert rec_rvnl["classification"] == "Mid Cap"

    # Promoted to Large Cap in subsequent period
    status_rvnl2, rec_rvnl2, _ = lookup_symbol_date(real_index, "RVNL", "2025-01-15")
    assert status_rvnl2 == "MATCHED"
    assert rec_rvnl2["classification"] == "Large Cap"
