import os
import glob
import re
import pandas as pd
import numpy as np
from datetime import datetime
import sqlite3

BASE_DIR = os.path.abspath(os.path.join("scratch", "preopen_archive", "Preopen_Market_Data_FO"))
csv_files = sorted(glob.glob(os.path.join(BASE_DIR, "*.csv")))

print(f"Total CSV files found: {len(csv_files)}")

# 1. Parse dates from filenames
date_to_file = {}
file_dates = []
filename_pattern_matches = 0
for f in csv_files:
    fname = os.path.basename(f)
    m = re.match(r"PreOpen_FO_(\d{2})\.(\d{2})\.(\d{2})\.csv", fname)
    if m:
        filename_pattern_matches += 1
        yy, mm, dd = m.groups()
        dt_str = f"20{yy}-{mm}-{dd}"
        file_dates.append(dt_str)
        date_to_file.setdefault(dt_str, []).append(f)
    else:
        print(f"Non-matching filename: {fname}")

print(f"Files matching 'PreOpen_FO_YY.MM.DD.csv': {filename_pattern_matches} / {len(csv_files)}")
unique_dates = sorted(list(date_to_file.keys()))
print(f"Total unique dates: {len(unique_dates)}")
print(f"Earliest date: {unique_dates[0]}")
print(f"Latest date: {unique_dates[-1]}")

duplicates = {d: flist for d, flist in date_to_file.items() if len(flist) > 1}
print(f"Duplicate date files: {len(duplicates)}")

# 2. Check stock coverage & symbol list
all_symbols = set()
symbol_counts = {}
total_records = 0

for f in csv_files:
    try:
        df = pd.read_csv(f)
        total_records += len(df)
        syms = df['Symbol'].dropna().str.strip().unique()
        for s in syms:
            all_symbols.add(s)
            symbol_counts[s] = symbol_counts.get(s, 0) + 1
    except Exception as e:
        print(f"Error reading {f}: {e}")

print(f"Total rows/records across archive: {total_records}")
print(f"Total unique symbols across archive: {len(all_symbols)}")
print(f"Is RELIANCE in symbols? {'RELIANCE' in all_symbols}")
if 'RELIANCE' in all_symbols:
    print(f"RELIANCE occurrence count across 1197 files: {symbol_counts['RELIANCE']}")

# 3. RELIANCE details across multiple years
print("\n--- RELIANCE SAMPLES ACROSS YEARS ---")
target_years = ['2018', '2019', '2020', '2021', '2022', '2023']
reliance_samples = []

for yr in target_years:
    yr_dates = [d for d in unique_dates if d.startswith(yr)]
    if yr_dates:
        # Pick middle date of that year
        sample_date = yr_dates[len(yr_dates)//2]
        fpath = date_to_file[sample_date][0]
        df = pd.read_csv(fpath)
        row = df[df['Symbol'] == 'RELIANCE']
        if not row.empty:
            r = row.iloc[0].to_dict()
            r['date'] = sample_date
            r['filename'] = os.path.basename(fpath)
            reliance_samples.append(r)
        else:
            print(f"RELIANCE not found on {sample_date}")

for r in reliance_samples:
    print(f"Date: {r['date']} | Symbol: {r['Symbol']} | PrevClose: {r['PrevClose']} | PreOpenPrice: {r['PreOpenPrice']} | TradedQty: {r['TradedQty']} | FinalQty: {r['FinalQty']} | PctChg: {r['PctChg']}")

# 4. Compare PreOpenPrice vs FinalQty vs TradedQty
print("\n--- TradedQty vs FinalQty comparison across archive ---")
traded_eq_final = 0
traded_diff_final = 0
preopen_price_populated = 0
preopen_price_nan = 0

sample_check_files = csv_files[::50] # Check every 50th file
for f in sample_check_files:
    df = pd.read_csv(f)
    for _, row in df.iterrows():
        if pd.isna(row['PreOpenPrice']):
            preopen_price_nan += 1
        else:
            preopen_price_populated += 1
            
        t_qty = row.get('TradedQty')
        f_qty = row.get('FinalQty')
        if pd.notna(t_qty) and pd.notna(f_qty):
            if float(t_qty) == float(f_qty):
                traded_eq_final += 1
            else:
                traded_diff_final += 1

print(f"Sample rows checked: {preopen_price_populated + preopen_price_nan}")
print(f"PreOpenPrice populated: {preopen_price_populated}, NaN: {preopen_price_nan}")
print(f"TradedQty == FinalQty: {traded_eq_final}, TradedQty != FinalQty: {traded_diff_final}")
