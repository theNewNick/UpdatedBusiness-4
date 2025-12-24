from __future__ import annotations

import csv
import io
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlencode

import requests

from .common import utcnow_iso, err

STOOQ_DOWNLOAD_BASE = "https://stooq.com/q/d/l/"


def fetch_daily_history(
    symbol: str,
    days: int = 14,
    user_agent: str = "AlphaEdgeV2",
) -> Tuple[Optional[List[Dict[str, Any]]], List[Dict[str, Any]], List[Dict[str, Any]]]:
    sym = symbol.lower()
    end = datetime.now(timezone.utc).date()
    start = end - timedelta(days=days)

    params = {
        "s": sym,
        "d1": start.strftime("%Y%m%d"),
        "d2": end.strftime("%Y%m%d"),
        "i": "d",
    }
    url = STOOQ_DOWNLOAD_BASE + "?" + urlencode(params)

    sources = [{
        "type": "market_data",
        "provider": "Stooq",
        "as_of_utc": utcnow_iso(),
        "url": url,
    }]
    errors: List[Dict[str, Any]] = []

    try:
        r = requests.get(url, headers={"User-Agent": user_agent}, timeout=20)
        r.raise_for_status()
        text = (r.text or "").strip()

        if not text or "Date,Open,High,Low,Close,Volume" not in text:
            errors.append(err("STOOQ_NO_DATA", f"No CSV data returned for symbol={symbol}.", False))
            return None, sources, errors

        reader = csv.DictReader(io.StringIO(text))
        rows: List[Dict[str, Any]] = []
        for row in reader:
            if not row.get("Date"):
                continue
            try:
                rows.append({
                    "date": row["Date"],
                    "open": float(row["Open"]),
                    "high": float(row["High"]),
                    "low": float(row["Low"]),
                    "close": float(row["Close"]),
                    "volume": int(float(row["Volume"])) if row.get("Volume") not in (None, "", "null") else None,
                })
            except Exception:
                continue

        rows.sort(key=lambda x: x["date"])
        if not rows:
            errors.append(err("STOOQ_PARSE_EMPTY", f"Parsed 0 rows for symbol={symbol}.", True))
            return None, sources, errors

        return rows, sources, errors

    except Exception as e:
        errors.append(err("STOOQ_FETCH_FAILED", f"Stooq fetch failed: {e}", True))
        return None, sources, errors


def build_price_snapshot_from_history(symbol: str, rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    last = rows[-1]
    prev = rows[-2] if len(rows) >= 2 else None

    last_close = last["close"]
    prev_close = prev["close"] if prev else None

    change = (last_close - prev_close) if prev_close is not None else None
    change_pct = (change / prev_close) if (change is not None and prev_close) else None

    return {
        "symbol": symbol.upper(),
        "as_of_date": last["date"],
        "close": last_close,
        "previous_close": prev_close,
        "change": change,
        "change_pct": change_pct,
        "currency": "USD",
    }


def fetch_price_snapshot(
    symbol: str,
    user_agent: str = "AlphaEdgeV2",
) -> Tuple[Optional[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]]]:
    rows, sources, errors = fetch_daily_history(symbol=symbol, days=14, user_agent=user_agent)
    if rows is None or len(rows) == 0:
        return None, sources, errors
    if len(rows) < 2:
        errors.append(err("STOOQ_INSUFFICIENT_ROWS", f"Need at least 2 rows to compute change for {symbol}.", True))
        return None, sources, errors

    return build_price_snapshot_from_history(symbol, rows), sources, errors
