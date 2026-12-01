import sys
import csv
from datetime import date
from collections import defaultdict

# Add current dir to path to import engine
sys.path.append('.')

from engine.bhavcopy import NSEBhavcopyData
from engine.backtest import scan_band_touches_bhavcopy
from engine.amfi_historical import get_market_cap_classification

def main():
    print("Initializing BhavcopyData...")
    bc = NSEBhavcopyData('data/bhavcopy_cache')
    
    # Load universe
    rows = []
    with open('data/nse_universe.csv', newline='', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for r in reader:
            rows.append({"symbol": r["symbol"], "name": r.get("name", r["symbol"])})

    start = date(2024, 7, 1)
    end = date(2024, 8, 30)
    print(f"Scanning band touches from {start} to {end}...")
    
    res = scan_band_touches_bhavcopy(rows, bc, None, start, end, direction="up")

    touches = res.touches
    print(f"\nReturned {len(touches)} touches.")
    
    stats = defaultdict(int)
    for t in touches:
        stats[t.market_cap_classification] += 1
        
    print(f"\nClassification counts:")
    for k, v in stats.items():
        print(f"  {k}: {v}")
        
    print("\nSample real touches:")
    for t in touches[:15]:
        print(f"Date: {t.date} | Symbol: {t.symbol} | Direction: {t.direction} | Touch %: {t.touch_pct} | AMFI: {t.market_cap_classification}")
        
    print("\nIndependent Lookup Verification:")
    for t in touches[:15]:
        indep = get_market_cap_classification(t.symbol, t.date)
        match = indep == t.market_cap_classification
        print(f"Symbol: {t.symbol} | Date: {t.date} | Expected: {t.market_cap_classification} | Actual: {indep} | Match: {match}")
        assert match, f"Mismatch for {t.symbol} on {t.date}"

    print("\nVerification complete.")

if __name__ == "__main__":
    main()
