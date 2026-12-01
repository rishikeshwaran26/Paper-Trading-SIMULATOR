"""
Research script: Investigate NSE pre-open API, nsepython functions,
and historical IEP retrieval capability.

This is READ-ONLY research — no production code is modified.
"""

import json
import inspect
import requests
import sys

print("=" * 70)
print("STEP 1: Inspect nsepython.nse_preopen source code")
print("=" * 70)

try:
    from nsepython import nse_preopen, nse_preopen_movers, nsefetch, headers
    src = inspect.getsource(nse_preopen)
    print(src)
except Exception as e:
    print(f"Error: {e}")
