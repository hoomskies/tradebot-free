# Signal Engine

TradeBot combines 5 independent signal components into a single confidence score.

## Components

### 1. RSI + MACD (weight: 20%)
- **RSI < 32** → bullish signal
- **RSI > 68** → bearish signal
- **MACD histogram crosses zero** → adds ±0.25 boost
- Period: 14 bars

### 2. EMA Crossover (weight: 20%)
- **EMA9 > EMA21 > EMA50** → strong bullish alignment (+0.8)
- **EMA9 < EMA21 < EMA50** → strong bearish alignment (-0.8)
- Partial crossovers score ±0.3

### 3. Bollinger Bands (weight: 15%)
- **Price > Upper band** → bullish breakout (+0.7)
- **Price < Lower band** → bearish breakdown (-0.7)
- Midline reclaim → ±0.35
- Low bandwidth (squeeze) → reduced confidence

### 4. Volume Spike (weight: 10%)
- Triggers at 1.8× the 20-bar average
- Directionally weighted by price delta
- No spike → score = 0

### 5. Sentiment (weight: 15%)
- Blended from: Reddit posts (45%) + News RSS (30%) + Fear & Greed (25%)
- VADER lexicon NLP for text scoring
- Score range: -1.0 (very bearish) to +1.0 (very bullish)

## Multi-timeframe blending (Python bot only)
- Execution timeframe: 60% weight
- Higher timeframes: 40% combined weight
- Prevents false signals on low timeframes

## Entry threshold
Default `min_confidence = 0.35` (35%). Adjust in `config.py`.

## Tuning tips
| Goal | Change |
|------|--------|
| Fewer, higher-quality trades | Increase `min_confidence` to 0.45-0.55 |
| More trades | Decrease `min_confidence` to 0.25-0.30 |
| Less RSI sensitivity | Widen `rsi_oversold`/`rsi_overbought` range |
| More weight on sentiment | Increase sentiment weight, decrease others proportionally |
