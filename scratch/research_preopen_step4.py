"""
Research step 4: Attempt historical IEP retrieval from NSE API.

Test whether the NSE market-data-pre-open endpoint accepts a date parameter.
Test security_wise_archive for OPEN/pre-open fields.
Test equity_history for pre-open fields.

READ-ONLY research.
"""

import json
from nsepython import nsefetch, security_wise_archive, equity_history

print("=" * 70)
print("TEST 4A: Does NSE pre-open endpoint accept a historical date param?")
print("=" * 70)

# Attempt 1: Try adding &date= parameter
test_dates = ["01-10-2026", "30-09-2026", "29-09-2026", "01-01-2025", "15-08-2024"]
base_url = "https://www.nseindia.com/api/market-data-pre-open?key=FO"

for date_str in test_dates[:2]:  # Only test first two to avoid timeout spam
    try:
        url_with_date = base_url + f"&date={date_str}"
        print(f"\nAttempting: {url_with_date}")
        payload = nsefetch(url_with_date)
        if isinstance(payload, dict):
            print(f"  Response keys: {list(payload.keys())}")
            data = payload.get("data", [])
            msg = payload.get("msg", "")
            print(f"  msg: {repr(msg)}")
            print(f"  data length: {len(data)}")
        else:
            print(f"  Response: {str(payload)[:300]}")
    except Exception as e:
        print(f"  ERROR: {type(e).__name__}: {e}")

print()
print("=" * 70)
print("TEST 4B: security_wise_archive for RELIANCE — what fields does it have?")
print("Does it contain OPEN price or any pre-open fields?")
print("=" * 70)

try:
    df = security_wise_archive("01-09-2026", "03-10-2026", "RELIANCE", "EQ")
    print(f"Columns in security_wise_archive: {list(df.columns)}")
    print(f"Number of rows: {len(df)}")
    if len(df) > 0:
        print("\nFirst row:")
        print(df.iloc[0].to_dict())
        # Check for any pre-open related column
        preopen_cols = [c for c in df.columns if any(k in c.lower() for k in ["open", "pre", "iep", "equilibrium"])]
        print(f"\nPre-open / Open related columns: {preopen_cols}")
except Exception as e:
    print(f"Error: {type(e).__name__}: {e}")

print()
print("=" * 70)
print("TEST 4C: equity_history for RELIANCE — does it include OPEN and is it pre-open?")
print("=" * 70)

try:
    df = equity_history("RELIANCE", "EQ", "01-09-2026", "03-10-2026")
    print(f"Columns: {list(df.columns)}")
    if len(df) > 0:
        print(f"\nFirst row:\n{df.iloc[0].to_dict()}")
        open_cols = [c for c in df.columns if "open" in c.lower() or "iep" in c.lower()]
        print(f"\nOPEN/IEP related columns: {open_cols}")
except Exception as e:
    print(f"Error: {type(e).__name__}: {e}")
