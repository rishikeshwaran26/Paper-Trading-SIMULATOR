"""
Research step 2b: Try key=ALL to get all pre-open data including RELIANCE.
Also inspect the 'msg' field to understand why data is empty.
Also try key=FO since RELIANCE is an F&O stock.
"""

import json
from nsepython import nsefetch

for key in ["ALL", "FO", "NIFTY", "OTHERS"]:
    print(f"\n{'=' * 60}")
    print(f"key={key}")
    url = f"https://www.nseindia.com/api/market-data-pre-open?key={key}"
    try:
        payload = nsefetch(url)
        if isinstance(payload, dict):
            msg = payload.get("msg", "")
            data = payload.get("data", [])
            print(f"  msg: {repr(msg)}")
            print(f"  data length: {len(data)}")
            if data:
                # show first item structure
                first = data[0]
                print(f"  First item keys: {list(first.keys())}")
                if "detail" in first:
                    print(f"  First detail keys: {list(first['detail'].keys())}")
                if "metadata" in first:
                    print(f"  First metadata keys: {list(first['metadata'].keys())}")
                # Search for RELIANCE
                for item in data:
                    if item.get("metadata", {}).get("symbol") == "RELIANCE":
                        print(f"\n  RELIANCE found! Full entry:")
                        print(json.dumps(item, indent=4, default=str))
                        break
        else:
            print(f"  Response type: {type(payload)}")
            print(f"  Response: {str(payload)[:200]}")
    except Exception as e:
        print(f"  Error: {type(e).__name__}: {e}")
