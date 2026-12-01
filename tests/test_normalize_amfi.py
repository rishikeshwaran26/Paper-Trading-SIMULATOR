"""Tests for AMFI historical classification dataset normalizer."""

import os
import tempfile
import pandas as pd
import pytest

from scripts.normalize_amfi import (
    clean_float,
    clean_str,
    get_effective_dates,
    normalize_all_amfi,
    normalize_classification,
    process_amfi_file,
)

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "amfi")


def test_effective_date_mapping():
    """Verify effective date range mapping according to locked project convention."""
    assert get_effective_dates("2019-H2") == ("2020-01-01", "2020-06-30")
    assert get_effective_dates("2020-H1") == ("2020-07-01", "2020-12-31")
    assert get_effective_dates("2024-H1") == ("2024-07-01", "2024-12-31")
    assert get_effective_dates("2024-H2") == ("2025-01-01", "2025-06-30")
    assert get_effective_dates("2025-H2") == ("2026-01-01", "2026-06-30")
    assert get_effective_dates("2026-H1") == ("2026-07-01", "2026-12-31")

    with pytest.raises(ValueError):
        get_effective_dates("2024-H3")
    with pytest.raises(ValueError):
        get_effective_dates("invalid")


def test_clean_str_placeholders():
    """Verify placeholders and whitespace are normalized correctly."""
    assert clean_str("  RELIANCE  ") == "RELIANCE"
    assert clean_str("-") is None
    assert clean_str("NA") is None
    assert clean_str("N/A") is None
    assert clean_str("None") is None
    assert clean_str("nan") is None
    assert clean_str("") is None
    assert clean_str("   ") is None
    assert clean_str(None) is None


def test_clean_float():
    """Verify float cleaning handles formatting and placeholders."""
    assert clean_float("1,234.56") == 1234.56
    assert clean_float(1234.56) == 1234.56
    assert clean_float("-") is None
    assert clean_float("None") is None
    assert clean_float("") is None
    assert clean_float(None) is None


def test_normalize_classification():
    """Verify classification values are standardized."""
    assert normalize_classification("Large Cap") == "Large Cap"
    assert normalize_classification("large cap") == "Large Cap"
    assert normalize_classification("Mid Cap") == "Mid Cap"
    assert normalize_classification("Small Cap") == "Small Cap"
    assert normalize_classification("not a large cap") is None
    assert normalize_classification(None) is None


def test_ghost_rows_removed():
    """Verify ghost rows with only Sr. No. are removed."""
    # 2023-H1 has 9 ghost rows at the bottom (Sr. No. 5064-5072)
    fpath = os.path.join(DATA_DIR, "2023-H1.xlsx")
    records, stats = process_amfi_file(fpath)
    assert stats["ghost_count"] == 9


def test_no_isin_rows_not_merged(tmp_path):
    """Verify rows with blank or 'NA' ISIN are not merged together."""
    mock_data = {
        "Sr. No.": [1, 2],
        "Company name": ["Company A", "Company B"],
        "ISIN": ["NA", "-"],
        "BSE Symbol": ["A", "B"],
        "BSE 6 month Avg Total Market Cap in (Rs. Crs.)": [100.0, 200.0],
        "NSE Symbol": ["A_NSE", "B_NSE"],
        "NSE 6 month Avg Total Market Cap (Rs. Crs.)": [100.0, 200.0],
        "MSEI Symbol": [None, None],
        "MSEI 6 month Avg Total Market Cap in (Rs Crs.)": [None, None],
        "Average of All Exchanges (Rs. Cr.)": [100.0, 200.0],
        "Categorization as per SEBI Circular dated Oct 6, 2017": ["Small Cap", "Small Cap"],
    }
    df = pd.DataFrame(mock_data)
    mock_file = tmp_path / "2024-H1.xlsx"
    with pd.ExcelWriter(mock_file) as writer:
        pd.DataFrame([["Header row 0"]]).to_excel(writer, header=False, index=False)
        df.to_excel(writer, startrow=1, index=False)

    records, stats = process_amfi_file(str(mock_file))
    assert stats["merged_away_count"] == 0
    assert len(records) == 2
    symbols = {r["nse_symbol"] for r in records}
    assert symbols == {"A_NSE", "B_NSE"}


def test_duplicate_isin_merging(tmp_path):
    """Verify duplicate ISIN rows are merged, preserving NSE symbol and averaging exchange caps."""
    mock_data = {
        "Sr. No.": [10, 11],
        "Company name": ["Sample Corp", "Sample Corporation"],
        "ISIN": ["INE123456789", "INE123456789   "],
        "BSE Symbol": ["SAMPLE", None],
        "BSE 6 month Avg Total Market Cap in (Rs. Crs.)": [100.0, None],
        "NSE Symbol": ["SAMPLE", None],
        "NSE 6 month Avg Total Market Cap (Rs. Crs.)": [102.0, None],
        "MSEI Symbol": [None, "SAMPLE"],
        "MSEI 6 month Avg Total Market Cap in (Rs Crs.)": [None, 98.0],
        "Average of All Exchanges (Rs. Cr.)": [101.0, 98.0],
        "Categorization as per SEBI Circular dated Oct 6, 2017": ["Small Cap", "Small Cap"],
    }
    df = pd.DataFrame(mock_data)
    mock_file = tmp_path / "2024-H1.xlsx"
    with pd.ExcelWriter(mock_file) as writer:
        pd.DataFrame([["Title"]]).to_excel(writer, header=False, index=False)
        df.to_excel(writer, startrow=1, index=False)

    records, stats = process_amfi_file(str(mock_file))
    assert stats["merged_away_count"] == 1
    assert len(records) == 1
    rec = records[0]
    assert rec["nse_symbol"] == "SAMPLE"
    assert rec["company_name"] == "Sample Corp"
    assert rec["classification"] == "Small Cap"
    # Exchange caps are 100.0 (BSE), 102.0 (NSE), 98.0 (MSEI). Mean is exactly 100.0
    assert rec["avg_market_cap_cr"] == 100.0


def test_conflicting_classification_raises_error(tmp_path):
    """Verify that conflicting classifications for duplicate ISINs raise a ValueError."""
    mock_data = {
        "Sr. No.": [10, 11],
        "Company name": ["Sample Corp", "Sample Corp"],
        "ISIN": ["INE123456789", "INE123456789"],
        "BSE Symbol": ["SAMPLE", None],
        "BSE 6 month Avg Total Market Cap in (Rs. Crs.)": [100.0, None],
        "NSE Symbol": ["SAMPLE", None],
        "NSE 6 month Avg Total Market Cap (Rs. Crs.)": [102.0, None],
        "MSEI Symbol": [None, "SAMPLE"],
        "MSEI 6 month Avg Total Market Cap in (Rs Crs.)": [None, 98.0],
        "Average of All Exchanges (Rs. Cr.)": [101.0, 98.0],
        "Categorization as per SEBI Circular dated Oct 6, 2017": ["Large Cap", "Small Cap"],
    }
    df = pd.DataFrame(mock_data)
    mock_file = tmp_path / "2024-H1.xlsx"
    with pd.ExcelWriter(mock_file) as writer:
        pd.DataFrame([["Title"]]).to_excel(writer, header=False, index=False)
        df.to_excel(writer, startrow=1, index=False)

    with pytest.raises(ValueError, match="Conflicting classifications"):
        process_amfi_file(str(mock_file))


def test_known_2023_h2_duplicates_handled():
    """Verify the 4 known duplicate cases in 2023-H2.xlsx are merged accurately."""
    fpath = os.path.join(DATA_DIR, "2023-H2.xlsx")
    records, stats = process_amfi_file(fpath)

    assert stats["merged_away_count"] == 4

    rec_map = {r["isin"]: r for r in records}

    # 1. DPSC Ltd. (INE360C01024)
    dpsc = rec_map["INE360C01024"]
    assert dpsc["nse_symbol"] == "DPSCLTD"
    assert dpsc["classification"] == "Small Cap"
    # NSE cap: 1609.7371, MSEI cap: 1602.5907406 -> Mean: 1606.1639
    assert abs(dpsc["avg_market_cap_cr"] - 1606.1639) < 0.01

    # 2. The Byke Hospitality Ltd (INE319B01014)
    byke = rec_map["INE319B01014"]
    assert byke["nse_symbol"] == "BYKE"
    assert byke["classification"] == "Small Cap"
    # BSE: 183.28, NSE: 183.1968, MSEI: 183.394079 -> Mean: 183.2903
    assert abs(byke["avg_market_cap_cr"] - 183.2903) < 0.01

    # 3. Tree House Education (INE040M01013)
    treehouse = rec_map["INE040M01013"]
    assert treehouse["nse_symbol"] == "TREEHOUSE"
    assert treehouse["classification"] == "Small Cap"
    # BSE: 77.31, NSE: 77.2154, MSEI: 77.15735858 -> Mean: 77.2276
    assert abs(treehouse["avg_market_cap_cr"] - 77.2276) < 0.01

    # 4. Swati Projects (INE210F01016) has no NSE symbol, so excluded from valid lookup records
    assert "INE210F01016" not in rec_map


def test_all_14_files_processed_and_no_duplicates(tmp_path):
    """Verify all 14 files are processed into a unique, sorted CSV."""
    out_csv = tmp_path / "amfi_historical.csv"
    stats = normalize_all_amfi(DATA_DIR, str(out_csv))

    assert stats["files_processed"] == 14
    assert stats["duplicate_count"] == 0
    assert stats["rows_with_unknown_class"] == 0
    assert stats["final_row_count"] == 26686

    df = pd.read_csv(out_csv)
    assert len(df) == 26686

    # Verify columns
    expected_cols = [
        "nse_symbol",
        "effective_start",
        "effective_end",
        "classification",
        "avg_market_cap_cr",
        "amfi_file",
        "company_name",
        "isin",
        "amfi_rank",
    ]
    assert list(df.columns) == expected_cols

    # Verify no nulls in required lookup columns
    assert df["nse_symbol"].isna().sum() == 0
    assert df["effective_start"].isna().sum() == 0
    assert df["effective_end"].isna().sum() == 0
    assert df["classification"].isna().sum() == 0

    # Verify classifications are valid
    valid_classes = {"Large Cap", "Mid Cap", "Small Cap"}
    assert set(df["classification"].unique()).issubset(valid_classes)

    # Verify uniqueness of (nse_symbol, effective_start)
    assert df.duplicated(subset=["nse_symbol", "effective_start"]).sum() == 0


def test_deterministic_output(tmp_path):
    """Verify running normalization twice produces identical output."""
    out1 = tmp_path / "out1.csv"
    out2 = tmp_path / "out2.csv"

    normalize_all_amfi(DATA_DIR, str(out1))
    normalize_all_amfi(DATA_DIR, str(out2))

    with open(out1, "rb") as f1, open(out2, "rb") as f2:
        assert f1.read() == f2.read()


def _period_workbook(path, title, rank=11, symbol="ACME"):
    columns = {
        "Sr. No.": [rank], "Company name": ["Acme"], "ISIN": ["INE123"], "BSE Symbol": ["AC"],
        "NSE Symbol": [symbol], "BSE Market Cap": [None], "NSE Market Cap": [500],
        "MSEI Market Cap": [None], "Average of All Exchanges": [500],
        "Categorization": ["Small Cap"],
    }
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        pd.DataFrame([[title]]).to_excel(writer, header=False, index=False)
        pd.DataFrame(columns).to_excel(writer, index=False, startrow=1)


def test_dated_filename_and_identical_alias_are_one_verified_period(tmp_path):
    alias = tmp_path / "AverageMarketCapitalization30Jun2026.xlsx"
    _period_workbook(alias, "Average Market Capitalization during the six months ended 30 June 2026")
    records, _ = process_amfi_file(alias)
    assert (records[0]["effective_start"], records[0]["effective_end"], records[0]["amfi_rank"]) == (
        "2026-07-01", "2026-12-31", 11)
    original = alias.read_bytes()
    canonical = tmp_path / "2026-H1.xlsx"
    canonical.write_bytes(original)
    _period_workbook(tmp_path / "2020-H2.xlsx", "six months ended 31 December 2020", 20)
    out = tmp_path / "out.csv"
    stats = normalize_all_amfi(tmp_path, out)
    assert stats["files_processed"] == 2
    df = pd.read_csv(out)
    assert list(df["amfi_file"]) == ["2020-H2.xlsx", "2026-H1.xlsx"]
    assert list(df["amfi_rank"]) == [20, 11]
    first = out.read_bytes()
    normalize_all_amfi(tmp_path, out)
    assert out.read_bytes() == first
    assert canonical.read_bytes() == alias.read_bytes() == original


def test_conflicting_workbooks_and_metadata_preserve_output(tmp_path):
    alias = tmp_path / "AverageMarketCapitalization30Jun2026.xlsx"
    _period_workbook(alias, "six months ended 31 December 2025")
    out = tmp_path / "out.csv"
    out.write_text("prior generated CSV")
    with pytest.raises(ValueError, match="disagrees"):
        normalize_all_amfi(tmp_path, out)
    _period_workbook(tmp_path / "2026-H1.xlsx", "six months ended 30 June 2026", 2)
    with pytest.raises(ValueError, match="Conflicting AMFI workbooks"):
        normalize_all_amfi(tmp_path, out)
    assert out.read_text() == "prior generated CSV"


def test_missing_and_malformed_inputs(tmp_path):
    out = tmp_path / "out.csv"
    period = tmp_path / "2021-H1.xlsx"
    with pytest.raises(FileNotFoundError, match="--input-dir"):
        normalize_all_amfi(tmp_path, out)
    with pytest.raises(FileNotFoundError, match="Missing AMFI workbook"):
        process_amfi_file(period)
    period.write_bytes(b"broken Excel file")
    with pytest.raises(ValueError, match="Cannot normalize.*2021-H1"):
        normalize_all_amfi(tmp_path, out)
    pd.DataFrame({"Bad header": []}).to_excel(period)
    with pytest.raises(ValueError, match="required columns"):
        normalize_all_amfi(tmp_path, out)
    assert not out.exists()
    with pytest.raises(ValueError, match="Unrecognized AMFI workbook period"):
        get_effective_dates("unverified-backup-2021-H1-other")


def test_original_workbook_cannot_be_output(tmp_path):
    period = tmp_path / "2021-H1.xlsx"
    _period_workbook(period, "six months ended 30 June 2021")
    original = period.read_bytes()
    with pytest.raises(ValueError, match="Specify a .csv"):
        normalize_all_amfi(tmp_path, period)
    assert period.read_bytes() == original
