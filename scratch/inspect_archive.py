import os
import glob
import pandas as pd
import numpy as np

BASE_DIR = os.path.abspath(os.path.join("scratch", "preopen_archive"))

# Walk and find all files
all_files = []
for root, dirs, files in os.walk(BASE_DIR):
    for f in files:
        all_files.append(os.path.join(root, f))

print(f"Total files found in extracted archive: {len(all_files)}")
extensions = set(os.path.splitext(f)[1] for f in all_files)
print(f"File extensions: {extensions}")

# Check sizes
total_raw_size = sum(os.path.getsize(f) for f in all_files)
print(f"Total raw size: {total_raw_size} bytes ({total_raw_size / (1024*1024):.2f} MB)")

# Inspect file names and patterns
csv_files = [f for f in all_files if f.endswith(".csv")]
print(f"Total CSV files: {len(csv_files)}")

# Print sample file names
print("Sample file names (first 10):")
for f in sorted(csv_files)[:10]:
    print(" ", os.path.basename(f))

print("Sample file names (last 10):")
for f in sorted(csv_files)[-10:]:
    print(" ", os.path.basename(f))
