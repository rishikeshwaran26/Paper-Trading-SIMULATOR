import yfinance as yf
import pandas as pd

SYMBOL = "RELIANCE.NS"

print("=" * 65)
print("       YAHOO FINANCE - 1 MINUTE INTRADAY DATA TEST")
print("=" * 65)

print(f"\nStock: {SYMBOL}")
print("Interval: 1 minute")
print("Period: Latest available trading day")
print("\nDownloading data from Yahoo Finance...\n")

try:
    stock = yf.Ticker(SYMBOL)

    data = stock.history(
        period="1d",
        interval="1m",
        auto_adjust=False,
        prepost=False
    )

    if data.empty:
        print("ERROR: Yahoo Finance returned no data.")
        raise SystemExit(1)

    # Convert timestamps to Indian Standard Time
    if data.index.tz is None:
        data.index = data.index.tz_localize("UTC")

    data.index = data.index.tz_convert("Asia/Kolkata")

    # Select 9:15 AM to 9:29 AM candles
    morning_data = data.between_time("09:15", "09:29").copy()

    if morning_data.empty:
        print("No candles found between 9:15 AM and 9:30 AM.")
        print("\nAvailable timestamps:")
        print(data.index)
        raise SystemExit(1)

    # Display required columns
    columns = ["Open", "High", "Low", "Close", "Volume"]

    print("=" * 65)
    print("RELIANCE - FIRST 15 MINUTES")
    print("=" * 65)

    print(morning_data[columns].to_string())

    print("\n" + "=" * 65)
    print("DATA VALIDATION")
    print("=" * 65)

    print(f"Total candles received: {len(morning_data)}")
    print(f"First candle: {morning_data.index[0]}")
    print(f"Last candle:  {morning_data.index[-1]}")

    print("\nCandle count:", len(morning_data), "/ 15")

    if len(morning_data) == 15:
        print("SUCCESS: All 15 one-minute candles received.")
    else:
        print("WARNING: Expected 15 candles, but received",
              len(morning_data))

    print("\n" + "=" * 65)
    print("TEST COMPLETED")
    print("=" * 65)

except Exception as error:
    print("\nERROR:", error)
