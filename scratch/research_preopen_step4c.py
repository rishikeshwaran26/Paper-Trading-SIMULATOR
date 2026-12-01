"""
Research step 4c: Confirm that the date parameter is ignored by NSE API.
Compare RELIANCE iep for date=01-10-2026 vs date=30-09-2026 vs date=15-08-2024.
Also inspect the 'timestamp' top-level field.

READ-ONLY research.
"""

import json
from nsepython import nsefetch

def get_reliance_iep_for_date(date_str):
    url = f"https://www.nseindia.com/api/market-data-pre-open?key=FO&date={date_str}"
    try:
        payload = nsefetch(url)
        if isinstance(payload, dict):
            timestamp = payload.get("timestamp", "NOT PRESENT")
            data = payload.get("data", [])
            for item in data:
                if item.get("metadata", {}).get("symbol") == "RELIANCE":
                    iep = item["metadata"].get("iep")
                    final_price = item["detail"]["preOpenMarket"].get("finalPrice")
                    last_update = item["detail"]["preOpenMarket"].get("lastUpdateTime")
                    return {
                        "date_param": date_str,
                        "api_timestamp": timestamp,
                        "iep": iep,
                        "finalPrice": final_price,
                        "lastUpdateTime": last_update,
                    }
            return {"date_param": date_str, "error": "RELIANCE not in response", "n_records": len(data)}
        return {"date_param": date_str, "error": "unexpected response"}
    except Exception as e:
        return {"date_param": date_str, "error": f"{type(e).__name__}: {e}"}

print("=" * 70)
print("CONFIRMING: Does NSE API date= param return different historical data?")
print("=" * 70)
print()
print("Strategy: if iep values are IDENTICAL for all dates, API ignores the param")
print()

test_dates = ["01-10-2026", "30-09-2026", "15-08-2024", "01-01-2021", "01-01-2019"]

results = []
for d in test_dates:
    r = get_reliance_iep_for_date(d)
    results.append(r)
    print(f"date_param={d}")
    print(f"  api_timestamp: {r.get('api_timestamp', 'N/A')}")
    print(f"  iep: {r.get('iep', r.get('error', 'N/A'))}")
    print(f"  finalPrice: {r.get('finalPrice', 'N/A')}")
    print(f"  lastUpdateTime: {r.get('lastUpdateTime', 'N/A')}")
    print()

# Conclusion
iep_values = [r.get("iep") for r in results if "iep" in r]
if len(set(iep_values)) == 1:
    print("CONCLUSION: All date params returned IDENTICAL iep value.")
    print(f"  Unique iep: {iep_values[0]}")
    print("  The NSE API IGNORES the &date= parameter.")
    print("  It ALWAYS returns the current live pre-open data.")
    print("  Historical retrieval via this endpoint is NOT POSSIBLE.")
else:
    print("CONCLUSION: Different values returned — API may support date filtering.")
    print(f"  Values: {iep_values}")
