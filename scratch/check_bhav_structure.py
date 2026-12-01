import os
import glob
import pandas as pd

# Check Bhav Copy files
bhav_cache_dir = "data/bhavcopy_cache"
bhav_files = [f for f in os.listdir(bhav_cache_dir) if f.endswith(".csv")]
print(f"Total valid Bhav Copy files in cache: {len(bhav_files)}")

# Let's inspect a few Bhav Copy files
sample_bhav = os.path.join(bhav_cache_dir, bhav_files[0])
print(f"Sample Bhav Copy file: {sample_bhav}")
df_bhav_sample = pd.read_csv(sample_bhav)
print("Bhav Copy columns:", df_bhav_sample.columns.tolist())
print(df_bhav_sample[df_bhav_sample['SYMBOL'] == 'RELIANCE'].head())
