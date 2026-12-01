import os
import sys
import hashlib
import urllib.request
import py7zr

URL = "https://raw.githubusercontent.com/tkanhe/NSE-India-PreOpen-Market-Data/main/Preopen_Market_Data_FO.7z"
SCRATCH_DIR = os.path.abspath("scratch")
ARCHIVE_PATH = os.path.join(SCRATCH_DIR, "Preopen_Market_Data_FO.7z")
EXTRACT_DIR = os.path.join(SCRATCH_DIR, "preopen_archive")

os.makedirs(SCRATCH_DIR, exist_ok=True)
os.makedirs(EXTRACT_DIR, exist_ok=True)

print(f"Downloading from {URL} to {ARCHIVE_PATH}...")
headers = {'User-Agent': 'Mozilla/5.0'}
req = urllib.request.Request(URL, headers=headers)
with urllib.request.urlopen(req) as resp, open(ARCHIVE_PATH, "wb") as out_f:
    data = resp.read()
    out_f.write(data)

size = os.path.getsize(ARCHIVE_PATH)
sha256 = hashlib.sha256(open(ARCHIVE_PATH, "rb").read()).hexdigest()
print(f"Downloaded size: {size} bytes ({size / (1024*1024):.2f} MB)")
print(f"SHA-256: {sha256}")

print(f"Extracting to {EXTRACT_DIR}...")
with py7zr.SevenZipFile(ARCHIVE_PATH, mode='r') as z:
    z.extractall(path=EXTRACT_DIR)

print("Extraction completed successfully!")
files = os.listdir(EXTRACT_DIR)
print(f"Total entries in extract dir: {len(files)}")
print(f"First 10 entries: {files[:10]}")
