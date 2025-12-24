from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import Optional

import requests


STOOQ_DAILY_URL = "https://stooq.com/q/d/l/?i=d&s={symbol}"  # CSV


@dataclass
class PriceSnapshot:
    """Minimal price snapshot used across tiles."""

    symbol: str
    asof_date: Optional[str]
    close: Optional[float]
    pct_change_12mo: Optional[float]  # percent (e.g., +12.3)


def _parse_stooq_csv(text: str) -> list[tuple[dt.date, float]]:
    """Parse Stooq daily CSV and return list of (date, close)."""

    # Expected header: Date,Open,High,Low,Close,Volume
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if len(lines) < 2:
        return []

    out: list[tuple[dt.date, float]] = []
    for ln in lines[1:]:
        parts = ln.split(",")
        if len(parts) < 5:
            continue
        try:
            d = dt.date.fromisoformat(parts[0])
            close = float(parts[4])
        except Exception:
            continue
        out.append((d, close))

    out.sort(key=lambda x: x[0])
    return out


def get_price_snapshot(ticker: str, timeout_s: float = 10.0) -> PriceSnapshot:
    """Fetch an end-of-day price series and compute an approximate 12-month change.

    Notes:
      - Uses Stooq's free CSV endpoint (no API key).
      - Returns end-of-day closes (not realtime).
      - Fail-soft: returns None fields if data isn't available.
    """

    t = (ticker or "").strip().upper()
    if not t:
        return PriceSnapshot(symbol="", asof_date=None, close=None, pct_change_12mo=None)

    # Common Stooq convention for US tickers
    candidates = [
        f"{t.lower()}.us",
        t.lower(),
    ]

    series: list[tuple[dt.date, float]] = []
    used_symbol = candidates[0]

    for sym in candidates:
        url = STOOQ_DAILY_URL.format(symbol=sym)
        try:
            r = requests.get(url, timeout=timeout_s)
            if r.status_code != 200:
                continue
            s = _parse_stooq_csv(r.text)
            if s:
                series = s
                used_symbol = sym
                break
        except Exception:
            continue

    if not series:
        return PriceSnapshot(symbol=used_symbol, asof_date=None, close=None, pct_change_12mo=None)

    last_date, last_close = series[-1]

    # Find closest point >= ~365 days back (calendar approximation).
    target = last_date - dt.timedelta(days=365)
    prev_close: Optional[float] = None
    for d, c in series:
        if d >= target:
            prev_close = c
            break

    pct_change: Optional[float] = None
    if prev_close and prev_close != 0:
        pct_change = (last_close / prev_close - 1.0) * 100.0

    return PriceSnapshot(
        symbol=used_symbol,
        asof_date=last_date.isoformat(),
        close=float(last_close),
        pct_change_12mo=pct_change,
    )
