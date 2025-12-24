"""AlphaEdge V2 connectors package.

Exports V2 connector functions and provides backward-compatible aliases
expected by modules.analysis (legacy names).
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from .sec import get_company_tickers, lookup_cik_and_title, fetch_submissions
from .stooq import fetch_daily_history, fetch_price_snapshot
from .google_news_rss import fetch_google_news_headlines


# -------------------------
# Backward-compatible aliases for modules.analysis
# -------------------------

def ticker_to_cik(ticker: str, user_agent: str, cache_path: str = ".cache/sec_company_tickers.json", *args, **kwargs):
    cik10, _title, _sources, _errors = lookup_cik_and_title(ticker, user_agent=user_agent, cache_path=cache_path)
    return cik10


def get_price_snapshot(ticker_or_symbol: str, user_agent: str = "AlphaEdgeV2", *args, **kwargs):
    # Return (snapshot, sources, errors) to match connector style
    sym = (ticker_or_symbol or "").strip()
    if not sym:
        return None, [], [{"code": "EMPTY_SYMBOL", "message": "symbol/ticker required", "retryable": False}]
    if "." not in sym:
        sym = f"{sym.lower()}.us"
    else:
        sym = sym.lower()
    return fetch_price_snapshot(symbol=sym, user_agent=user_agent)


def fetch_company_submissions(cik_or_ticker: str, user_agent: str, *args, **kwargs):
    # Return (submissions_json, sources, errors)
    val = (cik_or_ticker or "").strip()
    if not val:
        return None, [], [{"code": "EMPTY_CIK", "message": "CIK or ticker required", "retryable": False}]

    if val.isdigit():
        cik10 = f"{int(val):010d}"
    else:
        cik10 = ticker_to_cik(val, user_agent=user_agent)
        if not cik10:
            return None, [], [{"code": "CIK_LOOKUP_FAILED", "message": f"Unable to map ticker {val} to CIK", "retryable": False}]

    return fetch_submissions(cik10, user_agent=user_agent)


def recent_filing_headlines(*args, **kwargs):
    # Back-compat stub: returns Google News RSS headlines for now
    # Return (headlines, sources, errors)
    query = kwargs.get("query") or kwargs.get("ticker") or (args[0] if args else "")
    if not query:
        query = "market"
    limit = int(kwargs.get("limit") or 10)
    ua = kwargs.get("user_agent") or "AlphaEdgeV2"
    return fetch_google_news_headlines(query=str(query), limit=limit, user_agent=ua)
