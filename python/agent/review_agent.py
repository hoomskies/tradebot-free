"""
agent/review_agent.py  —  Free AI Trade Review Agent (Ollama)
==============================================================
Uses Ollama (local LLM running on your Mac) — completely free forever.
No Anthropic account, no API costs, no internet required for inference.

Supported free models (install with `ollama pull <name>`):
  llama3.2   — best reasoning, recommended
  mistral    — fast, solid analysis
  gemma2     — Google's free model, good for structured output
  phi3       — Microsoft's small model, very fast on Mac

Analyses:
  • Bot's own trade history (from logs/trades.jsonl)
  • Free external data: CoinGecko, Fear & Greed, Reddit sentiment
  • Generates specific, code-level improvement suggestions
"""
from __future__ import annotations
import json
import logging
import re
from datetime import datetime
from pathlib import Path
from typing import List, Optional
import requests

from config import OLLAMA_BASE_URL, OLLAMA_MODEL, AGENT_CFG, SIGNAL_CFG, RISK_CFG

log = logging.getLogger(__name__)


# ── Ollama connectivity ──────────────────────────────────────────────────

def check_ollama() -> bool:
    """Check if Ollama is running locally."""
    try:
        r = requests.get(f"{OLLAMA_BASE_URL}/api/tags", timeout=3)
        return r.status_code == 200
    except Exception:
        return False


def ollama_chat(prompt: str, model: str = OLLAMA_MODEL,
                max_tokens: int = 2048) -> Optional[str]:
    """
    Call local Ollama API. Returns response text or None.
    Ollama must be running: `ollama serve` in a terminal.
    """
    try:
        r = requests.post(
            f"{OLLAMA_BASE_URL}/api/generate",
            json={"model": model, "prompt": prompt,
                  "stream": False, "options": {"num_predict": max_tokens}},
            timeout=180,   # local LLM can be slow on first run
        )
        r.raise_for_status()
        return r.json().get("response", "").strip()
    except requests.exceptions.ConnectionError:
        log.error("Ollama not running. Start it with: ollama serve")
        return None
    except Exception as e:
        log.error(f"Ollama error: {e}")
        return None


# ── Trade log analysis ───────────────────────────────────────────────────

def load_trades(path: str, limit: int = 100) -> List[dict]:
    p = Path(path)
    if not p.exists():
        return []
    lines = p.read_text().strip().split("\n")
    trades = []
    for line in lines[-limit:]:
        try:
            trades.append(json.loads(line))
        except Exception:
            pass
    return trades


def stats(trades: List[dict]) -> dict:
    if not trades: return {}
    pnls   = [t.get("pnl",0) for t in trades]
    wins   = [p for p in pnls if p>0]
    losses = [p for p in pnls if p<0]
    by_exit = {}; by_sym = {}; by_cls = {}

    for t in trades:
        er = t.get("exit_reason","?")
        sy = t.get("symbol","?")
        cl = t.get("asset_class","?")
        p  = t.get("pnl",0)
        by_exit.setdefault(er,[]).append(p)
        by_sym.setdefault(sy,[]).append(p)
        by_cls.setdefault(cl,[]).append(p)

    avg = lambda l: round(sum(l)/len(l),2) if l else 0

    return {
        "total":          len(trades),
        "win_rate":       round(len(wins)/len(trades),3),
        "avg_win":        avg(wins),
        "avg_loss":       avg(losses),
        "profit_factor":  round(sum(wins)/(-sum(losses)+1e-9),2),
        "total_pnl":      round(sum(pnls),2),
        "by_exit":        {k:{"n":len(v),"avg":avg(v)} for k,v in by_exit.items()},
        "by_symbol":      {k:{"n":len(v),"avg":avg(v)} for k,v in by_sym.items()},
        "by_class":       {k:{"n":len(v),"avg":avg(v)} for k,v in by_cls.items()},
        "worst_5":        sorted(trades,key=lambda x:x.get("pnl",0))[:5],
        "best_5":         sorted(trades,key=lambda x:x.get("pnl",0),reverse=True)[:5],
    }


# ── Free external data for agent context ─────────────────────────────────

def fetch_free_market_context() -> dict:
    """Gather free external market data to enrich the agent's analysis."""
    ctx = {"timestamp": datetime.utcnow().isoformat()}

    # Fear & Greed
    try:
        from data.fetcher import fetch_fear_greed
        ctx["fear_greed"] = fetch_fear_greed()
    except Exception: pass

    # CoinGecko top coins data
    try:
        r = requests.get(
            "https://api.coingecko.com/api/v3/coins/markets",
            params={"vs_currency":"usd","order":"market_cap_desc",
                    "per_page":10,"page":1,"price_change_percentage":"24h"},
            timeout=10,
        )
        ctx["top_crypto"] = [
            {"symbol": c["symbol"].upper(),
             "price_change_24h": c.get("price_change_percentage_24h",0),
             "market_cap_rank": c.get("market_cap_rank")}
            for c in r.json()[:8]
        ]
    except Exception: pass

    # TSX index via yfinance (Canadian context)
    try:
        import yfinance as yf
        tsx = yf.download("^OSPTSX", period="5d", interval="1d", progress=False, auto_adjust=True)
        if not tsx.empty:
            chg = float((tsx["Close"].iloc[-1]-tsx["Close"].iloc[-2])/tsx["Close"].iloc[-2]*100)
            ctx["tsx_5d_change_pct"] = round(chg,2)
    except Exception: pass

    return ctx


# ── Prompt builder ────────────────────────────────────────────────────────

def build_prompt(trade_stats: dict, recent_trades: list,
                 market_ctx: dict, cfg_snap: dict) -> str:
    stats_str  = json.dumps(trade_stats, indent=2, default=str)
    trades_str = json.dumps(recent_trades[-20:], indent=2, default=str)
    market_str = json.dumps(market_ctx, indent=2, default=str)
    cfg_str    = json.dumps(cfg_snap, indent=2, default=str)

    return f"""You are an expert quantitative trading analyst reviewing an automated trading bot.

CURRENT BOT CONFIG:
{cfg_str}

TRADE STATISTICS:
{stats_str}

RECENT TRADES (last 20):
{trades_str}

MARKET CONTEXT:
{market_str}

Provide a structured analysis as valid JSON only (no markdown, no preamble):

{{
  "grade": "A/B/C/D/F",
  "summary": "2-3 sentence assessment",
  "what_worked": [
    {{"observation": "...", "evidence": "...", "reinforce": "..."}}
  ],
  "what_failed": [
    {{"observation": "...", "evidence": "...", "root_cause": "...", "fix": "..."}}
  ],
  "parameter_changes": [
    {{
      "param": "e.g. SIGNAL_CFG.rsi_oversold",
      "current": "35.0",
      "suggested": "30.0",
      "reason": "...",
      "confidence": "high|medium|low"
    }}
  ],
  "strategy_changes": [
    {{"area": "entry|exit|sizing", "current": "...", "suggested": "...", "code_hint": "..."}}
  ],
  "priority_actions": ["action 1", "action 2", "action 3"]
}}

Be specific. Reference actual trade data. Every suggestion must cite evidence.
Return ONLY valid JSON — no explanation before or after."""


# ── Main agent ────────────────────────────────────────────────────────────

class TradeReviewAgent:
    """
    Free local AI review agent using Ollama.

    Usage:
        agent = TradeReviewAgent()
        result = agent.run()
    """
    def __init__(self):
        self.cfg = AGENT_CFG

    def _cfg_snapshot(self):
        return {
            "rsi_oversold": SIGNAL_CFG.rsi_oversold,
            "rsi_overbought": SIGNAL_CFG.rsi_overbought,
            "ema_fast/mid/slow": f"{SIGNAL_CFG.ema_fast}/{SIGNAL_CFG.ema_mid}/{SIGNAL_CFG.ema_slow}",
            "bb_std": SIGNAL_CFG.bb_std,
            "vol_spike_factor": SIGNAL_CFG.vol_spike_factor,
            "sentiment_long_min": SIGNAL_CFG.sentiment_long_min,
            "min_confidence": SIGNAL_CFG.min_confidence,
            "signal_weights": SIGNAL_CFG.weights,
            "atr_sl_mult": RISK_CFG.atr_sl_multiplier,
            "atr_tp_mult": RISK_CFG.atr_tp_multiplier,
            "trailing_atr_mult": RISK_CFG.trailing_atr_mult,
            "max_position_pct": RISK_CFG.max_position_pct,
            "max_hold_bars": RISK_CFG.max_hold_bars,
        }

    def run(self) -> dict:
        """Full review cycle. Returns parsed suggestion dict."""
        log.info("=== AI Review Agent (Ollama) starting ===")

        if not check_ollama():
            log.error(
                "Ollama is not running!\n"
                "Fix: open a new Terminal tab and run:  ollama serve\n"
                "Then re-run the agent."
            )
            return {"status": "ollama_not_running",
                    "fix": "Run 'ollama serve' in a terminal, then retry"}

        trades = load_trades(self.cfg.trade_log_path)
        if len(trades) < self.cfg.min_trades_for_review:
            log.info(f"Only {len(trades)} trades — need {self.cfg.min_trades_for_review} to review")
            return {"status": "insufficient_trades", "have": len(trades),
                    "need": self.cfg.min_trades_for_review}

        trade_stats  = stats(trades)
        market_ctx   = fetch_free_market_context()
        cfg_snap     = self._cfg_snapshot()
        prompt       = build_prompt(trade_stats, trades, market_ctx, cfg_snap)

        log.info(f"Sending review to Ollama ({OLLAMA_MODEL})...")
        raw = ollama_chat(prompt, model=OLLAMA_MODEL, max_tokens=2500)

        if not raw:
            return {"status": "no_response"}

        # Extract JSON even if model adds preamble text
        json_match = re.search(r"\{.*\}", raw, re.DOTALL)
        if not json_match:
            log.warning("Agent response contained no JSON")
            return {"status": "parse_error", "raw": raw[:500]}

        try:
            result = json.loads(json_match.group())
        except json.JSONDecodeError as e:
            log.warning(f"JSON parse error: {e}")
            return {"status": "parse_error", "raw": raw[:500]}

        result["_meta"] = {
            "reviewed_at": datetime.utcnow().isoformat(),
            "model": OLLAMA_MODEL,
            "trades_reviewed": len(trades),
        }

        # Save to log
        Path(self.cfg.suggestion_log_path).parent.mkdir(parents=True, exist_ok=True)
        with open(self.cfg.suggestion_log_path, "a") as f:
            f.write(json.dumps(result, default=str) + "\n")

        self._print(result)
        return result

    def _print(self, r: dict):
        sep = "═"*55
        log.info(f"\n{sep}")
        log.info(f"  AI REVIEW  |  Grade: {r.get('grade','?')}")
        log.info(f"  {r.get('summary','')}")
        log.info(sep)
        for w in r.get("what_worked", []):
            log.info(f"  ✓ {w.get('observation','')}")
        for f in r.get("what_failed", []):
            log.info(f"  ✗ {f.get('observation','')} → {f.get('fix','')}")
        log.info("\n  PRIORITY ACTIONS:")
        for i,a in enumerate(r.get("priority_actions",[]),1):
            log.info(f"    {i}. {a}")
        log.info("\n  PARAMETER SUGGESTIONS:")
        for p in r.get("parameter_changes",[]):
            log.info(f"    {p.get('param')}: {p.get('current')} → "
                     f"{p.get('suggested')} [{p.get('confidence','?')}]")
        log.info(sep + "\n")
