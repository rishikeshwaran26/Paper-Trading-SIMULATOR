"""
Research script: Investigate NSE pre-open API JSON structure.
Try to call the NSE pre-open endpoint and document the full response schema.

READ-ONLY research only.
"""

import json
import requests
import sys

print("=" * 70)
print("STEP 2: Call NSE market-data-pre-open API and inspect full JSON")
print("=" * 70)

try:
    from nsepython import nsefetch

    # The endpoint nsepython calls
    url = "https://www.nseindia.com/api/market-data-pre-open?key=NIFTY"
    print(f"Endpoint: {url}")
    print()

    payload = nsefetch(url)

    if payload and isinstance(payload, dict):
        print("Top-level keys:", list(payload.keys()))
        print()

        data = payload.get("data", [])
        print(f"Number of securities in response: {len(data)}")
        print()

        if data:
            # Show first entry in full
            first = data[0]
            print("Full structure of first entry:")
            print(json.dumps(first, indent=2, default=str))
            print()

            # Find RELIANCE if present
            for item in data:
                meta = item.get("metadata", {})
                if meta.get("symbol") == "RELIANCE":
                    print("RELIANCE entry found:")
                    print(json.dumps(item, indent=2, default=str))
                    break
            else:
                print("RELIANCE not in this key='NIFTY' response (expected — not in Nifty 50)")
    else:
        print("Response was empty or unexpected format")
        print("Raw payload type:", type(payload))
        print("Raw payload:", str(payload)[:500])

except Exception as e:
    print(f"Error calling NSE API: {type(e).__name__}: {e}")
    print()
    print("This is expected if market is closed or NSE is blocking the request.")
    print("The endpoint itself is documented above.")
