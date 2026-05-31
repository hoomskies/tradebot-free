"""
bot/risk.py  —  Risk Management & Paper Trading Engine
=======================================================
Pure paper trading simulation — no broker account needed.
ATR-based dynamic SL/TP, trailing stop, circuit breakers.
All trades logged to logs/trades.jsonl.
"""
from __future__ import annotations
import json
import logging
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional
import numpy as np
import pandas as pd
from config import RISK_CFG, RiskConfig, AGENT_CFG

log = logging.getLogger(__name__)


@dataclass
class Position:
    symbol:       str
    direction:    str       # "long" | "short"
    entry_price:  float
    quantity:     float
    entry_time:   datetime
    sl:           float
    tp:           float
    peak_price:   float
    atr:          float
    trailing_sl:  Optional[float] = None
    exit_price:   Optional[float] = None
    exit_time:    Optional[datetime] = None
    exit_reason:  Optional[str] = None
    asset_class:  str = "unknown"
    signal_conf:  float = 0.0
    explanation:  str = ""

    @property
    def is_open(self): return self.exit_reason is None

    @property
    def pnl(self) -> float:
        if not self.exit_price: return 0.0
        mult = 1 if self.direction=="long" else -1
        return round(mult*(self.exit_price-self.entry_price)*self.quantity, 2)

    def to_dict(self):
        return {
            "symbol": self.symbol, "direction": self.direction,
            "entry_price": self.entry_price, "quantity": round(self.quantity,6),
            "entry_time": self.entry_time.isoformat(),
            "exit_price": self.exit_price, "exit_time": self.exit_time.isoformat() if self.exit_time else None,
            "exit_reason": self.exit_reason, "pnl": self.pnl,
            "sl": self.sl, "tp": self.tp, "atr": self.atr,
            "asset_class": self.asset_class, "signal_conf": self.signal_conf,
            "explanation": self.explanation[:400],
        }


@dataclass
class RiskManager:
    cfg: RiskConfig = field(default_factory=lambda: RISK_CFG)
    portfolio_value: float = 100_000.0
    daily_pnl:       float = 0.0
    peak_portfolio:  float = 100_000.0
    open_positions:  Dict[str, Position] = field(default_factory=dict)
    _halted:         bool = False

    @property
    def drawdown(self): return (self.peak_portfolio-self.portfolio_value)/self.peak_portfolio

    def can_enter(self) -> tuple[bool, str]:
        if self._halted:             return False, "Bot halted — max drawdown"
        if self.daily_pnl/self.portfolio_value < -self.cfg.max_daily_loss_pct:
            return False, "Daily loss limit reached"
        if len(self.open_positions) >= self.cfg.max_open_positions:
            return False, "Max open positions reached"
        if self.drawdown >= self.cfg.max_drawdown_pct:
            self._halted = True
            log.critical(f"MAX DRAWDOWN {self.drawdown:.2%} — HALTED")
            return False, "Max drawdown breached — halted"
        return True, "OK"

    def size_position(self, symbol, direction, price, atr, confidence) -> dict:
        kelly = min(confidence*self.cfg.max_position_pct*1.5, self.cfg.max_position_pct)
        capital = self.portfolio_value * kelly
        sl_dist = self.cfg.atr_sl_multiplier * atr
        tp_dist = self.cfg.atr_tp_multiplier * atr
        sl = price-sl_dist if direction=="long" else price+sl_dist
        tp = price+tp_dist if direction=="long" else price-tp_dist
        qty = round(capital/sl_dist, 8)
        return {"sl": sl, "tp": tp, "quantity": qty}

    def update_trail(self, pos: Position, price: float):
        if not self.cfg.trailing_enabled: return
        dist = self.cfg.trailing_atr_mult * pos.atr
        if pos.direction=="long":
            pos.peak_price = max(pos.peak_price, price)
            new = pos.peak_price - dist
            if pos.trailing_sl is None or new > pos.trailing_sl:
                pos.trailing_sl = new
        else:
            pos.peak_price = min(pos.peak_price, price)
            new = pos.peak_price + dist
            if pos.trailing_sl is None or new < pos.trailing_sl:
                pos.trailing_sl = new

    def check_exit(self, pos: Position, price: float, now: datetime,
                   opposite: bool=False, sentiment: float=0.0,
                   bar_count: int=0) -> Optional[str]:
        # TP
        if pos.direction=="long"  and price>=pos.tp: return "tp_hit"
        if pos.direction=="short" and price<=pos.tp: return "tp_hit"
        # SL (hard or trailing)
        active_sl = max(pos.sl, pos.trailing_sl or 0) if pos.direction=="long" \
                    else min(pos.sl, pos.trailing_sl or float("inf"))
        if pos.direction=="long"  and price<=active_sl:
            return "sl_hit" + ("_trailing" if pos.trailing_sl and active_sl==pos.trailing_sl else "")
        if pos.direction=="short" and price>=active_sl:
            return "sl_hit" + ("_trailing" if pos.trailing_sl and active_sl==pos.trailing_sl else "")
        # Opposite signal
        if opposite: return "opposite_signal"
        # Sentiment reversal
        if pos.direction=="long"  and sentiment < -self.cfg.sentiment_exit_flip:
            return "sentiment_reversal"
        if pos.direction=="short" and sentiment >  self.cfg.sentiment_exit_flip:
            return "sentiment_reversal"
        # Max hold
        if bar_count >= self.cfg.max_hold_bars: return f"max_hold_{bar_count}bars"
        return None

    def close_position(self, pos: Position, price: float,
                       reason: str, now: datetime) -> float:
        pos.exit_price  = price
        pos.exit_time   = now
        pos.exit_reason = reason
        pnl = pos.pnl
        self.daily_pnl       += pnl
        self.portfolio_value += pnl
        self.peak_portfolio   = max(self.peak_portfolio, self.portfolio_value)
        if pos.symbol in self.open_positions:
            del self.open_positions[pos.symbol]
        # Log to file
        Path(AGENT_CFG.trade_log_path).parent.mkdir(parents=True, exist_ok=True)
        with open(AGENT_CFG.trade_log_path, "a") as f:
            f.write(json.dumps(pos.to_dict()) + "\n")
        log.info(f"[{pos.symbol}] CLOSED {reason} @ {price:.4f}  PnL={pnl:+.2f}  "
                 f"Portfolio=${self.portfolio_value:,.2f}")
        return pnl

    def reset_daily(self):
        self.daily_pnl = 0.0
        log.info("Daily P&L reset")
