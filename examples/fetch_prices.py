#!/usr/bin/env python3
"""Пример: загрузка OHLCV через ccxt."""
import ccxt
import pandas as pd

def main():
    ex = ccxt.binance()
    ohlcv = ex.fetch_ohlcv("XAU/USDT", timeframe="1h", limit=100)
    df = pd.DataFrame(ohlcv, columns=["ts", "open", "high", "low", "close", "volume"])
    df["ts"] = pd.to_datetime(df["ts"], unit="ms", utc=True)
    print(df.tail())
    return df

if __name__ == "__main__":
    main()
