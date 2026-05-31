# Canadian Markets Guide 🇨🇦

## Supported Canadian symbols (via yfinance)

| Symbol | Name | Exchange |
|--------|------|----------|
| XIU.TO | iShares S&P/TSX 60 ETF | TSX |
| XIC.TO | iShares Core S&P/TSX Composite | TSX |
| XEQT.TO | iShares Core Equity ETF Portfolio | TSX |
| XGRO.TO | iShares Core Growth ETF Portfolio | TSX |
| VFV.TO | Vanguard S&P 500 Index ETF (CAD hedged) | TSX |
| ZEB.TO | BMO Equal Weight Banks ETF | TSX |
| ZQQ.TO | BMO NASDAQ 100 Equity Hedged | TSX |
| RY.TO | Royal Bank of Canada | TSX |
| TD.TO | TD Bank | TSX |
| CNR.TO | Canadian National Railway | TSX |
| SU.TO | Suncor Energy | TSX |

Add any of these to `WATCHLIST` in `config.py`.

## Tax considerations (CRA)
- Every trade is a **taxable disposition** — keep logs
- Logs auto-saved to `logs/trades.jsonl`
- Import to **Koinly** (free ≤25 trades) for CRA reporting
- **Superficial loss rule**: don't rebuy within 30 days of a loss
- ETF trades are capital gains (50% inclusion rate)

## Free data sources for Canadian markets
| Source | What it provides | Key |
|--------|-----------------|-----|
| yfinance | TSX stocks + ETFs + US markets | None |
| CoinGecko | BTC/ETH/SOL prices | None |
| Alternative.me | Crypto Fear & Greed | None |
| Bank of Canada | CAD/USD rates | None |
| Reddit (public) | Sentiment from r/CanadianInvestor | None |

## Recommended free broker for Canadians
- **Wealthsimple Trade** — zero commission, TFSA/RRSP compatible
- **Questrade** — $0 ETF purchases, API available
- **Interactive Brokers Canada** — best API support, free paper trading

## Note on paper trading
This bot runs in **paper trading mode only** by default.  
It does not connect to any broker or execute real trades.  
You can observe signals and simulate performance before committing real capital.
