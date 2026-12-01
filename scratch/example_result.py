from datetime import date, timedelta
from engine.backtest import scan_band_touches
from engine.amfi_historical import load_amfi_historical_index
import json

class FakeOhlcData:
    def history(self, tickers, start, end):
        return {
            'CUMMINSIND': [
                {'date': '2024-12-30', 'open': 100, 'high': 101, 'low': 99, 'close': 100, 'volume': 200000},
                {'date': '2024-12-31', 'open': 100, 'high': 119.5, 'low': 99, 'close': 115, 'volume': 200000}
            ]
        }

res = scan_band_touches([{'symbol':'CUMMINSIND','name':'Cummins'}], FakeOhlcData(), date(2024,12,30), date(2024,12,31))
print(json.dumps(res.touches[0].to_dict(), indent=2))
