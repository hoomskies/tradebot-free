# TradeBot Free 🤖📈

> A fully free, open-source algorithmic trading bot with a live web dashboard and AI-powered trade review agent. Built for Canadian markets. No paid APIs required.

![Paper Trading](https://img.shields.io/badge/mode-paper%20trading-blue)
![Free](https://img.shields.io/badge/cost-100%25%20free-brightgreen)
![Canada](https://img.shields.io/badge/market-🇨🇦%20Canada-red)
![License](https://img.shields.io/badge/license-MIT-lightgrey)

---

## 🚀 Two ways to use it

### Option A — Web app (zero install, runs in browser)
Open `web/index.html` in any browser. That's it.  
Or use the live hosted version: **[→ tradebot-free.github.io](https://your-username.github.io/tradebot-free)**

### Option B — Python bot (runs 24/7 on your Mac or server)
One-command install on Mac:
```bash
bash python/install.sh
```

---

## ✨ Features

| Feature | Web app | Python bot |
|---------|---------|------------|
| Live crypto prices (BTC, ETH, SOL) | ✅ | ✅ |
| Canadian ETFs (XIU, XIC, XEQT, VFV, ZEB) | — | ✅ |
| RSI + MACD crossover signals | ✅ | ✅ |
| EMA 9/21/50 crossover | ✅ | ✅ |
| Bollinger Band breakout | ✅ | ✅ |
| Volume spike detection | ✅ | ✅ |
| NLP sentiment (Reddit + Fear & Greed) | ✅ | ✅ |
| ATR-based dynamic SL/TP | ✅ | ✅ |
| Trailing stop loss | ✅ | ✅ |
| Multi-timeframe signals | — | ✅ |
| AI review agent (local Ollama LLM) | ✅ | ✅ |
| Paper trading simulation | ✅ | ✅ |
| 24/7 server mode | — | ✅ |

---

## 📁 Repository structure

```
tradebot-free/
├── web/
│   └── index.html          ← Standalone web app (open in any browser)
│
├── python/
│   ├── install.sh          ← One-command Mac installer
│   ├── main.py             ← Bot orchestrator & CLI
│   ├── config.py           ← All settings (symbols, risk, thresholds)
│   ├── requirements.txt
│   ├── bot/
│   │   ├── signals.py      ← RSI, MACD, EMA, BB, Volume, Sentiment engine
│   │   ├── risk.py         ← ATR SL/TP, trailing stop, paper trading
│   │   └── sentiment.py    ← Free NLP pipeline (VADER + Reddit + F&G)
│   ├── agent/
│   │   └── review_agent.py ← AI review agent (Ollama local LLM)
│   └── data/
│       └── fetcher.py      ← Free data sources (yfinance, Binance, CoinGecko)
│
└── docs/
    ├── SIGNALS.md          ← How signals are calculated
    ├── RISK.md             ← Risk management explained
    ├── AGENT.md            ← AI agent setup guide
    └── CANADA.md           ← Canadian-specific setup notes
```

---

## 📊 Signal engine

Every symbol is scored across 5 components, blended into a confidence score:

| Component | Weight | Source |
|-----------|--------|--------|
| RSI + MACD | 20% | Technical |
| EMA crossover (9/21/50) | 20% | Technical |
| Bollinger Bands | 15% | Technical |
| Volume spike | 10% | Technical |
| Sentiment (Reddit + Fear & Greed) | 15% | NLP |

A `LONG` or `SHORT` signal fires when confidence ≥ 35%.

---

## 🛡️ Risk management

- **ATR-based stop loss** — 2× ATR below entry (long) or above (short)
- **ATR-based take profit** — 3.5× ATR (1:1.75 risk/reward)
- **Trailing stop** — ratchets at 1.5× ATR from price peak
- **Sentiment reversal** — closes position if sentiment flips hard
- **Opposite signal** — closes if a strong opposing signal fires
- **Circuit breakers** — 3% daily loss limit, 15% max drawdown halts bot

---

## 🤖 AI review agent

The agent runs every 12 hours and analyses:
- Your trade history (wins, losses, exit reasons)
- Current signal readings and confidence
- Market sentiment and Fear & Greed index

It outputs specific recommendations like:
> *"Increase min_confidence from 35% to 45% — 8 of your 10 losses had confidence below 42%"*

**Web app:** Needs a free [Anthropic API key](https://console.anthropic.com)  
**Python bot:** Uses [Ollama](https://ollama.com) (100% local, no API key needed)

---

## 🇨🇦 Canadian markets

The Python bot watches:

| Symbol | Name | Class |
|--------|------|-------|
| XIU.TO | iShares S&P/TSX 60 | ETF |
| XIC.TO | iShares Core S&P/TSX Composite | ETF |
| XEQT.TO | iShares Core Equity Portfolio | ETF |
| VFV.TO | Vanguard S&P 500 (CAD) | ETF |
| ZEB.TO | BMO Equal Weight Banks | ETF |
| BTC-USD | Bitcoin | Crypto |
| ETH-USD | Ethereum | Crypto |
| SOL-USD | Solana | Crypto |

All data via **yfinance** (free) and **Binance public API** (free, no key).

---

## ⚡ Quick start (Python)

```bash
# 1. Clone
git clone https://github.com/your-username/tradebot-free.git
cd tradebot-free

# 2. One-command install (Mac)
bash python/install.sh

# 3. Or manual setup
cd python
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python main.py --backtest 90    # test first
python main.py                  # run live (paper trading)
```

---

## ⚙️ Configuration

Edit `python/config.py` to customise:

```python
STARTING_CAPITAL = 100_000.0   # Virtual starting capital

# Add/remove symbols
WATCHLIST = {
    "BTC-USD": "crypto",
    "XIU.TO":  "etf",
    # Add any yfinance-compatible symbol here
}

# Signal thresholds
SIGNAL_CFG.min_confidence   = 0.35   # Lower = more trades, less selective
SIGNAL_CFG.rsi_oversold     = 32.0   # Below this = bullish RSI signal
RISK_CFG.atr_sl_multiplier  = 2.0    # Wider = larger stops
RISK_CFG.atr_tp_multiplier  = 3.5    # Higher = bigger profit targets
```

---

## 📋 Commands

```bash
python main.py                  # Start paper trading
python main.py --backtest 90    # Backtest last 90 days
python main.py --agent-only     # Run AI review once
python main.py --log-level DEBUG
```

---

## ⚠️ Disclaimer

This is a paper trading simulator for educational purposes. It does not execute real trades or connect to any broker. Algorithmic trading carries significant financial risk. Always consult a financial advisor before trading with real money. Past paper trading performance does not guarantee future real results.

---

## 📄 License

MIT — free to use, modify, and distribute. See [LICENSE](LICENSE).

---

## 🤝 Contributing

PRs welcome. Key areas for improvement:
- Additional signal types (VWAP, Ichimoku, etc.)
- More Canadian ETF coverage
- IBKR / Questrade broker integration
- Backtesting framework improvements
