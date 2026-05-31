"""
main.py  —  TradeBot Free Edition
===================================
100% free. No paid APIs. Runs on Mac or Linux.
Paper trading simulation — no broker account needed.

Commands:
    python main.py                  # paper trade (recommended to start)
    python main.py --backtest 90    # backtest last 90 days
    python main.py --agent-only     # run AI review once, no trading
    python main.py --show-portfolio # print current portfolio state
    python main.py --log-level DEBUG
"""
from __future__ import annotations
import argparse
import json
import logging
import signal as _signal
import sys
import time
from datetime import datetime, date
from pathlib import Path
from typing import Dict, Optional

from config import (WATCHLIST, EXEC_TF, TIMEFRAMES, SIGNAL_CFG,
                    RISK_CFG, AGENT_CFG, STARTING_CAPITAL,
                    REDDIT_CLIENT_ID, REDDIT_CLIENT_SECRET,
                    REDDIT_USER_AGENT, NEWSAPI_KEY, LOG_LEVEL, LOG_FILE)
from bot.signals    import SignalEngine, SignalResult
from bot.risk       import RiskManager, Position
from bot.sentiment  import SentimentPipeline, SentimentResult
from data.fetcher   import fetch_ohlcv, fetch_current_price, calc_atr
from agent.review_agent import TradeReviewAgent


# ── Logging ───────────────────────────────────────────────────────────────

def setup_logging(level="INFO"):
    Path(LOG_FILE).parent.mkdir(parents=True, exist_ok=True)
    fmt = "%(asctime)s [%(levelname)s] %(message)s"
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format=fmt,
        handlers=[logging.StreamHandler(sys.stdout),
                  logging.FileHandler(LOG_FILE)],
    )
    for lib in ["urllib3","requests","yfinance","peewee"]:
        logging.getLogger(lib).setLevel(logging.WARNING)

log = logging.getLogger("main")


# ── Sentiment cache (refresh every 30 min for free APIs) ─────────────────

class SentimentCache:
    TTL = 1800  # 30 min — respectful of free API rate limits

    def __init__(self, pipe: SentimentPipeline):
        self._pipe  = pipe
        self._cache: Dict[str, tuple] = {}

    def get(self, symbol: str, keyword: str) -> SentimentResult:
        now = time.time()
        if symbol in self._cache:
            result, ts = self._cache[symbol]
            if now-ts < self.TTL:
                return result
        result = self._pipe.run(symbol, keyword)
        self._cache[symbol] = (result, now)
        return result


# ── Symbol keyword map ────────────────────────────────────────────────────

KEYWORDS = {
    "BTC-USD":  "Bitcoin BTC",
    "ETH-USD":  "Ethereum ETH",
    "SOL-USD":  "Solana SOL",
    "XIU.TO":   "TSX Canada stocks",
    "XIC.TO":   "TSX Canada index",
    "XEQT.TO":  "XEQT ETF Canada",
    "VFV.TO":   "VFV S&P 500 Canada",
    "ZEB.TO":   "Canadian banks stocks",
    "AAPL":     "Apple AAPL stock",
    "NVDA":     "NVIDIA NVDA semiconductor",
    "GLD":      "Gold GLD ETF",
}


# ── Main bot ──────────────────────────────────────────────────────────────

class TradingBot:
    SCAN_INTERVAL = 300   # 5 min between scans (respectful of free APIs)

    def __init__(self):
        self._running = False

        sent_cfg = {
            "reddit_client_id":     REDDIT_CLIENT_ID,
            "reddit_client_secret": REDDIT_CLIENT_SECRET,
            "reddit_user_agent":    REDDIT_USER_AGENT,
            "newsapi_key":          NEWSAPI_KEY,
        }
        self.risk    = RiskManager(portfolio_value=STARTING_CAPITAL,
                                   peak_portfolio=STARTING_CAPITAL)
        self.engine  = SignalEngine(SIGNAL_CFG)
        self.sent    = SentimentCache(SentimentPipeline(sent_cfg))
        self.agent   = TradeReviewAgent()

        self._last_review  = datetime.utcnow()
        self._last_daily   = date.today()
        self._bar_counts:  Dict[str, int] = {}

        log.info(f"TradingBot ready | symbols={len(WATCHLIST)} | "
                 f"capital=${STARTING_CAPITAL:,.0f}")

    def _fetch_tfs(self, symbol: str) -> Dict:
        data = {}
        for tf in TIMEFRAMES:
            data[tf] = fetch_ohlcv(symbol, tf, limit=200)
            time.sleep(0.3)   # be polite to free APIs
        return data

    def _try_entry(self, symbol: str, signal: SignalResult,
                   tf_data: Dict, asset_class: str):
        if symbol in self.risk.open_positions:
            return
        exec_tf = EXEC_TF.get(asset_class, "1d")
        df = tf_data.get(exec_tf)
        if df is None or len(df) < 30:
            return

        price = float(df["close"].iloc[-1])
        atr   = calc_atr(df, RISK_CFG.atr_period)
        ok, reason = self.risk.can_enter()
        if not ok:
            log.debug(f"[{symbol}] Entry blocked: {reason}")
            return

        sizing = self.risk.size_position(symbol, signal.direction, price, atr, signal.confidence)
        pos    = Position(
            symbol      = symbol,
            direction   = signal.direction,
            entry_price = price,
            quantity    = sizing["quantity"],
            entry_time  = datetime.utcnow(),
            sl          = sizing["sl"],
            tp          = sizing["tp"],
            peak_price  = price,
            atr         = atr,
            asset_class = asset_class,
            signal_conf = signal.confidence,
            explanation = signal.explanation[:400],
        )
        self.risk.open_positions[symbol] = pos
        self._bar_counts[symbol] = 0
        log.info(f"[{symbol}] OPENED {signal.direction.upper()} "
                 f"qty={sizing['quantity']:.4f} @ ${price:.4f} "
                 f"SL=${sizing['sl']:.4f} TP=${sizing['tp']:.4f} "
                 f"conf={signal.confidence:.2%}")

    def _try_exit(self, symbol: str, signal: Optional[SignalResult],
                  sentiment: SentimentResult, tf_data: Dict, asset_class: str):
        pos = self.risk.open_positions.get(symbol)
        if not pos:
            return
        exec_tf = EXEC_TF.get(asset_class, "1d")
        df = tf_data.get(exec_tf)
        if df is None:
            return

        price    = float(df["close"].iloc[-1])
        opposite = (signal is not None
                    and signal.direction != "flat"
                    and signal.direction != pos.direction
                    and signal.confidence >= SIGNAL_CFG.min_confidence)

        self.risk.update_trail(pos, price)
        self._bar_counts[symbol] = self._bar_counts.get(symbol, 0) + 1

        reason = self.risk.check_exit(
            pos=pos, price=price, now=datetime.utcnow(),
            opposite=opposite, sentiment=sentiment.blended_score,
            bar_count=self._bar_counts.get(symbol, 0),
        )
        if reason:
            pnl = self.risk.close_position(pos, price, reason, datetime.utcnow())
            self._bar_counts.pop(symbol, None)

    def _scan(self):
        log.debug(f"--- Scan | open={len(self.risk.open_positions)} "
                  f"portfolio=${self.risk.portfolio_value:,.2f} ---")

        for symbol, asset_class in WATCHLIST.items():
            try:
                keyword   = KEYWORDS.get(symbol, symbol.split("-")[0])
                sentiment = self.sent.get(symbol, keyword)
                tf_data   = self._fetch_tfs(symbol)
                exec_tf   = EXEC_TF.get(asset_class, "1d")

                signal = self.engine.evaluate(
                    symbol         = symbol,
                    timeframes     = tf_data,
                    exec_tf        = exec_tf,
                    sentiment_score= sentiment.blended_score,
                )

                self._try_exit(symbol, signal, sentiment, tf_data, asset_class)
                if signal.direction != "flat":
                    self._try_entry(symbol, signal, tf_data, asset_class)

            except Exception as e:
                log.error(f"Error on {symbol}: {e}", exc_info=True)

    def _maybe_agent(self):
        hours = (datetime.utcnow()-self._last_review).total_seconds()/3600
        if hours < AGENT_CFG.review_interval_hours:
            return
        log.info("Running AI agent review...")
        try:
            self.agent.run()
            self._last_review = datetime.utcnow()
        except Exception as e:
            log.error(f"Agent failed: {e}")

    def _daily_reset(self):
        if date.today() != self._last_daily:
            self.risk.reset_daily()
            self._last_daily = date.today()

    def print_portfolio(self):
        print(f"\n{'═'*50}")
        print(f"  PORTFOLIO  |  ${self.risk.portfolio_value:,.2f}")
        print(f"  Daily P&L  |  ${self.risk.daily_pnl:+,.2f}")
        print(f"  Drawdown   |  {self.risk.drawdown:.2%}")
        print(f"  Open positions: {len(self.risk.open_positions)}")
        for sym, pos in self.risk.open_positions.items():
            price = fetch_current_price(sym)
            mult  = 1 if pos.direction=="long" else -1
            unreal= mult*(price-pos.entry_price)*pos.quantity
            print(f"    {sym} {pos.direction.upper()} unreal={unreal:+.2f}")
        print(f"{'═'*50}\n")

    def _stop(self, *_):
        log.info("Shutdown signal — stopping...")
        self._running = False

    def start(self):
        _signal.signal(_signal.SIGINT,  self._stop)
        _signal.signal(_signal.SIGTERM, self._stop)
        self._running = True

        log.info("="*50)
        log.info("  TradeBot FREE — Paper Trading Mode")
        log.info(f"  Capital: ${STARTING_CAPITAL:,.0f} | Symbols: {len(WATCHLIST)}")
        log.info("  Press Ctrl+C to stop gracefully")
        log.info("="*50)

        while self._running:
            t0 = time.time()
            try:
                self._daily_reset()
                self._scan()
                self._maybe_agent()
                self.print_portfolio()
            except Exception as e:
                log.critical(f"Scan error: {e}", exc_info=True)
            sleep = max(0, self.SCAN_INTERVAL-(time.time()-t0))
            log.info(f"Next scan in {sleep:.0f}s")
            time.sleep(sleep)

        log.info("Bot stopped cleanly.")


# ── Backtest ──────────────────────────────────────────────────────────────

def run_backtest(days: int):
    log.info(f"Running {days}-day backtest...")
    engine = SignalEngine()
    results = []

    for symbol, asset_class in WATCHLIST.items():
        exec_tf = EXEC_TF.get(asset_class,"1d")
        df = fetch_ohlcv(symbol, exec_tf, limit=days+60)
        if df is None or len(df) < 60:
            log.warning(f"  {symbol}: not enough data")
            continue

        pnl=0.0; trades=0; wins=0
        for i in range(60, len(df)-10):
            window = df.iloc[:i]
            sig = engine.evaluate(symbol, {exec_tf:window}, exec_tf)
            if sig.direction=="flat": continue
            atr   = calc_atr(window)
            entry = float(window["close"].iloc[-1])
            tp = entry+atr*RISK_CFG.atr_tp_multiplier*(1 if sig.direction=="long" else -1)
            sl = entry-atr*RISK_CFG.atr_sl_multiplier*(1 if sig.direction=="long" else -1)
            future = df.iloc[i:i+15]
            hit_tp=hit_sl=False
            for _,bar in future.iterrows():
                if sig.direction=="long":
                    if bar["high"]>=tp: hit_tp=True; break
                    if bar["low"] <=sl: hit_sl=True; break
                else:
                    if bar["low"] <=tp: hit_tp=True; break
                    if bar["high"]>=sl: hit_sl=True; break
            trade_pnl = (RISK_CFG.atr_tp_multiplier if hit_tp
                         else -RISK_CFG.atr_sl_multiplier)*atr
            pnl+=trade_pnl; trades+=1
            if trade_pnl>0: wins+=1

        wr = wins/max(trades,1)
        log.info(f"  {symbol:<12} {trades:>4} trades  PnL={pnl:>+10.2f}  WinRate={wr:.1%}")
        results.append({"symbol":symbol,"trades":trades,"pnl":round(pnl,2),"win_rate":round(wr,3)})

    total = sum(r["pnl"] for r in results)
    log.info(f"\n  Total simulated PnL: ${total:+,.2f}")
    log.info(f"  Best: {max(results,key=lambda x:x['pnl'])['symbol'] if results else 'N/A'}")
    return results


# ── CLI ───────────────────────────────────────────────────────────────────

def main():
    p = argparse.ArgumentParser(description="TradeBot Free Edition")
    p.add_argument("--backtest",       type=int, metavar="DAYS")
    p.add_argument("--agent-only",     action="store_true")
    p.add_argument("--show-portfolio", action="store_true")
    p.add_argument("--log-level",      default=LOG_LEVEL,
                   choices=["DEBUG","INFO","WARNING","ERROR"])
    args = p.parse_args()
    setup_logging(args.log_level)

    if args.backtest:
        run_backtest(args.backtest)
    elif args.agent_only:
        result = TradeReviewAgent().run()
        print(json.dumps(result, indent=2, default=str))
    elif args.show_portfolio:
        bot = TradingBot()
        bot.print_portfolio()
    else:
        TradingBot().start()


if __name__ == "__main__":
    main()
