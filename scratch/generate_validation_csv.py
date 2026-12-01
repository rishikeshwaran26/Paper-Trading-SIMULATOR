import os
import glob
import pandas as pd

preopen_dir = "scratch/preopen_archive/Preopen_Market_Data_FO"
output_csv = "scratch/preopen_archive_validation.csv"

# Select 6 diverse dates across the archive
sample_dates = [
    ("2018-05-18", "PreOpen_FO_18.05.18.csv"),
    ("2019-06-28", "PreOpen_FO_19.06.28.csv"),
    ("2020-07-06", "PreOpen_FO_20.07.06.csv"),
    ("2021-09-15", "PreOpen_FO_21.09.15.csv"),
    ("2022-10-18", "PreOpen_FO_22.10.18.csv"),
    ("2023-03-24", "PreOpen_FO_23.03.24.csv"),
]

sample_symbols = ["RELIANCE", "TCS", "INFY", "HDFCBANK", "TATAMOTORS", "SBIN"]

rows = []
for dt, fname in sample_dates:
    fpath = os.path.join(preopen_dir, fname)
    if not os.path.exists(fpath):
        continue
    df = pd.read_csv(fpath)
    for sym in sample_symbols:
        matched = df[df['Symbol'].str.strip() == sym]
        if not matched.empty:
            r = matched.iloc[0]
            rows.append({
                "date": dt,
                "symbol": r["Symbol"].strip(),
                "prevClose": r["PrevClose"],
                "iep": f"NOT PRESENT (PreOpenPrice: {r['PreOpenPrice']})",
                "finalPrice": "NOT PRESENT",
                "finalQuantity": r["FinalQty"],
                "source_file": fname
            })

df_out = pd.DataFrame(rows)
df_out.to_csv(output_csv, index=False)
print(f"Validation CSV written to {output_csv} with {len(df_out)} records.")
print("\nFirst 5 records:")
print(df_out.head())
print("\nLast 5 records:")
print(df_out.tail())
