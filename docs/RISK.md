# Risk Management

## Position sizing
- Maximum 5% of portfolio per trade (`max_position_pct`)
- Kelly-inspired confidence scaling: higher confidence = slightly larger size
- Size formula: `capital × max_pos_pct / (ATR_SL × ATR)`

## Stop loss
- **Hard SL** — fixed at `ATR × atr_sl_multiplier` (default 2.0×) from entry
- **Trailing SL** — ratchets up/down at `ATR × 1.5` from price peak
- Active SL = max(hard SL, trailing SL) for longs

## Take profit
- Fixed at `ATR × atr_tp_multiplier` (default 3.5×) from entry
- Implied R:R ratio = 3.5 / 2.0 = **1.75:1**

## Additional exits
| Exit reason | Condition |
|-------------|-----------|
| `tp_hit` | Price reaches take-profit level |
| `sl_hit` | Price breaches stop-loss |
| `sl_trailing` | Trailing stop triggered |
| `opposite_signal` | Strong signal fires in opposite direction |
| `sentiment_reversal` | Sentiment crosses ±0.50 against position |
| `max_hold` | Position held longer than max bars |

## Circuit breakers
| Limit | Default | Behaviour |
|-------|---------|-----------|
| Daily loss limit | 3% | Pauses new entries for the day |
| Max drawdown | 15% | Halts bot entirely |
| Max open positions | 8 | No new entries until one closes |

## Tuning tips
| Goal | Change |
|------|--------|
| Tighter stops | Decrease `atr_sl_multiplier` (e.g. 1.5) |
| Higher R:R | Increase `atr_tp_multiplier` (e.g. 4.0-5.0) |
| More aggressive trailing | Decrease `trailing_atr_mult` (e.g. 1.0) |
| Larger positions | Increase `max_position_pct` (use caution) |
