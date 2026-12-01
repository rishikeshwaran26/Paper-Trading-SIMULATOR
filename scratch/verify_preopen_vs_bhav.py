import os
import glob
import re
import pandas as pd
import sqlite3

# 1. File mapping
preopen_dir = "scratch/preopen_archive/Preopen_Market_Data_FO"
bhav_dir = "data/bhavcopy_cache"

preopen_files = sorted(glob.glob(os.path.join(preopen_dir, "*.csv")))
bhav_files = [f for f in os.listdir(bhav_dir) if f.endswith(".csv") and not f.endswith(".empty")]

preopen_dates = {}
for f in preopen_files:
    fname = os.path.basename(f)
    m = re.match(r"PreOpen_FO_(\d{2})\.(\d{2})\.(\d{2})\.csv", fname)
    if m:
        yy, mm, dd = m.groups()
        dt_str = f"20{yy}-{mm}-{dd}"
        preopen_dates[dt_str] = f

bhav_dates = {}
for f in bhav_files:
    dt_str = f.replace(".csv", "")
    bhav_dates[dt_str] = os.path.join(bhav_dir, f)

common_dates = sorted(set(preopen_dates.keys()) & set(bhav_dates.keys()))
print(f"Total PreOpen dates: {len(preopen_dates)}")
print(f"Total Bhav Copy dates: {len(bhav_dates)}")
print(f"Common dates: {len(common_dates)} (from {common_dates[0]} to {common_dates[-1]})")

# 2. Check completeness against Bhav Copy in the overlapping range
overlapping_bhav_dates = [d for d in bhav_dates if common_dates[0] <= d <= common_dates[-1]]
missing_preopen = sorted(set(overlapping_bhav_dates) - set(preopen_dates.keys()))
print(f"Bhav Copy trading days in common range: {len(overlapping_bhav_dates)}")
print(f"PreOpen dates missing in common range: {len(missing_preopen)}")
if missing_preopen:
    print(f"First 10 missing PreOpen dates: {missing_preopen[:10]}")

# 3. Compare PreOpenPrice vs BhavCopy OPEN_PRICE
matches_reliance = 0
diffs_reliance = 0
reliance_diff_details = []

all_stocks_tested = 0
all_stocks_matches = 0
all_stocks_diffs = 0

sample_dates_to_test = common_dates[::10]  # Every 10th date (~90 dates)
for dt in sample_dates_to_test:
    df_pre = pd.read_csv(preopen_dates[dt])
    df_bhav = pd.read_csv(bhav_dates[dt])
    df_bhav.columns = [c.strip() for c in df_bhav.columns]
    
    # RELIANCE check
    r_pre = df_pre[df_pre['Symbol'].str.strip() == 'RELIANCE']
    r_bhav = df_bhav[(df_bhav['SYMBOL'].str.strip() == 'RELIANCE') & (df_bhav['SERIES'].str.strip() == 'EQ')]
    
    if not r_pre.empty and not r_bhav.empty:
        p_price = float(r_pre.iloc[0]['PreOpenPrice'])
        b_open = float(r_bhav.iloc[0]['OPEN_PRICE'])
        if abs(p_price - b_open) < 0.01:
            matches_reliance += 1
        else:
            diffs_reliance += 1
            reliance_diff_details.append((dt, p_price, b_open, abs(p_price - b_open)))
            
    # All common stocks
    pre_map = {row['Symbol'].strip(): float(row['PreOpenPrice']) for _, row in df_pre.iterrows() if pd.notna(row['PreOpenPrice'])}
    bhav_eq = df_bhav[df_bhav['SERIES'].str.strip() == 'EQ']
    for _, b_row in bhav_eq.iterrows():
        sym = b_row['SYMBOL'].strip()
        if sym in pre_map:
            all_stocks_tested += 1
            b_open = float(b_row['OPEN_PRICE'])
            p_price = pre_map[sym]
            if abs(p_price - b_open) < 0.01:
                all_stocks_matches += 1
            else:
                all_stocks_diffs += 1

print("\n--- PreOpenPrice vs BhavCopy OPEN_PRICE ---")
print(f"RELIANCE tested: {matches_reliance + diffs_reliance} dates")
print(f"RELIANCE matches: {matches_reliance}, diffs: {diffs_reliance}")
if reliance_diff_details:
    print(f"RELIANCE differences: {reliance_diff_details}")
    
print(f"All stocks tested across {len(sample_dates_to_test)} sample dates: {all_stocks_tested}")
print(f"All stocks matches (PreOpenPrice == OPEN_PRICE): {all_stocks_matches} ({all_stocks_matches/all_stocks_tested*100:.2f}%)")
print(f"All stocks diffs: {all_stocks_diffs} ({all_stocks_diffs/all_stocks_tested*100:.2f}%)")

# 4. Check our 20% circuit study symbols from papertrading.db
conn = sqlite3.connect("data/papertrading.db")
c = conn.cursor()
c.execute("SELECT DISTINCT symbol FROM band_touches")
circuit_symbols = sorted([r[0] for r in c.fetchall()])
print(f"\n--- 20% Circuit Study Symbols Coverage ---")
print(f"Total unique symbols in band_touches: {len(circuit_symbols)}")

# Collect all symbols from PreOpen archive
all_preopen_symbols = set()
for f in preopen_files:
    df = pd.read_csv(f)
    all_preopen_symbols.update(df['Symbol'].dropna().str.strip().unique())

circuit_in_preopen = [s for s in circuit_symbols if s in all_preopen_symbols]
circuit_missing_from_preopen = [s for s in circuit_symbols if s not in all_preopen_symbols]

print(f"Circuit symbols PRESENT in PreOpen archive: {len(circuit_in_preopen)} ({len(circuit_in_preopen)/len(circuit_symbols)*100:.1f}%)")
print(f"Circuit symbols MISSING from PreOpen archive: {len(circuit_missing_from_preopen)} ({len(circuit_missing_from_preopen)/len(circuit_symbols)*100:.1f}%)")
print(f"Sample missing circuit symbols: {circuit_missing_from_preopen[:15]}")
