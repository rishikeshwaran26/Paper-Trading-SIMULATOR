"""
Research step 3: Test nsepython functions for historical data support.

- equity_history: does it include pre-open fields?
- security_wise_archive: does it contain OPEN = pre-open equilibrium?
- nse_preopen signature: does it accept a date parameter?

READ-ONLY research.
"""

import inspect
from nsepython import (
    nse_preopen, nse_preopen_movers,
    equity_history, equity_history_virgin,
    security_wise_archive, get_bhavcopy,
    nsefetch
)

print("=" * 70)
print("STEP 3A: Full signatures of key nsepython functions")
print("=" * 70)

for fn in [nse_preopen, nse_preopen_movers, equity_history, 
           security_wise_archive, get_bhavcopy]:
    print(f"\n--- {fn.__name__} ---")
    try:
        sig = inspect.signature(fn)
        print(f"  Signature: {sig}")
    except Exception as e:
        print(f"  Could not get signature: {e}")
    try:
        src = inspect.getsource(fn)
        print(f"  Source:\n{src[:1500]}")
    except Exception as e:
        print(f"  Could not get source: {e}")

print("\n" + "=" * 70)
print("STEP 3B: Does nse_preopen accept a date parameter?")
print("=" * 70)
sig = inspect.signature(nse_preopen)
print(f"Parameters: {list(sig.parameters.keys())}")
# Try calling with a date param (should fail gracefully if not supported)
try:
    result = nse_preopen("NIFTY", type="raw")
    # Check if there is any date filter mechanism
    print("nse_preopen returned (type='raw') - checking for date-related keys...")
    if isinstance(result, dict):
        print("Top-level keys:", list(result.keys()))
except Exception as e:
    print(f"nse_preopen call result: {type(e).__name__}: {e}")
