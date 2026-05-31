"""
TradeBot Free Edition — config.py
==================================
100% free. No paid API keys required.
Data:      yfinance + public Binance REST + CoinGecko + Alternative.me
Sentiment: Reddit (free) + VADER (local NLP)
AI agent:  Ollama (local LLM, runs on your Mac — free forever)
Trading:   Paper simulation only (no broker account needed)
"""
from dataclasses import dataclass, field
from typing import List, Dict

# ── Ollama (local AI — completely free, runs on your Mac) ──────────────────
OLLAMA_BASE_URL = "http://localhost:11434"
OLLAMA_MODEL    = "llama3.2"   # or "mistral", "gemma2" — all free

# ── Reddit API (free — just needs a free app registration) ─────────────────
# Sign up at reddit.com/prefs/apps → create "script" app → copy these:
REDDIT_CLIENT_ID     = ""    # e.g. "abc123xyz"
REDDIT_CLIENT_SECRET = ""    # e.g. "secretstring"
REDDIT_USER_AGENT    = "TradeBotFree/1.0 (by /u/your_reddit_username)"

# ── NewsAPI (free tier — 100 requests/day, register at newsapi.org) ─────────
NEWSAPI_KEY = ""   # Optional — bot works fine without it

# ── Everything else is completely free with no signup ──────────────────────
# yfinance     → free, no key
# CoinGecko    → free public API, no key
# Alternative.me → free crypto fear & greed index, no key
# Public Binance REST → free market data, no key needed

# ── Paper trading portfolio ────────────────────────────────────────────────
STARTING_CAPITAL = 100_000.0   # Simulated CAD

# ── What to trade (yfinance symbols) ──────────────────────────────────────
# Crypto uses CoinGecko/public Binance. Stocks/ETFs use yfinance.
WATCHLIST: Dict[str, str] = {
    # Crypto (via CoinGecko + public Binance)
    "BTC-USD":  "crypto",
    "ETH-USD":  "crypto",
    "SOL-USD":  "crypto",
    # Canadian ETFs (TSX — great for Canadians, via yfinance)
    "XIU.TO":   "etf",      # iShares S&P/TSX 60
    "XIC.TO":   "etf",      # iShares Core S&P/TSX Composite
    "XEQT.TO":  "etf",      # iShares Core Equity ETF Portfolio
    "VFV.TO":   "etf",      # Vanguard S&P 500 (CAD hedged)
    "ZEB.TO":   "etf",      # BMO Equal Weight Banks
    # US stocks accessible from Canada (via yfinance)
    "AAPL":     "equity",
    "NVDA":     "equity",
    # Gold (safe haven, popular in Canada)
    "GLD":      "etf",
}

TIMEFRAMES: List[str] = ["1h", "4h", "1d"]

EXEC_TF: Dict[str, str] = {
    "crypto": "1h",
    "equity": "1d",
    "etf":    "1d",
}

# ── Signal parameters ──────────────────────────────────────────────────────
@dataclass
class SignalConfig:
    rsi_period:          int   = 14
    rsi_oversold:        float = 32.0
    rsi_overbought:      float = 68.0
    macd_fast:           int   = 12
    macd_slow:           int   = 26
    macd_signal:         int   = 9
    ema_fast:            int   = 9
    ema_mid:             int   = 21
    ema_slow:            int   = 50
    bb_period:           int   = 20
    bb_std:              float = 2.0
    vol_spike_factor:    float = 1.8
    sentiment_long_min:  float = 0.20
    sentiment_short_max: float = -0.20
    min_confidence:      float = 0.58
    weights: Dict[str, float] = field(default_factory=lambda: {
        "rsi_macd":  0.25,
        "ema_cross": 0.20,
        "bb":        0.15,
        "volume":    0.15,
        "sentiment": 0.25,
    })

# ── Risk parameters ────────────────────────────────────────────────────────
@dataclass
class RiskConfig:
    max_position_pct:    float = 0.05
    max_open_positions:  int   = 8
    max_daily_loss_pct:  float = 0.03
    max_drawdown_pct:    float = 0.15
    atr_period:          int   = 14
    atr_sl_multiplier:   float = 2.0
    atr_tp_multiplier:   float = 3.5
    trailing_enabled:    bool  = True
    trailing_atr_mult:   float = 1.5
    max_hold_bars:       int   = 48
    sentiment_exit_flip: float = 0.40

# ── AI agent ───────────────────────────────────────────────────────────────
@dataclass
class AgentConfig:
    review_interval_hours: int = 12
    min_trades_for_review: int = 5
    suggestion_log_path:   str = "logs/agent_suggestions.jsonl"
    trade_log_path:        str = "logs/trades.jsonl"

SIGNAL_CFG = SignalConfig()
RISK_CFG   = RiskConfig()
AGENT_CFG  = AgentConfig()
LOG_LEVEL  = "INFO"
LOG_FILE   = "logs/bot.log"
