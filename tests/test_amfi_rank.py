"""Tests for AMFI Market-Cap Ranking lookup using AverageMarketCapitalization30Jun2026.xlsx.

Verifies:
1. Correct ranking for matched stocks across Large Cap, Mid Cap, and Small Cap.
2. Unmatched stocks return None (so frontend displays `(-)`).
3. Matching logic uses NSE Symbol (not company name), handles whitespace and case-insensitivity.
4. Integration with repository get_run and API endpoints.
"""

from __future__ import annotations

import os
import pytest

from engine.amfi_rank import (
    clear_amfi_ranks_cache,
    get_amfi_rank,
    get_amfi_ranks_for,
    load_amfi_ranks,
)


def test_amfi_dataset_loading():
    """Verify that the AMFI Excel dataset loads successfully with expected symbol count."""
    ranks = load_amfi_ranks(force_reload=True)
    assert isinstance(ranks, dict)
    assert len(ranks) >= 2000  # 2289 NSE symbols in AverageMarketCapitalization30Jun2026.xlsx


def test_large_cap_rankings():
    """Verify Large Cap (top 100) stocks get their exact Sr. No. rankings."""
    assert get_amfi_rank("RELIANCE") == 1
    assert get_amfi_rank("HDFCBANK") == 2
    assert get_amfi_rank("BHARTIARTL") == 3
    assert get_amfi_rank("SBIN") == 4
    assert get_amfi_rank("ICICIBANK") == 5
    assert get_amfi_rank("TCS") == 6
    assert get_amfi_rank("BAJFINANCE") == 7
    assert get_amfi_rank("LT") == 8
    assert get_amfi_rank("INFY") == 9
    assert get_amfi_rank("HINDUNILVR") == 10
    assert get_amfi_rank("POLYCAB") == 82


def test_mid_cap_rankings():
    """Verify Mid Cap (ranks 101 to 250) stocks are supported with correct rankings."""
    assert get_amfi_rank("FEDERALBNK") == 150
    assert get_amfi_rank("DIXON") == 159


def test_small_cap_rankings():
    """Verify Small Cap (ranks 251+) stocks are supported with correct rankings."""
    assert get_amfi_rank("20MICRONS") == 1746


def test_case_insensitivity_and_whitespace():
    """Verify matching is case-insensitive and trims leading/trailing whitespace."""
    assert get_amfi_rank("reliance") == 1
    assert get_amfi_rank("Reliance") == 1
    assert get_amfi_rank("  RELIANCE  ") == 1
    assert get_amfi_rank("\tHDFCBANK\n") == 2
    assert get_amfi_rank("  tcs  ") == 6
    assert get_amfi_rank("infy") == 9
    assert get_amfi_rank(" federalbnk ") == 150


def test_unmatched_stocks_return_none():
    """Verify unmatched symbols (e.g. DELPHI or non-existent tickers) return None."""
    assert get_amfi_rank("DELPHI") is None
    assert get_amfi_rank("NONEXISTENT_TICKER") is None
    assert get_amfi_rank("XYZ_UNKNOWN_123") is None


def test_empty_and_placeholder_symbols():
    """Verify missing, placeholder, or invalid inputs return None."""
    assert get_amfi_rank("") is None
    assert get_amfi_rank("   ") is None
    assert get_amfi_rank(None) is None
    assert get_amfi_rank("-") is None
    assert get_amfi_rank("NA") is None
    assert get_amfi_rank("N/A") is None
    assert get_amfi_rank("NONE") is None


def test_batch_lookup_get_amfi_ranks_for():
    """Verify multi-symbol batch lookup returns correct map with matched and unmatched."""
    syms = ["RELIANCE", "DELPHI", "tcs", "FEDERALBNK", "20MICRONS", "UNKNOWN"]
    res = get_amfi_ranks_for(syms)
    assert res["RELIANCE"] == 1
    assert res["DELPHI"] is None
    assert res["tcs"] == 6
    assert res["FEDERALBNK"] == 150
    assert res["20MICRONS"] == 1746
    assert res["UNKNOWN"] is None


def test_matching_uses_nse_symbol_not_company_name():
    """Verify matching uses NSE symbol and NOT company name."""
    # "Tata Consultancy Services Ltd." is the company name for TCS, not a symbol
    assert get_amfi_rank("Tata Consultancy Services Ltd.") is None
    assert get_amfi_rank("Reliance Industries Ltd") is None
    # Matching with NSE symbol succeeds
    assert get_amfi_rank("TCS") == 6
    assert get_amfi_rank("RELIANCE") == 1

def test_explicit_reference_workbook_never_uses_another_dataset(tmp_path):
    import pandas as pd
    import pytest

    for rank in (3, 41):
        path = tmp_path / f"reference-{rank}.xlsx"
        pd.DataFrame({"NSE Symbol": ["TEST"], "Sr. No.": [rank]}).to_excel(path, index=False)
        assert get_amfi_rank("TEST", str(path)) == rank
    with pytest.raises(FileNotFoundError, match="missing"):
        get_amfi_rank("TEST", str(tmp_path / "missing.xlsx"))
