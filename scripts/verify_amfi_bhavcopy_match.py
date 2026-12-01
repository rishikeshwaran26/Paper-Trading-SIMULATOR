"""Verify real-world NSE Bhav Copy to AMFI historical symbol and date matching.

Reads actual cached Bhav Copy files across diverse historical periods (2020 to 2026),
performs the simple (nse_symbol == SYMBOL and effective_start <= trade_date <= effective_end)
lookup against data/amfi_historical.csv, verifies date boundaries, checks for multiple matches,
and outputs a comprehensive verification report.
"""

from __future__ import annotations

import os
import glob
from collections import defaultdict
from typing import Dict, List, Optional, Tuple, Any

import pandas as pd

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AMFI_CSV_PATH = os.path.join(PROJECT_ROOT, "data", "amfi_historical.csv")
BHAVCOPY_DIR = os.path.join(PROJECT_ROOT, "data", "bhavcopy_cache")


def load_amfi_index(csv_path: str = AMFI_CSV_PATH) -> Dict[str, List[Dict[str, Any]]]:
    """Load AMFI historical CSV into an in-memory symbol lookup index."""
    if not os.path.exists(csv_path):
        raise FileNotFoundError(f"AMFI historical dataset not found: {csv_path}")

    df = pd.read_csv(csv_path)
    index = defaultdict(list)
    for _, row in df.iterrows():
        sym = str(row["nse_symbol"]).strip().upper()
        index[sym].append({
            "nse_symbol": sym,
            "effective_start": str(row["effective_start"]).strip(),
            "effective_end": str(row["effective_end"]).strip(),
            "classification": str(row["classification"]).strip(),
            "avg_market_cap_cr": float(row["avg_market_cap_cr"]) if pd.notna(row["avg_market_cap_cr"]) else None,
            "amfi_file": str(row["amfi_file"]).strip(),
            "company_name": str(row["company_name"]).strip(),
            "isin": str(row["isin"]).strip() if pd.notna(row["isin"]) else None,
        })
    return index


def lookup_symbol_date(
    index: Dict[str, List[Dict[str, Any]]],
    symbol: str,
    trade_date: str,
) -> Tuple[str, Optional[Dict[str, Any]], int]:
    """Perform simple historical lookup: symbol and effective_start <= trade_date <= effective_end.

    Returns:
        status: 'MATCHED' | 'UNMATCHED' | 'MULTIPLE'
        record: The matching record if exactly 1, else None
        count: Number of matching candidate rows
    """
    sym = symbol.strip().upper()
    candidates = index.get(sym, [])
    matches = [c for c in candidates if c["effective_start"] <= trade_date <= c["effective_end"]]

    if len(matches) == 1:
        return "MATCHED", matches[0], 1
    elif len(matches) == 0:
        return "UNMATCHED", None, 0
    else:
        return "MULTIPLE", None, len(matches)


def run_verification() -> Dict[str, Any]:
    """Execute real-world Bhav Copy to AMFI matching verification."""
    amfi_index = load_amfi_index()

    # Step 1: Select real Bhav Copy dates across all eras and boundaries
    test_dates = [
        "2020-01-15",  # Older period (2020-H1 effective)
        "2021-06-15",  # 2021-H1 effective
        "2022-07-15",  # 2022-H2 effective
        "2023-01-16",  # 2023-H1 effective
        "2024-01-15",  # 2024-H1 effective
        "2024-12-31",  # Boundary: Last day of 2024-H1 file
        "2025-01-01",  # Boundary: First day of 2024-H2 file
        "2025-01-15",  # January 2025
        "2025-06-30",  # Boundary: Last day of 2024-H2 file
        "2025-07-01",  # Boundary: First day of 2025-H1 file
        "2026-01-16",  # January 2026 (2026-01-15 was holiday)
        "2026-07-15",  # 2026-H2 effective (2026-H1 file)
    ]

    total_checked = 0
    total_matched = 0
    total_unmatched = 0
    total_multiple = 0
    missing_class = 0
    invalid_class = 0

    per_date_stats = {}
    sample_matches = []
    unmatched_by_date = defaultdict(list)

    for td in test_dates:
        p = os.path.join(BHAVCOPY_DIR, f"{td}.csv")
        if not os.path.exists(p):
            continue

        bdf = pd.read_csv(p)
        # Filter for equity series
        if "SERIES" in bdf.columns:
            eq_bdf = bdf[bdf["SERIES"].astype(str).str.strip().str.upper() == "EQ"]
        else:
            eq_bdf = bdf

        d_matched = 0
        d_unmatched = 0
        d_multiple = 0

        for _, row in eq_bdf.iterrows():
            sym = str(row["SYMBOL"]).strip()
            total_checked += 1

            status, rec, count = lookup_symbol_date(amfi_index, sym, td)

            if status == "MATCHED":
                d_matched += 1
                total_matched += 1
                cls = rec["classification"]
                if not cls:
                    missing_class += 1
                elif cls not in {"Large Cap", "Mid Cap", "Small Cap"}:
                    invalid_class += 1

                if len(sample_matches) < 25:
                    sample_matches.append({
                        "trade_date": td,
                        "nse_symbol": sym,
                        "amfi_period": f"{rec['effective_start']} -> {rec['effective_end']}",
                        "classification": cls,
                        "avg_market_cap_cr": f"{rec['avg_market_cap_cr']:,.2f}" if rec["avg_market_cap_cr"] else "N/A",
                        "amfi_file": rec["amfi_file"],
                    })
            elif status == "UNMATCHED":
                d_unmatched += 1
                total_unmatched += 1
                unmatched_by_date[td].append(sym)
            elif status == "MULTIPLE":
                d_multiple += 1
                total_multiple += 1

        per_date_stats[td] = {
            "total": len(eq_bdf),
            "matched": d_matched,
            "unmatched": d_unmatched,
            "multiple": d_multiple,
            "match_rate": (d_matched / len(eq_bdf) * 100) if len(eq_bdf) else 0.0,
        }

    # Step 5: Test date boundaries specifically
    boundary_cases = [
        ("CUMMINSIND", "2024-12-31", "2024-H1.xlsx", "Mid Cap"),
        ("CUMMINSIND", "2025-01-01", "2024-H2.xlsx", "Large Cap"),
        ("POLYCAB", "2024-12-31", "2024-H1.xlsx", "Mid Cap"),
        ("POLYCAB", "2025-01-01", "2024-H2.xlsx", "Large Cap"),
        ("RVNL", "2024-12-31", "2024-H1.xlsx", "Mid Cap"),
        ("RVNL", "2025-01-01", "2024-H2.xlsx", "Large Cap"),
        ("INDHOTEL", "2025-06-30", "2024-H2.xlsx", "Mid Cap"),
        ("INDHOTEL", "2025-07-01", "2025-H1.xlsx", "Large Cap"),
    ]
    boundary_results = []
    for sym, dt, exp_file, exp_class in boundary_cases:
        status, rec, _ = lookup_symbol_date(amfi_index, sym, dt)
        passed = (status == "MATCHED" and rec["amfi_file"] == exp_file and rec["classification"] == exp_class)
        boundary_results.append({
            "symbol": sym,
            "date": dt,
            "expected_file": exp_file,
            "actual_file": rec["amfi_file"] if rec else None,
            "expected_class": exp_class,
            "actual_class": rec["classification"] if rec else None,
            "passed": passed,
        })

    # Step 7: Test recognizable bellwether symbols
    bellwethers = ["RELIANCE", "TCS", "INFY", "HDFCBANK", "ICICIBANK", "SBIN", "BHARTIARTL", "ITC", "LT"]
    bellwether_results = []
    for sym in bellwethers:
        status, rec, _ = lookup_symbol_date(amfi_index, sym, "2025-01-15")
        bellwether_results.append({
            "symbol": sym,
            "status": status,
            "classification": rec["classification"] if rec else None,
            "mcap": rec["avg_market_cap_cr"] if rec else None,
        })

    return {
        "dates_checked": list(per_date_stats.keys()),
        "total_checked": total_checked,
        "total_matched": total_matched,
        "total_unmatched": total_unmatched,
        "total_multiple": total_multiple,
        "missing_class": missing_class,
        "invalid_class": invalid_class,
        "per_date_stats": per_date_stats,
        "sample_matches": sample_matches,
        "boundary_results": boundary_results,
        "bellwether_results": bellwether_results,
        "unmatched_sample": {k: v[:15] for k, v in unmatched_by_date.items()},
    }


def main():
    report = run_verification()

    print("=" * 80)
    print("REAL-WORLD BHAV COPY <-> AMFI HISTORICAL MATCHING VERIFICATION")
    print("=" * 80)
    print(f"Bhav Copy files/dates inspected: {len(report['dates_checked'])}")
    print(f"Total Bhav Copy symbols checked: {report['total_checked']:,}")
    print(f"Total matched:                   {report['total_matched']:,} ({report['total_matched']/report['total_checked']*100:.2f}%)")
    print(f"Total unmatched:                 {report['total_unmatched']:,} ({report['total_unmatched']/report['total_checked']*100:.2f}%)")
    print(f"Multiple matches:                {report['total_multiple']}")
    print(f"Missing classifications:         {report['missing_class']}")
    print(f"Invalid classifications:         {report['invalid_class']}")
    print("\n--- PER-DATE BREAKDOWN ---")
    for dt, s in report["per_date_stats"].items():
        print(f"  {dt}: Checked={s['total']:,} | Matched={s['matched']:,} ({s['match_rate']:.1f}%) | Unmatched={s['unmatched']} | Multi={s['multiple']}")

    print("\n--- PERIOD BOUNDARY TRANSITIONS ---")
    for b in report["boundary_results"]:
        status_str = "PASS" if b["passed"] else "FAIL"
        print(f"  [{status_str}] {b['date']} | {b['symbol']:10s} -> {b['actual_file']} ({b['actual_class']})")

    print("\n--- BELLWETHER LARGE CAP SYMBOLS (on 2025-01-15) ---")
    for bw in report["bellwether_results"]:
        print(f"  {bw['symbol']:12s}: Status={bw['status']} | Class={bw['classification']} | Cap=Rs. {bw['mcap']:,.2f} Cr")

    print(f"\n--- 20+ SAMPLE REAL MATCHES ---")
    print(f"{'Date':12s} | {'NSE Symbol':12s} | {'AMFI Period':30s} | {'Classification':14s} | {'Avg Market Cap (Cr)':20s} | {'AMFI File'}")
    print("-" * 110)
    for sm in report["sample_matches"][:25]:
        print(f"{sm['trade_date']:12s} | {sm['nse_symbol']:12s} | {sm['amfi_period']:30s} | {sm['classification']:14s} | {sm['avg_market_cap_cr']:20s} | {sm['amfi_file']}")
    print("=" * 80)


if __name__ == "__main__":
    main()
