"""
bot/signals.py  —  Signal Engine (free version, no ML dependency)
===================================================================
5 signal components combined into a single confidence score:
  1. RSI + MACD crossover
  2. EMA/SMA crossover (9/21/50)
  3. Bollinger Band breakout
  4. Volume spike + price action
  5. Sentiment score (from free VADER pipeline)

Multi-timeframe: exec TF 60% + higher TF bias 40%.
"""
from __future__ import annotations
import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, Optional
import numpy as np
import pandas as pd
from config import SIGNAL_CFG, SignalConfig

log = logging.getLogger(__name__)


@dataclass
class ComponentScore:
    name: str
    raw:  float        # -1 to +1
    confidence: float  # 0-1
    weight: float
    detail: str = ""

    @property
    def weighted(self) -> float:
        return self.raw * self.confidence * self.weight


@dataclass
class SignalResult:
    symbol:      str
    timeframe:   str
    direction:   str   # "long" | "short" | "flat"
    confidence:  float
    components:  Dict[str, ComponentScore] = field(default_factory=dict)
    timestamp:   datetime = field(default_factory=datetime.utcnow)
    explanation: str = ""

    def to_dict(self):
        return {
            "symbol": self.symbol, "timeframe": self.timeframe,
            "direction": self.direction, "confidence": round(self.confidence, 4),
            "timestamp": self.timestamp.isoformat(), "explanation": self.explanation,
            "components": {k: {"raw": round(v.raw,3), "weighted": round(v.weighted,3),
                               "detail": v.detail}
                           for k, v in self.components.items()},
        }


# ── Indicators ────────────────────────────────────────────────────────────

def _rsi(close, p):
    d = close.diff(); g = d.clip(lower=0).ewm(alpha=1/p,adjust=False).mean()
    l = (-d.clip(upper=0)).ewm(alpha=1/p,adjust=False).mean()
    return 100 - 100/(1+g/l.replace(0,np.nan))

def _macd(close, f, s, sig):
    ml = close.ewm(span=f,adjust=False).mean() - close.ewm(span=s,adjust=False).mean()
    sl = ml.ewm(span=sig,adjust=False).mean(); return ml, sl, ml-sl

def _ema(close, span):
    return close.ewm(span=span,adjust=False).mean()

def _bb(close, p, std):
    mid=close.rolling(p).mean(); sg=close.rolling(p).std()
    return mid+std*sg, mid, mid-std*sg


# ── Individual scorers ────────────────────────────────────────────────────

def _score_rsi_macd(df, cfg):
    close = df["close"]
    rsi   = _rsi(close, cfg.rsi_period)
    _,_,hist = _macd(close, cfg.macd_fast, cfg.macd_slow, cfg.macd_signal)
    r,h,h1 = rsi.iloc[-1], hist.iloc[-1], hist.iloc[-2]
    rs = (cfg.rsi_oversold-r)/cfg.rsi_oversold if r<cfg.rsi_oversold \
         else -(r-cfg.rsi_overbought)/(100-cfg.rsi_overbought) if r>cfg.rsi_overbought else 0.0
    ms = np.sign(h)*min(abs(h)/(abs(h)+1e-9),1.0)
    cx = 0.3 if h>0 and h1<=0 else (-0.3 if h<0 and h1>=0 else 0)
    raw = np.clip(0.6*rs+0.4*ms+cx,-1,1)
    return ComponentScore("rsi_macd", raw, min(abs(rs)+abs(ms),1.0),
                          cfg.weights["rsi_macd"],
                          f"RSI={r:.1f} MACD_hist={h:.5f}")

def _score_ema(df, cfg):
    c = df["close"]
    f,m,s = _ema(c,cfg.ema_fast).iloc[-1],_ema(c,cfg.ema_mid).iloc[-1],_ema(c,cfg.ema_slow).iloc[-1]
    ef = _ema(c, cfg.ema_fast)
    slope = (ef.iloc[-1]-ef.iloc[-3])/ef.iloc[-3] if len(ef)>3 else 0
    if f>m>s:   raw=min(0.7+abs(slope)*50,1.0)
    elif f<m<s: raw=max(-0.7-abs(slope)*50,-1.0)
    elif f>m:   raw=0.3
    elif f<m:   raw=-0.3
    else:       raw=0.0
    return ComponentScore("ema_cross", np.clip(raw,-1,1),
                          0.9 if abs(raw)>0.6 else 0.55,
                          cfg.weights["ema_cross"],
                          f"EMA{cfg.ema_fast}={f:.4f} EMA{cfg.ema_mid}={m:.4f} EMA{cfg.ema_slow}={s:.4f}")

def _score_bb(df, cfg):
    c = df["close"]
    u,mid,l = _bb(c, cfg.bb_period, cfg.bb_std)
    bw = (u-l)/mid; bw_z=(bw.iloc[-1]-bw.rolling(50).mean().iloc[-1])/(bw.rolling(50).std().iloc[-1]+1e-9)
    p,pv = c.iloc[-1],c.iloc[-2]; ui,li,mi = u.iloc[-1],l.iloc[-1],mid.iloc[-1]
    if p>ui:      raw=0.7+min(0.3,(p-ui)/ui)
    elif p<li:    raw=-0.7-min(0.3,(li-p)/li)
    elif p>mi>pv: raw=0.35
    elif p<mi<pv: raw=-0.35
    else:         raw=0.0
    return ComponentScore("bb", np.clip(raw,-1,1), 0.8 if bw_z>0.5 else 0.45,
                          cfg.weights["bb"], f"Price={p:.4f} BB=[{li:.4f},{ui:.4f}]")

def _score_volume(df, cfg):
    c,v = df["close"],df["volume"]
    ratio = v.iloc[-1]/v.rolling(20).mean().iloc[-1]
    delta = (c.iloc[-1]-c.iloc[-2])/c.iloc[-2]
    spike = ratio>=cfg.vol_spike_factor
    raw   = np.clip(np.sign(delta)*min(ratio/cfg.vol_spike_factor,1.5),-1,1) if spike else 0.0
    return ComponentScore("volume", raw, min(ratio/cfg.vol_spike_factor,1.0) if spike else 0.2,
                          cfg.weights["volume"], f"VolRatio={ratio:.2f}x delta={delta*100:.2f}%")

def _score_sentiment(score, cfg):
    raw = np.clip(score,-1,1)
    return ComponentScore("sentiment", raw, min(abs(raw)*1.5,1.0),
                          cfg.weights["sentiment"], f"Sentiment={raw:+.3f}")


# ── Engine ────────────────────────────────────────────────────────────────

class SignalEngine:
    TF_W = {"1h":0.35,"4h":0.40,"1d":0.25}

    def __init__(self, cfg=SIGNAL_CFG):
        self.cfg = cfg

    def _score(self, df, sent):
        return {
            "rsi_macd": _score_rsi_macd(df, self.cfg),
            "ema_cross":_score_ema(df, self.cfg),
            "bb":       _score_bb(df, self.cfg),
            "volume":   _score_volume(df, self.cfg),
            "sentiment":_score_sentiment(sent, self.cfg),
        }

    def evaluate(self, symbol, timeframes, exec_tf, sentiment_score=0.0) -> SignalResult:
        avail = {tf:df for tf,df in timeframes.items() if df is not None and len(df)>50}
        if exec_tf not in avail:
            return SignalResult(symbol, exec_tf, "flat", 0.0,
                                explanation="Insufficient data")

        primary = self._score(avail[exec_tf], sentiment_score)

        # Multi-timeframe bias
        bias_raw = bias_w = 0.0
        for tf,df in avail.items():
            if tf==exec_tf: continue
            agg = sum(c.weighted for c in self._score(df, sentiment_score).values())
            w   = self.TF_W.get(tf,0.2)
            bias_raw+=agg*w; bias_w+=w
        bias = bias_raw/bias_w if bias_w else 0.0

        # Blend exec TF 60% + higher TF 40%
        for k,c in primary.items():
            blended = np.clip(c.raw*0.60+bias*0.40,-1,1)
            primary[k]=ComponentScore(c.name,blended,c.confidence,c.weight,
                                      c.detail+f" [MTF={bias:+.2f}]")

        raw_score  = np.clip(sum(c.weighted for c in primary.values()),-1,1)
        confidence = abs(raw_score)

        if   raw_score>0 and confidence>=self.cfg.min_confidence: direction="long"
        elif raw_score<0 and confidence>=self.cfg.min_confidence: direction="short"
        else:                                                      direction="flat"

        lines=[f"{symbol} | {direction.upper()} @ {confidence:.2%} | raw={raw_score:+.3f}"]
        for c in primary.values():
            arr="▲" if c.raw>0 else "▼" if c.raw<0 else "─"
            lines.append(f"  {arr} {c.name:<12} {c.raw:+.3f} → {c.weighted:+.3f} | {c.detail}")
        lines.append(f"  ═ TOTAL {raw_score:+.4f}")

        return SignalResult(symbol, exec_tf, direction, confidence,
                            primary, explanation="\n".join(lines))
