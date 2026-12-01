"""Normalize historical AMFI Large/Mid/Small-cap classification Excel datasets.

Reads all historical AMFI classification files in data/amfi/, applies project
effective date conventions, sanitizes symbols, merges exchange-split duplicate ISINs,
and outputs data/amfi_historical.csv for the Backtest Market Cap filter.
"""

from __future__ import annotations

import argparse
import os
import re
import tempfile
from pathlib import Path
from zipfile import BadZipFile
from collections import defaultdict
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

MISSING_STRS = {"-", "NA", "N/A", "NONE", "NAN", ""}


def clean_str(val: Any) -> Optional[str]:
    """Clean string values and treat placeholders as None."""
    if val is None or pd.isna(val):
        return None
    s = str(val).strip()
    if s.upper() in MISSING_STRS:
        return None
    return s


def clean_float(val: Any) -> Optional[float]:
    """Clean float values and treat non-numeric/placeholders as None."""
    if val is None or pd.isna(val):
        return None
    try:
        s = str(val).strip().replace(",", "")
        if s.upper() in MISSING_STRS:
            return None
        return float(s)
    except (ValueError, TypeError):
        return None


def get_effective_dates(period_str: str) -> Tuple[str, str]:
    """Calculate effective date range based on locked project convention.

    Convention:
      YYYY-H1.xlsx -> YYYY-07-01 to YYYY-12-31
      YYYY-H2.xlsx -> (YYYY+1)-01-01 to (YYYY+1)-06-30
    """
    stem = period_str.removesuffix(".xlsx")
    period = re.fullmatch(r"(\d{4})-H([12])", stem, re.IGNORECASE)
    named_date = re.fullmatch(
        r"AverageMarketCapitalization(30Jun|31Dec)(\d{4})", stem, re.IGNORECASE
    )
    if period:
        year, half = int(period[1]), int(period[2])
    elif named_date:
        year = int(named_date[2])
        half = 1 if named_date[1].lower() == "30jun" else 2
    else:
        raise ValueError(
            f"Unrecognized AMFI workbook period '{period_str}'. Use YYYY-H1.xlsx, "
            "YYYY-H2.xlsx or the AMFI June/December period-end filename."
        )
    if half == 1:
        return f"{year}-07-01", f"{year}-12-31"
    return f"{year + 1}-01-01", f"{year + 1}-06-30"


def _check_workbook_title(title: str, effective_start: str, fname: str) -> None:
    """Published files carry the reporting cut-off in A1. It must agree with the filename."""
    cutoff = re.search(r"six months ended\s+(.+?)\s*$", title, re.IGNORECASE)
    if not cutoff:
        return
    date_match = re.fullmatch(r"(30 June|31 December)\s+(\d{4})", cutoff[1], re.IGNORECASE)
    if not date_match:
        raise ValueError(f"Unrecognized reporting cut-off in {fname}: {cutoff[1]}")
    half = "H1" if date_match[1].lower() == "30 june" else "H2"
    if get_effective_dates(f"{date_match[2]}-{half}")[0] != effective_start:
        raise ValueError(f"Reporting date in workbook title disagrees with filename {fname}: {cutoff[1]}")


def normalize_classification(raw_class: Optional[str]) -> Optional[str]:
    """Standardize classification to 'Large Cap', 'Mid Cap', or 'Small Cap'."""
    if not raw_class:
        return None
    categories = {"large cap": "Large Cap", "mid cap": "Mid Cap", "small cap": "Small Cap"}
    return categories.get(raw_class.strip().lower())


def get_col_map(df: pd.DataFrame) -> Dict[str, str]:
    """Map DataFrame column names to standard keys flexibly across all AMFI formats."""
    mapping = {}
    for c in df.columns:
        cl = str(c).strip().lower()
        if re.fullmatch(r"sr\.?\s*no\.?", cl):
            mapping["amfi_rank"] = c
        elif "company" in cl:
            mapping["company"] = c
        elif "isin" in cl:
            mapping["isin"] = c
        elif "nse symbol" in cl:
            mapping["nse_symbol"] = c
        elif "bse symbol" in cl:
            mapping["bse_symbol"] = c
        elif "bse" in cl and ("market cap" in cl or "mcap" in cl or "total" in cl):
            mapping["bse_cap"] = c
        elif "nse" in cl and ("market cap" in cl or "mcap" in cl or "total" in cl):
            mapping["nse_cap"] = c
        elif ("msei" in cl or "mse" in cl) and ("market cap" in cl or "mcap" in cl or "total" in cl):
            mapping["msei_cap"] = c
        elif "average of all" in cl:
            mapping["avg_cap"] = c
        elif "categor" in cl or "sebi" in cl:
            mapping["classification"] = c

    expected = {"company", "isin", "nse_symbol", "bse_symbol", "bse_cap", "nse_cap", "msei_cap", "avg_cap", "classification"}
    missing = expected - set(mapping.keys())
    if missing:
        raise ValueError(f"Could not map required columns: {missing}")
    return mapping


def process_amfi_file(fpath: str) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
    """Process a single AMFI Excel file according to normalization rules."""
    fname = os.path.basename(fpath)
    base_name = os.path.splitext(fname)[0]
    if not os.path.isfile(fpath):
        raise FileNotFoundError(f"Missing AMFI workbook: {fpath}. Supply the file or correct --input-dir.")
    eff_start, eff_end = get_effective_dates(base_name)

    try:
        with pd.ExcelFile(fpath, engine="openpyxl") as workbook:
            sheet = workbook.book.worksheets[0]
            _check_workbook_title(str(sheet["A1"].value or ""), eff_start, fname)
            df = pd.read_excel(workbook, header=1)
        col_map = get_col_map(df)
    except (BadZipFile, ValueError, KeyError, OSError) as exc:
        raise ValueError(f"Cannot normalize {fpath}. Check the workbook and required columns on row 2: {exc}") from exc

    raw_count = len(df)
    ghost_count = 0
    merged_away_count = 0
    no_nse_count = 0
    unknown_class_count = 0

    parsed_rows = []
    for _, row in df.iterrows():
        comp = clean_str(row[col_map["company"]])
        isin = clean_str(row[col_map["isin"]])
        nse_sym = clean_str(row[col_map["nse_symbol"]])
        bse_sym = clean_str(row[col_map["bse_symbol"]])
        bse_cap = clean_float(row[col_map["bse_cap"]])
        nse_cap = clean_float(row[col_map["nse_cap"]])
        msei_cap = clean_float(row[col_map["msei_cap"]])
        avg_cap = clean_float(row[col_map["avg_cap"]])
        raw_class = clean_str(row[col_map["classification"]])

        # Remove completely empty/ghost rows
        if comp is None and isin is None and nse_sym is None and bse_sym is None and raw_class is None:
            ghost_count += 1
            continue

        classification = normalize_classification(raw_class)
        if classification is None or classification not in {"Large Cap", "Mid Cap", "Small Cap"}:
            unknown_class_count += 1

        rank = clean_float(row[col_map["amfi_rank"]]) if "amfi_rank" in col_map else None
        parsed_rows.append({
            "amfi_rank": int(rank) if rank is not None and rank.is_integer() and rank > 0 else None,
            "company_name": comp,
            "isin": isin,
            "nse_symbol": nse_sym,
            "bse_symbol": bse_sym,
            "bse_cap": bse_cap,
            "nse_cap": nse_cap,
            "msei_cap": msei_cap,
            "avg_cap": avg_cap,
            "classification": classification,
            "amfi_file": fname,
            "effective_start": eff_start,
            "effective_end": eff_end,
        })

    # Group rows by valid ISIN. Rows with ISIN is None must NOT be merged together.
    isin_groups = defaultdict(list)
    no_isin_rows = []
    for r in parsed_rows:
        if r["isin"] is not None:
            isin_groups[r["isin"]].append(r)
        else:
            no_isin_rows.append(r)

    merged_file_rows = []
    for isin, group in isin_groups.items():
        if len(group) == 1:
            merged_file_rows.append(group[0])
        else:
            merged_away_count += (len(group) - 1)

            # Rule 7a: Classification must agree
            classes = {r["classification"] for r in group if r["classification"]}
            if len(classes) > 1:
                raise ValueError(f"Conflicting classifications for ISIN {isin} in {fname}: {classes}")
            classification = list(classes)[0] if classes else None

            # Rule 7b: Preserve NSE symbol if available
            nse_entries = {(r["nse_symbol"], r["amfi_rank"]) for r in group if r["nse_symbol"]}
            if len(nse_entries) > 1:
                raise ValueError(f"Conflicting NSE symbols or ranks for ISIN {isin} in {fname}")
            nse_sym, rank = next(iter(nse_entries), (None, None))

            # Rule 7c: Preserve company name from row with NSE symbol when possible
            nse_row = next((r for r in group if r["nse_symbol"]), group[0])
            comp_name = nse_row["company_name"]

            # Rule 7e: Calculate avg_market_cap_cr from available BSE/NSE/MSEI exchange caps
            # Do NOT average the already-calculated "Average of All Exchanges" field
            exchange_caps = []
            for r in group:
                for c in [r["bse_cap"], r["nse_cap"], r["msei_cap"]]:
                    if c is not None and c > 0:
                        exchange_caps.append(c)

            if exchange_caps:
                avg_mcap = sum(exchange_caps) / len(exchange_caps)
            else:
                avg_mcap = nse_row["avg_cap"]

            merged_file_rows.append({
                "company_name": comp_name,
                "isin": isin,
                "nse_symbol": nse_sym,
                "bse_symbol": next((r["bse_symbol"] for r in group if r["bse_symbol"]), None),
                "bse_cap": next((r["bse_cap"] for r in group if r["bse_cap"] is not None), None),
                "nse_cap": next((r["nse_cap"] for r in group if r["nse_cap"] is not None), None),
                "msei_cap": next((r["msei_cap"] for r in group if r["msei_cap"] is not None), None),
                "avg_cap": round(avg_mcap, 4) if avg_mcap is not None else None,
                "classification": classification,
                "amfi_file": fname,
                "effective_start": eff_start,
                "effective_end": eff_end,
                "is_merged": True,
                "amfi_rank": rank,
            })

    merged_file_rows.extend(no_isin_rows)

    # Filter for rows that have a valid NSE Symbol
    valid_lookup_records = []
    for r in merged_file_rows:
        if r["nse_symbol"] is None:
            no_nse_count += 1
        else:
            # For non-merged rows, calculate avg_mcap from available exchange caps if possible
            if not r.get("is_merged"):
                exchange_caps = [c for c in [r["bse_cap"], r["nse_cap"], r["msei_cap"]] if c is not None and c > 0]
                if exchange_caps:
                    calc_mcap = sum(exchange_caps) / len(exchange_caps)
                else:
                    calc_mcap = r["avg_cap"]
            else:
                calc_mcap = r["avg_cap"]

            valid_lookup_records.append({
                "nse_symbol": r["nse_symbol"].upper(),
                "amfi_rank": r["amfi_rank"],
                "effective_start": r["effective_start"],
                "effective_end": r["effective_end"],
                "classification": r["classification"],
                "avg_market_cap_cr": round(calc_mcap, 4) if calc_mcap is not None else None,
                "amfi_file": r["amfi_file"],
                "company_name": r["company_name"],
                "isin": r["isin"],
            })

    stats = {
        "raw_count": raw_count,
        "ghost_count": ghost_count,
        "merged_away_count": merged_away_count,
        "no_nse_count": no_nse_count,
        "unknown_class_count": unknown_class_count,
        "valid_lookup_count": len(valid_lookup_records),
    }
    return valid_lookup_records, stats


def normalize_all_amfi(input_dir: str, output_file: str) -> Dict[str, Any]:
    """Process all AMFI files in input_dir and output normalized CSV to output_file."""
    output = Path(output_file)
    if output.suffix.lower() != ".csv" or output.resolve().suffix.lower() != ".csv":
        raise ValueError(f"Specify a .csv output file for normalized data: {output}")
    inputs = sorted(p for p in Path(input_dir).glob("*.xlsx") if not p.name.startswith("~$"))
    if not inputs:
        raise FileNotFoundError(
            f"No AMFI workbooks found in {input_dir}. Place period workbooks there or set --input-dir."
        )
    files_by_period = {}
    for workbook in inputs:
        period, _ = get_effective_dates(workbook.stem)
        previous = files_by_period.get(period)
        if previous is None:
            files_by_period[period] = workbook
        elif previous.read_bytes() != workbook.read_bytes():
            raise ValueError(
                f"Conflicting AMFI workbooks for the period starting {period}: "
                f"{previous.name} and {workbook.name}. Supply one verified edition."
            )
    files = [files_by_period[start] for start in sorted(files_by_period)]

    all_records = []
    total_stats = {
        "files_processed": len(files),
        "total_raw_rows": 0,
        "ghost_rows_removed": 0,
        "rows_merged_away": 0,
        "rows_without_nse": 0,
        "rows_with_unknown_class": 0,
    }

    for fpath in files:
        records, stats = process_amfi_file(fpath)
        if not records:
            raise ValueError(f"No usable NSE symbol rows in AMFI workbook {fpath}")
        all_records.extend(records)
        total_stats["total_raw_rows"] += stats["raw_count"]
        total_stats["ghost_rows_removed"] += stats["ghost_count"]
        total_stats["rows_merged_away"] += stats["merged_away_count"]
        total_stats["rows_without_nse"] += stats["no_nse_count"]
        total_stats["rows_with_unknown_class"] += stats["unknown_class_count"]

    df = pd.DataFrame(all_records)
    df["amfi_rank"] = df["amfi_rank"].astype("Int64")
    # Sort deterministically by effective_start, nse_symbol
    df = df.sort_values(by=["effective_start", "nse_symbol"], ascending=[True, True])

    # Reorder columns explicitly
    col_order = [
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
    df = df[col_order]

    # Verify uniqueness of (nse_symbol, effective_start)
    dups = df.duplicated(subset=["nse_symbol", "effective_start"], keep=False)
    dup_count = int(dups.sum())
    total_stats["duplicate_count"] = dup_count
    if dup_count > 0:
        dup_rows = df[dups]
        raise ValueError(f"Found {dup_count} duplicate (nse_symbol, effective_start) pairs:\n{dup_rows.head(10)}")

    # Ensure output directory exists
    os.makedirs(os.path.dirname(os.path.abspath(output_file)), exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=output.parent, delete=False) as tmp:
        tmp_path = Path(tmp.name)
    try:
        df.to_csv(tmp_path, index=False)
        os.replace(tmp_path, output)
    finally:
        tmp_path.unlink(missing_ok=True)

    total_stats["final_row_count"] = len(df)
    total_stats["output_file"] = output_file
    return total_stats


def main():
    parser = argparse.ArgumentParser(description="Normalize historical AMFI market cap classification files.")
    parser.add_argument(
        "--input-dir",
        default=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "amfi"),
        help="Path to directory containing raw AMFI Excel files",
    )
    parser.add_argument(
        "--output-file",
        default=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "amfi_historical.csv"),
        help="Path to output normalized CSV file",
    )
    args = parser.parse_args()

    stats = normalize_all_amfi(args.input_dir, args.output_file)

    print("=" * 60)
    print("AMFI HISTORICAL NORMALIZATION REPORT")
    print("=" * 60)
    print(f"Input files processed:           {stats['files_processed']}")
    print(f"Total raw rows:                  {stats['total_raw_rows']}")
    print(f"Ghost rows removed:              {stats['ghost_rows_removed']}")
    print(f"Rows merged away:                {stats['rows_merged_away']}")
    print(f"Rows without NSE Symbol:         {stats['rows_without_nse']}")
    print(f"Rows with unknown classification:{stats['rows_with_unknown_class']}")
    print(f"Final row count:                 {stats['final_row_count']}")
    print(f"Duplicate count:                 {stats['duplicate_count']}")
    print(f"Output path:                     {stats['output_file']}")
    print("=" * 60)


if __name__ == "__main__":
    main()
