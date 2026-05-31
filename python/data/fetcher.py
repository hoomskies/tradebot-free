"""
data/fetcher.py  —  Free Market Data Fetcher
=============================================
All sources are free with no API key required:
  • yfinance       — stocks, ETFs, forex, TSX Canadian listings
  • Public Binance REST API — crypto OHLCV (no key needed)
  • CoinGecko      — crypto prices + metadata (free public API)
  • Alternative.me — crypto Fear & Greed Index (free)
"""
from __future__ import annotations
import logging
import time
from datetime import datetime, timedelta
from typing import Optional, Dict
import requests
import pandas as pd
import numpy as np

log = logging.getLogger(__name__)

YF_TF_MAP  = {"1h": "1h",  "4h": "1h", "1d": "1d"}
YF_PER_MAP = {"1h": "30d", "4h": "60d","1d": "2y"}

BINANCE_TF_MAP = {
    "1h": "1h", "4h": "4h", "1d": "1d",
}

COINGECKO_IDS = {
    "BTC-USD": "bitcoin",
    "ETH-USD": "ethereum",
    "SOL-USD": "solana",
}


def fetch_yfinance(symbol: str, timeframe: str,
                   limit: int = 300) -> Optional[pd.DataFrame]:
    """Fetch OHLCV from Yahoo Finance — free, no key, supports TSX (.TO)."""
    try:
        import yfinance as yf
        tf  = YF_TF_MAP.get(timeframe, "1d")
        per = YF_PER_MAP.get(timeframe, "1y")
        df  = yf.download(symbol, period=per, interval=tf,
                          progress=False, auto_adjust=True)
        if df.empty:
            return None
        df.columns = [c.lower() for c in df.columns]
        df.index   = pd.to_datetime(df.index, utc=True)
        df         = df[["open","high","low","close","volume"]].dropna()
        return df.tail(limit)
    except Exception as e:
        log.warning(f"yfinance({symbol},{timeframe}): {e}")
        return None


def fetch_binance_public(symbol: str, timeframe: str,
                          limit: int = 300) -> Optional[pd.DataFrame]:
    """
    Fetch OHLCV from Binance public REST API — NO API KEY REQUIRED.
    Works for any Binance symbol (BTCUSDT, ETHUSDT, etc.).
    """
    # Convert yfinance-style "BTC-USD" to Binance "BTCUSDT"
    binance_sym = symbol.replace("-USD","USDT").replace("-","")
    tf  = BINANCE_TF_MAP.get(timeframe, "1d")
    url = "https://api.binance.com/api/v3/klines"
    try:
        resp = requests.get(url, params={
            "symbol": binance_sym, "interval": tf, "limit": limit,
        }, timeout=10)
        resp.raise_for_status()
        raw  = resp.json()
        df   = pd.DataFrame(raw, columns=[
            "timestamp","open","high","low","close","volume",
            "close_time","quote_vol","trades","taker_buy_base",
            "taker_buy_quote","ignore"
        ])
        df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
        df.set_index("timestamp", inplace=True)
        for col in ["open","high","low","close","volume"]:
            df[col] = pd.to_numeric(df[col])
        return df[["open","high","low","close","volume"]]
    except Exception as e:
        log.warning(f"Binance public({symbol},{timeframe}): {e}")
        return None


def fetch_ohlcv(symbol: str, timeframe: str,
                limit: int = 300) -> Optional[pd.DataFrame]:
    """
    Route to the right free data source based on symbol type.
    Crypto → tries Binance public first, falls back to yfinance.
    Everything else → yfinance.
    """
    if symbol in COINGECKO_IDS or symbol.endswith("-USD"):
        df = fetch_binance_public(symbol, timeframe, limit)
        if df is not None and len(df) > 50:
            return df
    return fetch_yfinance(symbol, timeframe, limit)


def fetch_coingecko_price(symbol: str) -> Optional[float]:
    """Get latest crypto price from CoinGecko — free, no key."""
    cg_id = COINGECKO_IDS.get(symbol)
    if not cg_id:
        return None
    try:
        r = requests.get(
            f"https://api.coingecko.com/api/v3/simple/price",
            params={"ids": cg_id, "vs_currencies": "usd"},
            timeout=8,
        )
        return float(r.json()[cg_id]["usd"])
    except Exception as e:
        log.debug(f"CoinGecko price({symbol}): {e}")
        return None


def fetch_fear_greed() -> Dict:
    """
    Fetch Crypto Fear & Greed Index from Alternative.me — free, no key.
    Returns dict with value (0-100) and classification string.
    """
    try:
        r = requests.get(
            "https://api.alternative.me/fng/",
            params={"limit": 1}, timeout=8,
        )
        d = r.json()["data"][0]
        val   = int(d["value"])
        label = d["value_classification"]
        # Convert to [-1, +1] sentiment score
        score = round((val - 50) / 50, 3)
        return {"value": val, "label": label, "score": score}
    except Exception as e:
        log.debug(f"Fear & Greed fetch failed: {e}")
        return {"value": 50, "label": "Neutral", "score": 0.0}


def fetch_current_price(symbol: str) -> float:
    """Get latest close price for any symbol."""
    # Try CoinGecko for crypto first
    if symbol in COINGECKO_IDS or symbol.endswith("-USD"):
        price = fetch_coingecko_price(symbol)
        if price:
            return price
    # Fallback to yfinance
    try:
        import yfinance as yf
        t = yf.Ticker(symbol)
        return float(t.fast_info["last_price"])
    except Exception:
        # Last fallback: use last close from OHLCV
        df = fetch_ohlcv(symbol, "1d", limit=2)
        if df is not None and len(df) > 0:
            return float(df["close"].iloc[-1])
    return 0.0


def calc_atr(df: pd.DataFrame, period: int = 14) -> float:
    """ATR from OHLCV DataFrame."""
    tr = pd.concat([
        df["high"] - df["low"],
        (df["high"] - df["close"].shift()).abs(),
        (df["low"]  - df["close"].shift()).abs(),
    ], axis=1).max(axis=1)
    return float(tr.ewm(span=period, adjust=False).mean().iloc[-1])
