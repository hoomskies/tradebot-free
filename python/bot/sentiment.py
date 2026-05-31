"""
bot/sentiment.py  —  Free Sentiment Pipeline
=============================================
100% free. No paid APIs.
  • VADER (local NLP — no internet needed)
  • Reddit PRAW (free app registration)
  • NewsAPI (optional free tier — 100 req/day)
  • Alternative.me Fear & Greed Index (free, no key)
"""
from __future__ import annotations
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import List, Optional
import requests

log = logging.getLogger(__name__)

# ── VADER (free local NLP, no model download needed) ──────────────────────
try:
    import nltk
    nltk.download("vader_lexicon", quiet=True)
    from nltk.sentiment.vader import SentimentIntensityAnalyzer
    _vader = SentimentIntensityAnalyzer()
    log.info("VADER sentiment loaded")
except Exception as e:
    _vader = None
    log.warning(f"VADER not available: {e}")


def _score(text: str) -> float:
    """Score text [-1, +1] using VADER."""
    if not _vader or not text:
        return 0.0
    return _vader.polarity_scores(str(text))["compound"]


def _avg(texts: List[str]) -> float:
    if not texts:
        return 0.0
    return sum(_score(t) for t in texts) / len(texts)


# ── Reddit (free — just needs free app registration) ──────────────────────

SUBREDDITS_CRYPTO  = ["CryptoCurrency","Bitcoin","ethfinance","SatoshiStreetBets"]
SUBREDDITS_STOCKS  = ["investing","stocks","CanadianInvestor","PersonalFinanceCanada"]
SUBREDDITS_GENERAL = ["wallstreetbets","ValueInvesting"]


def fetch_reddit(keyword: str, client_id: str, secret: str,
                 user_agent: str, limit: int = 40) -> List[str]:
    """
    Fetch Reddit posts for a keyword using PRAW (free).
    Register a free app at: reddit.com/prefs/apps
    """
    if not client_id or not secret:
        # Fallback: use Reddit JSON endpoint (no auth, slower rate limit)
        return fetch_reddit_public(keyword, limit)
    try:
        import praw
        reddit = praw.Reddit(
            client_id=client_id, client_secret=secret,
            user_agent=user_agent, check_for_async=False,
        )
        texts = []
        subs  = "+".join(SUBREDDITS_CRYPTO + SUBREDDITS_STOCKS + SUBREDDITS_GENERAL)
        for post in reddit.subreddit(subs).search(keyword, limit=limit, time_filter="day"):
            texts.append(post.title + " " + (post.selftext or "")[:300])
        log.debug(f"Reddit (PRAW): {len(texts)} posts for '{keyword}'")
        return texts
    except Exception as e:
        log.debug(f"PRAW failed ({e}), trying public endpoint")
        return fetch_reddit_public(keyword, limit)


def fetch_reddit_public(keyword: str, limit: int = 25) -> List[str]:
    """
    Reddit public JSON endpoint — no auth required, rate limited.
    """
    texts = []
    subs  = ["CryptoCurrency","investing","CanadianInvestor","Bitcoin","stocks"]
    for sub in subs[:3]:   # limit to 3 to respect rate limit
        try:
            r = requests.get(
                f"https://www.reddit.com/r/{sub}/search.json",
                params={"q": keyword, "sort": "new", "t": "day", "limit": limit//3},
                headers={"User-Agent": "TradeBotFree/1.0"},
                timeout=8,
            )
            for post in r.json().get("data", {}).get("children", []):
                d = post["data"]
                texts.append(d.get("title","") + " " + d.get("selftext","")[:200])
            time.sleep(1)   # Reddit asks for 1s between requests
        except Exception as e:
            log.debug(f"Reddit public {sub}: {e}")
    log.debug(f"Reddit public: {len(texts)} posts for '{keyword}'")
    return texts


# ── NewsAPI (free tier — optional, 100 req/day) ────────────────────────────

def fetch_newsapi(keyword: str, api_key: str, hours: int = 12) -> List[str]:
    if not api_key:
        return []
    try:
        since = (datetime.utcnow() - timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%S")
        r = requests.get(
            "https://newsapi.org/v2/everything",
            params={"q": keyword, "from": since, "sortBy": "publishedAt",
                    "language": "en", "pageSize": 20, "apiKey": api_key},
            timeout=8,
        )
        return [a["title"] + ". " + (a.get("description") or "")
                for a in r.json().get("articles", [])]
    except Exception as e:
        log.debug(f"NewsAPI: {e}")
        return []


# ── Free financial news via RSS (no key needed) ────────────────────────────

def fetch_free_news(keyword: str) -> List[str]:
    """
    Fetch news from free RSS feeds — no API key needed.
    Sources: Yahoo Finance RSS, CoinDesk RSS, BNN Bloomberg RSS.
    """
    feeds = [
        f"https://feeds.finance.yahoo.com/rss/2.0/headline?s={keyword}&region=CA&lang=en-CA",
        "https://www.coindesk.com/arc/outboundfeeds/rss/",
        "https://www.bnnbloomberg.ca/feed",
    ]
    texts = []
    for url in feeds:
        try:
            r = requests.get(url, timeout=8,
                             headers={"User-Agent": "TradeBotFree/1.0"})
            # Simple RSS title extraction without xml library
            import re
            titles = re.findall(r"<title><!\[CDATA\[(.*?)\]\]></title>", r.text)
            titles += re.findall(r"<title>(.*?)</title>", r.text)
            texts.extend([t for t in titles if keyword.lower().split("-")[0].lower() in t.lower()
                          or len(t) > 20][:10])
        except Exception:
            pass
    return texts[:30]


# ── Result dataclass ───────────────────────────────────────────────────────

@dataclass
class SentimentResult:
    symbol:        str
    blended_score: float   # [-1, +1]
    reddit_score:  float   = 0.0
    news_score:    float   = 0.0
    fear_greed:    float   = 0.0
    fear_greed_label: str  = "Neutral"
    source_count:  int     = 0
    timestamp:     datetime = field(default_factory=datetime.utcnow)

    @property
    def news_context(self) -> dict:
        return {"halt": False, "severity": 0, "direction": self.blended_score}


class SentimentPipeline:
    """
    Free sentiment aggregator. No paid APIs required.

    Usage:
        pipe    = SentimentPipeline(config)
        result  = pipe.run("BTC-USD", "Bitcoin")
    """
    WEIGHTS = {"reddit": 0.45, "news": 0.30, "fear_greed": 0.25}

    def __init__(self, cfg):
        self.client_id  = cfg.get("reddit_client_id", "")
        self.secret     = cfg.get("reddit_client_secret", "")
        self.user_agent = cfg.get("reddit_user_agent",
                                   "TradeBotFree/1.0")
        self.newsapi    = cfg.get("newsapi_key", "")

    def run(self, symbol: str, keyword: str) -> SentimentResult:
        from data.fetcher import fetch_fear_greed
        log.info(f"[{symbol}] Sentiment pipeline running for '{keyword}'")

        reddit_posts = fetch_reddit(keyword, self.client_id,
                                     self.secret, self.user_agent)
        news_texts   = (fetch_newsapi(keyword, self.newsapi)
                        or fetch_free_news(keyword))
        fg           = fetch_fear_greed()

        reddit_score = _avg(reddit_posts)
        news_score   = _avg(news_texts)
        fg_score     = fg["score"]   # already [-1,+1]

        blended = (
            reddit_score * self.WEIGHTS["reddit"] +
            news_score   * self.WEIGHTS["news"]   +
            fg_score     * self.WEIGHTS["fear_greed"]
        )

        log.info(f"[{symbol}] sentiment={blended:+.3f} "
                 f"(reddit={reddit_score:+.3f}, news={news_score:+.3f}, "
                 f"F&G={fg['value']}/{fg['label']})")

        return SentimentResult(
            symbol        = symbol,
            blended_score = round(blended, 4),
            reddit_score  = round(reddit_score, 4),
            news_score    = round(news_score, 4),
            fear_greed    = fg_score,
            fear_greed_label = fg["label"],
            source_count  = len(reddit_posts) + len(news_texts),
        )
