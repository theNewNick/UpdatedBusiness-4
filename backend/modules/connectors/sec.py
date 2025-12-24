from __future__ import annotations

import json
import os
import time
from typing import Any, Dict, Optional, Tuple, List

import requests

from .common import utcnow_iso, err

SEC_COMPANY_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SEC_SUBMISSIONS_URL_TMPL = "https://data.sec.gov/submissions/CIK{cik10}.json"


def _headers(user_agent: str) -> Dict[str, str]:
    # SEC asks automated tools to declare a User-Agent; include a contact email in real deployments.
    return {
        "User-Agent": user_agent,
        "Accept-Encoding": "gzip, deflate",
        "Accept": "application/json,text/plain,*/*",
    }


def _load_cached_json(cache_path: str, max_age_seconds: int) -> Optional[Any]:
    try:
        st = os.stat(cache_path)
    except FileNotFoundError:
        return None

    if (time.time() - st.st_mtime) > max_age_seconds:
        return None

    try:
        with open(cache_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def _write_json(cache_path: str, data: Any) -> None:
    os.makedirs(os.path.dirname(cache_path), exist_ok=True)
    tmp = cache_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f)
    os.replace(tmp, cache_path)


def get_company_tickers(
    user_agent: str,
    cache_path: str = ".cache/sec_company_tickers.json",
    max_age_seconds: int = 24 * 3600,
) -> Dict[str, Any]:
    cached = _load_cached_json(cache_path, max_age_seconds)
    if isinstance(cached, dict) and cached:
        return cached

    r = requests.get(SEC_COMPANY_TICKERS_URL, headers=_headers(user_agent), timeout=20)
    r.raise_for_status()
    data = r.json()

    if isinstance(data, dict):
        _write_json(cache_path, data)

    return data


def lookup_cik_and_title(
    ticker: str,
    user_agent: str,
    cache_path: str = ".cache/sec_company_tickers.json",
) -> Tuple[Optional[str], Optional[str], List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Returns (cik10, title, sources, errors)
    """
    sources = [{
        "type": "filing",
        "provider": "SEC",
        "as_of_utc": utcnow_iso(),
        "url": SEC_COMPANY_TICKERS_URL,
    }]
    errors: List[Dict[str, Any]] = []

    try:
        data = get_company_tickers(user_agent=user_agent, cache_path=cache_path)
        t = ticker.upper()

        for rec in data.values():
            if str(rec.get("ticker", "")).upper() == t:
                cik = rec.get("cik_str")
                title = rec.get("title")
                if cik is None:
                    break
                return f"{int(cik):010d}", title, sources, errors

        errors.append(err("SEC_TICKER_NOT_FOUND", f"Ticker {ticker} not found in SEC company_tickers.json.", False))
        return None, None, sources, errors

    except Exception as e:
        errors.append(err("SEC_LOOKUP_FAILED", f"SEC ticker lookup failed: {e}", True))
        return None, None, sources, errors


def fetch_submissions(
    cik10: str,
    user_agent: str,
) -> Tuple[Optional[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]]]:
    url = SEC_SUBMISSIONS_URL_TMPL.format(cik10=cik10)
    sources = [{
        "type": "filing",
        "provider": "SEC",
        "as_of_utc": utcnow_iso(),
        "url": url,
    }]
    errors: List[Dict[str, Any]] = []

    try:
        r = requests.get(url, headers=_headers(user_agent), timeout=20)
        r.raise_for_status()
        return r.json(), sources, errors
    except Exception as e:
        errors.append(err("SEC_SUBMISSIONS_FAILED", f"SEC submissions fetch failed: {e}", True))
        return None, sources, errors
# -------------------------
# SEC XBRL Company Facts
# -------------------------
SEC_COMPANYFACTS_URL_TMPL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik10}.json"


def fetch_company_facts(
    cik10: str,
    user_agent: str,
    cache_path: str = "",
    max_age_seconds: int = 6 * 3600,
):
    """Fetch SEC XBRL companyfacts JSON for a company (by CIK10).

    Returns: (data_json_or_none, sources, errors)
    """
    sources = [{
        "type": "filing",
        "provider": "SEC",
        "as_of_utc": utcnow_iso(),
        "url": SEC_COMPANYFACTS_URL_TMPL.format(cik10=cik10),
    }]
    errors = []

    if not cache_path:
        cache_path = f".cache/sec_companyfacts_{cik10}.json"

    cached = _load_cached_json(cache_path, max_age_seconds=max_age_seconds)
    if cached is not None:
        return cached, sources, errors

    url = SEC_COMPANYFACTS_URL_TMPL.format(cik10=cik10)
    try:
        r = requests.get(url, headers=_headers(user_agent), timeout=20)
        r.raise_for_status()
        data = r.json()
        _write_json(cache_path, data)
        return data, sources, errors
    except Exception as e:
        errors.append(err("SEC_COMPANYFACTS_FAILED", f"SEC companyfacts fetch failed: {e}", True))
        return None, sources, errors
