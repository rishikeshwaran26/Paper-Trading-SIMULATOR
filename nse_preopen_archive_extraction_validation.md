# NSE Historical Pre-Open Archive Extraction Validation

## 1. Archive
- **Source Repository**: `https://github.com/tkanhe/NSE-India-PreOpen-Market-Data`
- **Archive File**: `Preopen_Market_Data_FO.7z`
- **Compressed Size**: 5,233,745 bytes (4.99 MB)
- **SHA-256 Checksum**: `9131fd8b019a52ad3ac739ad5cd238c7e7b4aea9e5f31fcf680b955a220d9a19`
- **Extraction Result**: Extracted cleanly using `py7zr` into `scratch/preopen_archive/Preopen_Market_Data_FO/`. Extraction completed with 0 errors, unpacking a total uncompressed volume of 25,418,398 bytes (24.24 MB).

---

## 2. Actual File Structure
- **Number of Files**: 1,197 files
- **File Extensions**: All 1,197 files are `.csv` (100%)
- **Naming Pattern**: `PreOpen_FO_YY.MM.DD.csv` (1,197 out of 1,197 match this exact pattern)
- **Earliest Actual CSV Date**: `2018-05-11` (`PreOpen_FO_18.05.11.csv`)
- **Latest Actual CSV Date**: `2023-03-31` (`PreOpen_FO_23.03.31.csv`)
- **Granularity**: Exactly one file per trading date (single snapshot per day)
- **Total Approximate Raw Size**: 25,418,398 bytes (~24.24 MB)
- **Total Records / Rows**: 208,891 stock-day records across all files (average ~174 stocks per day)

---

## 3. Actual CSV Columns

Across all 1,197 CSV files, there is **exactly one invariant header set** of 17 columns:

```csv
Symbol,Series,Exdate,CorporateActions,PreOpenPrice,NetChg,PctChg,PrevClose,TradedQty,TradedValue(in lakhs),FFMarketCapital,YearlyHigh,YearlyLow,SummaryValue,SummaryQty,FinalQty,SummaryFinalQty
```

### Verification of Requested Candidate Fields:

| Requested Field | Status in Real CSV | Actual Header Name / Note |
| :--- | :--- | :--- |
| `symbol` | Found as `Symbol` | PascalCase `Symbol` |
| `iep` | **NOT PRESENT** | No column named `iep` or `IEP` exists in any file |
| `prevClose` | Found as `PrevClose` | PascalCase `PrevClose` |
| `pChange` | **NOT PRESENT** | Present as `PctChg` and `NetChg` |
| `finalPrice` | **NOT PRESENT** | No column named `finalPrice` or `FinalPrice` exists |
| `finalQuantity` | Found as `FinalQty` | Present as `FinalQty` (and `SummaryFinalQty`) |
| `lastUpdateTime` | **NOT PRESENT** | No timestamp or update time column exists |

> [!WARNING]
> **Contradiction with Previous Hypothesis:**
> The earlier research report hypothesized that the archive would contain `iep` and `finalPrice` based on NSE's live JSON API response schema. In reality, the archive files were dumped by `howutrade.in` using its own tabular export schema. The price discovered in the pre-open session is stored under the column name `PreOpenPrice`, **not** `iep` or `finalPrice`.

---

## 4. RELIANCE Validation

RELIANCE is present in all 1,197 historical files. Below are 6 real historical records spread across each year of the archive:

| Date | Symbol | Previous Close | IEP (Literal) | PreOpenPrice (Actual) | Final Price (Literal) | Final Quantity (`FinalQty`) | Traded Qty (`TradedQty`) | PctChg | Source File |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **2018-05-18** | RELIANCE | 945.35 | **NOT PRESENT** | 945.60 | **NOT PRESENT** | 3,203 | 3,203 | +0.03% | `PreOpen_FO_18.05.18.csv` |
| **2019-07-15** | RELIANCE | 1280.50 | **NOT PRESENT** | 1285.00 | **NOT PRESENT** | 11,212 | 11,212 | +0.35% | `PreOpen_FO_19.07.15.csv` |
| **2020-08-20** | RELIANCE | 2131.55 | **NOT PRESENT** | 2120.00 | **NOT PRESENT** | 73,398 | 73,398 | -0.54% | `PreOpen_FO_20.08.20.csv` |
| **2021-09-15** | RELIANCE | 2368.45 | **NOT PRESENT** | 2368.50 | **NOT PRESENT** | 23,285 | 23,285 | 0.00% | `PreOpen_FO_21.09.15.csv` |
| **2022-10-18** | RELIANCE | 2408.75 | **NOT PRESENT** | 2422.00 | **NOT PRESENT** | 22,335 | 22,335 | +0.55% | `PreOpen_FO_22.10.18.csv` |
| **2023-03-24** | RELIANCE | 2247.80 | **NOT PRESENT** | 2245.25 | **NOT PRESENT** | 31,249 | 31,249 | -0.11% | `PreOpen_FO_23.03.24.csv` |

All values above are exact, unmodified numbers from the extracted CSV files.

---

## 5. IEP vs Final Price

1. **Is `iep` populated?**
   - The column `iep` is **NOT PRESENT** in the CSV files.
   - The price field is called `PreOpenPrice`, and it is populated in 100% of rows (208,891 / 208,891).
2. **Is `finalPrice` populated?**
   - The column `finalPrice` is **NOT PRESENT** in the CSV files.
3. **When both exist, are they equal?**
   - Direct comparison inside the CSV is impossible because neither literal column exists.
   - However, when comparing `TradedQty` vs `FinalQty` within the CSVs: they are identical (`TradedQty == FinalQty`) in 100% of checked rows.
4. **Relationship to Normal-Market Opening Price (`OPEN_PRICE` in Bhav Copy):**
   - We cross-referenced `PreOpenPrice` against the official historical Bhav Copy `OPEN_PRICE` across 85 sample dates and 14,160 stock-date observations:
     - **Exact Matches (`PreOpenPrice == OPEN_PRICE`)**: 13,972 (98.67%)
     - **Differences (`PreOpenPrice != OPEN_PRICE`)**: 188 (1.33%)
   - For RELIANCE across 85 sample dates: 84 matches (98.8%), 1 difference (on 2022-12-28: `PreOpenPrice` = 2527.0 vs Bhav Copy `OPEN_PRICE` = 2538.0).
5. **What does the data represent?**
   - In 98.67% of cases, `PreOpenPrice` represents the **final equilibrium price** that carried directly into the continuous market open at 09:15 AM.
   - In 1.33% of cases (such as the systematic divergence on 2022-12-28 across multiple stocks including MUTHOOTFIN, IDFC, HINDALCO, and RELIANCE), `PreOpenPrice` captured an **indicative equilibrium price** during the order accumulation window prior to final order matching.

---

## 6. Timestamp / Capture-Time Evidence

> [!IMPORTANT]
> **Capture time cannot be independently verified from the extracted record.**

Detailed findings:
- **Timestamp columns**: None present in the CSV files.
- **Metadata**: No header comments, footer metadata, or session timing fields exist.
- **Filenames**: Encode only the date (`PreOpen_FO_YY.MM.DD.csv`), with zero time-of-day information.
- **Source Code (`PreOpen_data.py`)**: Only constructs URLs hitting `howutrade.in/snapdata/?data=PreOpen_FO_{date}&export=csv`.
- **Systematic discrepancy evidence**: The existence of days where multiple major liquid stocks diverged from the official open confirms that the third-party provider occasionally downloaded or generated the snapshot before 09:12 AM order matching completed.

---

## 7. Completeness

- **Total CSV files**: 1,197 files
- **Unique Dates**: 1,197 dates
- **Duplicate Date Files**: 0
- **Earliest Date**: `2018-05-11`
- **Latest Date**: `2023-03-31`
- **Comparison with Bhav Copy Trading Days (Overlapping Period: 2019-08-23 to 2023-03-31)**:
  - Official Bhav Copy trading days: 856 days
  - PreOpen archive dates present: 844 days
  - Missing trading days in archive: **12 trading days**
  - **Explicit list of missing trading dates**:
    1. `2019-10-31`
    2. `2019-11-01`
    3. `2019-11-04`
    4. `2019-11-05`
    5. `2020-02-01` (Union Budget Saturday trading session)
    6. `2020-09-09`
    7. `2021-03-08`
    8. `2021-03-09`
    9. `2021-05-28`
    10. `2022-10-24` (Diwali Muhurat Trading session)
    11. `2022-11-14`
    12. `2022-12-29`

---

## 8. Symbol Coverage

- **Total Unique Symbols in Archive**: 273 symbols
- **F&O-Only Confirmation**: **Confirmed.** All 273 symbols are historical constituents of the National Stock Exchange (NSE) Equity Derivatives (F&O) segment.
- **Non-F&O Symbols**: 0 (zero non-F&O stocks exist in the archive).
- **Coverage of 20% Circuit Study Universe**:
  - In our actual Band Study database (`data/papertrading.db`), there are **2,776 unique symbols** that recorded 20% upper circuit band touches.
  - **Present in PreOpen Archive**: 255 symbols (**9.19%**)
  - **Missing from PreOpen Archive**: 2,521 symbols (**90.81%**)
  - **Why this limitation is severe**: Stocks subject to 20% price band locks are overwhelmingly non-F&O cash equities. F&O stocks do not have rigid 20% price bands (they use dynamic operating ranges that flex by 5% increments). Consequently, over 90% of our strategy's historical trading signals occurred in stocks that are completely omitted from this archive.

---

## 9. Data Quality Issues

1. **Absence of Expected Fields**: Neither `iep` nor `finalPrice` exists as a column name. Data consumers expecting official NSE JSON keys will fail.
2. **Missing Timestamps**: No capture timestamp exists. Capture timing cannot be independently verified from the extracted records.
3. **Indicative Price Contamination**: In 1.33% of sampled stock-days (e.g. 2022-12-28), prices diverge from the continuous open, indicating snapshots taken during the pre-open order accumulation window rather than after the 09:08–09:12 AM matching window.
4. **Missing Trading Sessions**: 12 trading dates are missing between August 2019 and March 2023, including special sessions (Budget Day, Muhurat trading) and regular weekdays.
5. **Defunct Upstream Source**: The upstream source (`howutrade.in`) is defunct (HTTP 403 Forbidden). The dataset ended on 2023-03-31 and cannot be incrementally updated.
6. **Severe Universe Bias**: Omission of 90.8% of the cash equity universe makes it impossible to conduct a full backtest of the 20% upper circuit lock strategy.

---

## 10. Suitability for Our Research

| Question | Answer |
| :--- | :--- |
| **A. Does the archive actually contain IEP?** | **No explicit `iep` column.** It contains a column named `PreOpenPrice`, which reflects the pre-open auction price. |
| **B. Does it contain finalPrice?** | **No.** Column `finalPrice` is NOT PRESENT. It contains `FinalQty` (volume), but not `finalPrice`. |
| **C. Can we establish that the value is the final equilibrium price?** | **Partially.** In 98.67% of cases, `PreOpenPrice` equals the continuous market open, confirming equilibrium settlement. However, in 1.33% of cases it captured an indicative pre-equilibrium price, and no record timestamp exists to verify finality. |
| **D. What historical dates are actually available?** | **2018-05-11 to 2023-03-31** (1,197 daily files). |
| **E. How complete is the archive?** | **Fair for F&O (1,197 days, 12 missing days in 2019–2023), but 0% complete for non-F&O equities.** |
| **F. Is it suitable for exploratory research?** | **Yes.** It is a valuable empirical dataset for studying pre-open auction volumes (`FinalQty`), bid-ask spreads, and pre-open gap behavior for large/liquid F&O stocks between 2018 and 2023. |
| **G. Is it suitable for production backtesting?** | **No.** It cannot support our 20% circuit upper-band study because 90.8% of upper circuit candidate stocks are non-F&O equities absent from this archive, and capture timestamps cannot be guaranteed. |

---

## 11. Final Verdict

### **PARTIALLY VERIFIED**

### Rationale:
1. **What was Verified**:
   - The archive is authentic historical NSE pre-open auction data covering May 2018 through March 2023 (1,197 daily CSV files, 208,891 stock-day records).
   - `PreOpenPrice` matches the post-auction market open in 98.67% of observations.
   - Authentic pre-open auction volumes (`FinalQty` / `TradedQty`) are preserved across all records.
2. **Why NOT Fully Verified**:
   - The column names `iep` and `finalPrice` are **NOT PRESENT** (contradicting earlier assumptions based on the live NSE JSON API).
   - "Capture time cannot be independently verified from the extracted record," and in 1.33% of records, the snapshot captured an un-finalized indicative price.
   - The archive is restricted to F&O stocks (273 symbols), excluding 90.8% of the symbols that generated 20% upper circuit band touches in our backtest universe.
