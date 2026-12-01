"""
Research: Attempt to download and inspect a sample CSV from howutrade.in
to determine the exact column structure of the tkanhe archive data.

The PreOpen_data.py script fetches:
  https://howutrade.in/snapdata/?data=PreOpen_FO_{date_yy.mm.dd}

Let's try several dates to understand the format.
"""
import requests
import io

# The filename pattern from the scraper is: PreOpen_FO_YY.MM.DD
# e.g., PreOpen_FO_23.04.20 for April 20, 2023

test_dates = [
    "23.04.20",  # April 20, 2023 (near end of archive)
    "23.03.31",  # March 31, 2023
    "22.01.03",  # Jan 3, 2022
    "21.06.01",  # June 1, 2021
    "20.01.02",  # Jan 2, 2020
    "19.01.02",  # Jan 2, 2019
    "18.05.11",  # May 11, 2018 (claimed start)
]

headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
}

for date_str in test_dates:
    url = f"https://howutrade.in/snapdata/?data=PreOpen_FO_{date_str}"
    try:
        r = requests.get(url, headers=headers, timeout=15)
        print(f"\nDate: {date_str}  Status: {r.status_code}  Size: {len(r.content)} bytes")
        if r.status_code == 200 and len(r.content) > 100:
            # Try to read as CSV
            try:
                import pandas as pd
                df = pd.read_csv(io.StringIO(r.text))
                print(f"  Columns: {list(df.columns)}")
                print(f"  Rows: {len(df)}")
                if "RELIANCE" in df.values or any("RELIANCE" in str(v) for v in df.values.flatten()):
                    # Find RELIANCE row
                    for col in df.columns:
                        if df[col].astype(str).str.contains("RELIANCE").any():
                            rel_row = df[df[col].astype(str).str.contains("RELIANCE")].iloc[0]
                            print(f"  RELIANCE row: {rel_row.to_dict()}")
                            break
                else:
                    print("  RELIANCE not in data")
                    print(f"  First row: {df.iloc[0].to_dict() if len(df) > 0 else 'empty'}")
            except Exception as parse_err:
                print(f"  Raw content (first 500 chars): {r.text[:500]}")
        else:
            print(f"  Response: {r.text[:300]}")
    except Exception as e:
        print(f"  ERROR: {type(e).__name__}: {e}")
