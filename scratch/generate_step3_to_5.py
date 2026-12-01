import os
import glob
import re
import pandas as pd
import numpy as np

preopen_dir = "scratch/preopen_archive/Preopen_Market_Data_FO"
all_files = sorted(glob.glob(os.path.join(preopen_dir, "*.csv")))

print(f"=== STEP 3: FILE STRUCTURE ===")
print(f"Total files: {len(all_files)}")
exts = set(os.path.splitext(f)[1] for f in all_files)
print(f"File extensions: {exts}")

total_bytes = sum(os.path.getsize(f) for f in all_files)
print(f"Total raw size: {total_bytes:,} bytes ({total_bytes / (1024*1024):.2f} MB)")

dates = []
for f in all_files:
    fname = os.path.basename(f)
    m = re.match(r"PreOpen_FO_(\d{2})\.(\d{2})\.(\d{2})\.csv", fname)
    if m:
        yy, mm, dd = m.groups()
        dates.append(f"20{yy}-{mm}-{dd}")
    else:
        print("Non-matching:", fname)

dates_sorted = sorted(dates)
print(f"Earliest actual CSV date: {dates_sorted[0]}")
print(f"Latest actual CSV date: {dates_sorted[-1]}")
print(f"Unique dates: {len(set(dates_sorted))}")
print(f"Duplicate dates: {len(dates_sorted) - len(set(dates_sorted))}")

print(f"\n=== STEP 4: REAL CSV HEADERS ===")
df_sample = pd.read_csv(all_files[0])
headers = list(df_sample.columns)
print("Exact headers:", headers)

fields_to_check = [
    'symbol', 'iep', 'prevClose', 'pChange', 'finalPrice', 'finalQuantity', 'lastUpdateTime'
]
for fld in fields_to_check:
    match = None
    for h in headers:
        if h.lower() == fld.lower():
            match = h
            break
    if match:
        print(f"Field '{fld}': Found as '{match}' (exact match: {fld == match})")
    else:
        print(f"Field '{fld}': NOT PRESENT")

print(f"\n=== STEP 5: RELIANCE HISTORICAL RECORDS ===")
test_dates = ['2018-05-18', '2019-07-15', '2020-08-20', '2021-09-15', '2022-10-18', '2023-03-24']
reliance_records = []

for td in test_dates:
    fname = f"PreOpen_FO_{td[2:4]}.{td[5:7]}.{td[8:10]}.csv"
    fpath = os.path.join(preopen_dir, fname)
    if os.path.exists(fpath):
        df = pd.read_csv(fpath)
        rel = df[df['Symbol'].str.strip() == 'RELIANCE']
        if not rel.empty:
            r = rel.iloc[0].to_dict()
            r['Date'] = td
            r['Filename'] = fname
            reliance_records.append(r)

for r in reliance_records:
    print(f"Date: {r['Date']}")
    print(f"Symbol: {r['Symbol']}")
    print(f"Previous Close: {r['PrevClose']}")
    print(f"IEP: NOT PRESENT in CSV (PreOpenPrice = {r['PreOpenPrice']})")
    print(f"Final Price: NOT PRESENT in CSV")
    print(f"Final Quantity: {r['FinalQty']}")
    print(f"Other relevant fields: TradedQty={r['TradedQty']}, NetChg={r['NetChg']}, PctChg={r['PctChg']}, TradedValue(lakhs)={r['TradedValue(in lakhs)']}")
    print("-" * 50)
