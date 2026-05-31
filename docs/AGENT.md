# AI Review Agent

The AI agent analyses your trade history and gives specific, data-backed recommendations.

## Web app
Requires a free Anthropic API key from [console.anthropic.com](https://console.anthropic.com).  
Uses `claude-haiku-4-5` — very fast and cheap (~$0.01 per review).

## Python bot
Uses [Ollama](https://ollama.com) — runs 100% locally, completely free, no internet needed.

### Ollama setup
```bash
brew install ollama
ollama pull llama3.2   # ~2GB download, once only
ollama serve           # start the server
```

### Supported models (all free)
| Model | Size | Speed | Quality |
|-------|------|-------|---------|
| `llama3.2` | 2GB | Fast | ⭐⭐⭐⭐ Recommended |
| `mistral` | 4GB | Medium | ⭐⭐⭐⭐ |
| `gemma2` | 5GB | Medium | ⭐⭐⭐⭐ |

Change model in `config.py`: `OLLAMA_MODEL = "mistral"`

## What the agent analyses
- Trade win rate, avg win, avg loss, profit factor
- Performance by exit reason (tp_hit vs sl_hit vs sentiment_reversal)
- Current signal readings and confidence levels
- Fear & Greed index and blended sentiment
- Worst and best trades with signal context

## Example output
```json
{
  "grade": "B+",
  "summary": "Strong sentiment edge on crypto, but stop-losses too tight causing premature exits.",
  "parameter_changes": [
    {
      "param": "RISK_CFG.atr_sl_multiplier",
      "current": "2.0",
      "suggested": "2.5",
      "reason": "6 of 8 sl_hit losses occurred within 2.1x ATR — widening to 2.5 would have kept 4 of those open to reach TP",
      "confidence": "high"
    }
  ]
}
```

## Review frequency
- Python bot: every 12 hours automatically (configurable in `config.py`)
- Web app: on demand — click "Run AI review"
- Minimum 5 trades needed before review runs
