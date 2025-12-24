from __future__ import annotations

import re

from math import sqrt
from typing import Any, Dict, List, Optional, Tuple

from modules.connectors.common import utcnow_iso, err as mkerr
from modules.connectors.sec import lookup_cik_and_title, fetch_submissions, fetch_company_facts
from modules.connectors.stooq import fetch_price_snapshot, fetch_daily_history
from modules.connectors.google_news_rss import fetch_google_news_headlines


def build_company_info_tile(
    ticker: str,
    sec_user_agent: str,
    market_user_agent: str = "AlphaEdgeV2",
) -> Tuple[str, Dict[str, Any], List[Dict[str, Any]], List[Dict[str, Any]], Optional[str]]:
    """Returns: (status, tile_payload, sources, errors, company_name_for_news)"""
    sources: List[Dict[str, Any]] = []
    errors: List[Dict[str, Any]] = []

    cik10, title, sec_sources, sec_errors = lookup_cik_and_title(ticker, user_agent=sec_user_agent)
    sources.extend(sec_sources)
    errors.extend(sec_errors)

    exchanges: List[str] = []
    sic: Optional[str] = None
    sic_description: Optional[str] = None
    fiscal_year_end: Optional[str] = None
    state_of_incorporation: Optional[str] = None

    if cik10:
        sub, sub_sources, sub_errors = fetch_submissions(cik10, user_agent=sec_user_agent)
        sources.extend(sub_sources)
        errors.extend(sub_errors)
        if isinstance(sub, dict):
            exchanges = sub.get("exchanges") or []
            sic = sub.get("sic")
            sic_description = sub.get("sicDescription")
            fiscal_year_end = sub.get("fiscalYearEnd")
            state_of_incorporation = sub.get("stateOfIncorporation")

    symbol = f"{ticker.lower()}.us"
    price, price_sources, price_errors = fetch_price_snapshot(symbol=symbol, user_agent=market_user_agent)
    sources.extend(price_sources)
    errors.extend(price_errors)

    tile: Dict[str, Any] = {
        "overview": {
            "ticker": ticker,
            "name": title,
            "cik": cik10,
            "exchanges": exchanges,
            "sic": sic,
            "sic_description": sic_description,
            "fiscal_year_end": fiscal_year_end,
            "state_of_incorporation": state_of_incorporation,
        },
        "price": price,
    }

    has_any_value = bool(title) or bool(price)
    status = "ready" if has_any_value else "failed"

    company_name_for_news = title or None
    return status, tile, sources, errors, company_name_for_news


def build_news_headlines(
    ticker: str,
    company_name: Optional[str] = None,
    limit: int = 12,
    user_agent: str = "AlphaEdgeV2",
):
    if company_name:
        q = f"{company_name} ({ticker}) stock"
    else:
        q = f"{ticker} stock"
    return fetch_google_news_headlines(query=q, limit=limit, user_agent=user_agent)


def build_company_report_tile(
    ticker: str,
    company_name: Optional[str],
    cik10: Optional[str],
    sec_user_agent: str,
    headlines: Optional[List[Dict[str, Any]]] = None,
    news_sources: Optional[List[Dict[str, Any]]] = None,
    filings_limit: int = 15,
) -> Tuple[str, Dict[str, Any], List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Company report grounded in SEC submissions metadata + news headlines.

    Returns: (status, tile_payload, sources, errors)
    """
    sources: List[Dict[str, Any]] = []
    errors: List[Dict[str, Any]] = []

    name = company_name

    # If we don't already have a CIK (we usually do from company_info), lookup.
    if not cik10:
        cik10_lookup, title, s_sources, s_errors = lookup_cik_and_title(ticker, user_agent=sec_user_agent)
        sources.extend(s_sources)
        errors.extend(s_errors)
        cik10 = cik10_lookup
        if not name:
            name = title

    submissions: Optional[Dict[str, Any]] = None
    if cik10:
        sub, sub_sources, sub_errors = fetch_submissions(cik10, user_agent=sec_user_agent)
        sources.extend(sub_sources)
        errors.extend(sub_errors)
        if isinstance(sub, dict):
            submissions = sub
            if not name:
                name = submissions.get("name") or name

    # Extract recent filings metadata from SEC submissions JSON
    recent_filings: List[Dict[str, Any]] = []
    latest_10k = None
    latest_10q = None
    latest_8k = None
    latest_def14a = None

    if submissions:
        recent = ((submissions.get("filings") or {}).get("recent") or {})
        forms = recent.get("form") or []
        filing_dates = recent.get("filingDate") or []
        report_dates = recent.get("reportDate") or []
        accession_numbers = recent.get("accessionNumber") or []
        primary_docs = recent.get("primaryDocument") or []
        doc_descs = recent.get("primaryDocDescription") or []

        n = min(len(forms), len(filing_dates), len(accession_numbers))
        for i in range(n):
            form = forms[i]
            filing_date = filing_dates[i]
            accession = accession_numbers[i]
            report_date = report_dates[i] if i < len(report_dates) else None
            primary_doc = primary_docs[i] if i < len(primary_docs) else None
            desc = doc_descs[i] if i < len(doc_descs) else None

            filing_index_url = None
            primary_doc_url = None
            try:
                cik_int = int(cik10)
                acc_no_dash = accession.replace("-", "")
                base = f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{acc_no_dash}/"
                filing_index_url = base + f"{accession}-index.html"
                if primary_doc:
                    primary_doc_url = base + primary_doc
            except Exception:
                pass

            item = {
                "form": form,
                "filing_date": filing_date,
                "report_date": report_date or None,
                "accession_number": accession,
                "description": desc or None,
                "filing_index_url": filing_index_url,
                "primary_document": primary_doc or None,
                "primary_doc_url": primary_doc_url,
            }
            recent_filings.append(item)

            if form == "10-K" and latest_10k is None:
                latest_10k = item
            elif form == "10-Q" and latest_10q is None:
                latest_10q = item
            elif form == "8-K" and latest_8k is None:
                latest_8k = item
            elif form == "DEF 14A" and latest_def14a is None:
                latest_def14a = item

            if len(recent_filings) >= filings_limit:
                break

    # Include news headlines (already fetched in app.py)
    top_headlines: List[Dict[str, Any]] = []
    if headlines:
        for h in headlines[:5]:
            top_headlines.append({
                "title": h.get("title"),
                "source": h.get("source"),
                "published_at_utc": h.get("published_at_utc"),
                "url": h.get("url"),
            })

    if news_sources:
        sources.extend(news_sources)

    key_facts: Dict[str, Any] = {}
    if submissions:
        key_facts = {
            "entity_type": submissions.get("entityType"),
            "sic": submissions.get("sic"),
            "sic_description": submissions.get("sicDescription"),
            "fiscal_year_end": submissions.get("fiscalYearEnd"),
            "exchanges": submissions.get("exchanges") or [],
            "state_of_incorporation": submissions.get("stateOfIncorporation"),
        }

    tile: Dict[str, Any] = {
        "generated_at_utc": utcnow_iso(),
        "ticker": ticker,
        "company_name": name,
        "key_facts": key_facts,
        "sec": {
            "cik": cik10,
            "latest_10k": latest_10k,
            "latest_10q": latest_10q,
            "latest_8k": latest_8k,
            "latest_def14a": latest_def14a,
            "recent_filings": recent_filings,
        },
        "news": {
            "top_headlines": top_headlines,
        },
        "notes": [
            "Prototype company_report: derived from SEC submissions metadata + a news RSS feed.",
            "Verify details in primary filings and authoritative sources.",
        ],
    }

    status = "ready" if (recent_filings or top_headlines) else "failed"
    if status == "failed":
        errors.append(mkerr("NO_DATA", "No SEC filings or news headlines available to build company_report.", True))

    return status, tile, sources, errors


def _mean(xs: List[float]) -> Optional[float]:
    return (sum(xs) / len(xs)) if xs else None


def _std_pop(xs: List[float]) -> Optional[float]:
    if not xs:
        return None
    m = _mean(xs)
    if m is None:
        return None
    var = sum((x - m) ** 2 for x in xs) / len(xs)
    return sqrt(var)


def _pct_change(new: Optional[float], old: Optional[float]) -> Optional[float]:
    if new is None or old is None or old == 0:
        return None
    return (new - old) / old


def build_data_visualizations_tile(
    ticker: str,
    market_user_agent: str = "AlphaEdgeV2",
    lookback_calendar_days: int = 420,
) -> Tuple[str, Dict[str, Any], List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Data visualizations tile from price history (Stooq).

    Returns: (status, tile_payload, sources, errors)
    """
    sources: List[Dict[str, Any]] = []
    errors: List[Dict[str, Any]] = []

    symbol = f"{ticker.lower()}.us"
    rows, s_sources, s_errors = fetch_daily_history(
        symbol=symbol,
        days=lookback_calendar_days,
        user_agent=market_user_agent,
    )
    sources.extend(s_sources)
    errors.extend(s_errors)

    if not rows or len(rows) < 2:
        errors.append(mkerr("NO_PRICE_HISTORY", f"Insufficient price history for {ticker}.", True))
        tile = {
            "generated_at_utc": utcnow_iso(),
            "ticker": ticker,
            "symbol": symbol.upper(),
            "series": {},
            "summary": {},
            "notes": [
                "Prototype data_visualizations: requires historical prices.",
            ],
        }
        return "failed", tile, sources, errors

    # Ensure we only keep numeric rows
    clean_rows = [r for r in rows if isinstance(r.get("close"), (int, float)) and r.get("date")]
    if len(clean_rows) < 2:
        errors.append(mkerr("NO_CLEAN_ROWS", f"Unable to parse usable OHLC rows for {ticker}.", True))
        tile = {
            "generated_at_utc": utcnow_iso(),
            "ticker": ticker,
            "symbol": symbol.upper(),
            "series": {},
            "summary": {},
            "notes": [
                "Prototype data_visualizations: requires parsable price history.",
            ],
        }
        return "failed", tile, sources, errors

    closes = [float(r["close"]) for r in clean_rows]
    last = clean_rows[-1]
    prev = clean_rows[-2]

    last_close = float(last["close"])
    prev_close = float(prev["close"])

    change = last_close - prev_close
    change_pct = _pct_change(last_close, prev_close)

    def last_n_points(n: int) -> List[Dict[str, Any]]:
        tail = clean_rows[-n:] if len(clean_rows) >= n else clean_rows[:]
        return [{
            "date": r["date"],
            "open": r.get("open"),
            "high": r.get("high"),
            "low": r.get("low"),
            "close": r.get("close"),
            "volume": r.get("volume"),
        } for r in tail]

    # Approx trading-day windows
    win_1m = 22
    win_6m = 126
    win_1y = 252

    # Returns using trading-day approximations
    def ret_from_idx_back(idx_back: int) -> Optional[float]:
        # idx_back=1 means 1 trading day back (prev close)
        if len(closes) < (idx_back + 1):
            return None
        old = closes[-(idx_back + 1)]
        return _pct_change(last_close, old)

    returns = {
        "r1d": ret_from_idx_back(1),
        "r5d": ret_from_idx_back(5),
        "r1m": ret_from_idx_back(win_1m),
        "r6m": ret_from_idx_back(win_6m),
        "r1y": ret_from_idx_back(win_1y),
    }

    # Moving averages
    def ma(n: int) -> Optional[float]:
        if len(closes) < n:
            return None
        return sum(closes[-n:]) / n

    moving_averages = {
        "ma20": ma(20),
        "ma50": ma(50),
        "ma200": ma(200),
    }

    # Volatility proxy: population stddev of last 20 daily returns
    daily_rets: List[float] = []
    for i in range(1, len(closes)):
        prevc = closes[i - 1]
        curc = closes[i]
        if prevc != 0:
            daily_rets.append((curc / prevc) - 1.0)

    vol_20 = _std_pop(daily_rets[-20:]) if len(daily_rets) >= 2 else None

    # 52w range from last ~252 trading days if available
    closes_1y = closes[-win_1y:] if len(closes) >= win_1y else closes
    range_52w = {
        "low": min(closes_1y) if closes_1y else None,
        "high": max(closes_1y) if closes_1y else None,
    }

    tile: Dict[str, Any] = {
        "generated_at_utc": utcnow_iso(),
        "ticker": ticker,
        "symbol": symbol.upper(),
        "as_of_date": last.get("date"),
        "series": {
            "1m": last_n_points(win_1m),
            "6m": last_n_points(win_6m),
            "1y": last_n_points(win_1y),
        },
        "summary": {
            "last_close": last_close,
            "previous_close": prev_close,
            "change": change,
            "change_pct": change_pct,
            "returns": returns,
            "moving_averages": moving_averages,
            "range_52w": range_52w,
            "volatility": {
                "daily_std_20d": vol_20,
            },
        },
        "notes": [
            "Prototype data_visualizations: derived from Stooq daily OHLCV history.",
            "Trading windows use approximations (22d≈1m, 126d≈6m, 252d≈1y).",
        ],
    }

    return "ready", tile, sources, errors

# -------------------------
# Step 4.5 — Financial analysis (deterministic) + Scenario analysis
# -------------------------

def _pick_latest_annual(facts_json: dict, tag_names: list, prefer_unit: Optional[str] = None):
    """Return (latest_item, prev_item, unit_key) for given us-gaap tag candidates."""
    facts = (facts_json or {}).get("facts") or {}
    usgaap = facts.get("us-gaap") or {}

    for tag in tag_names:
        node = usgaap.get(tag)
        if not isinstance(node, dict):
            continue
        units = (node.get("units") or {})
        if not isinstance(units, dict) or not units:
            continue

        unit_key = None
        if prefer_unit and prefer_unit in units:
            unit_key = prefer_unit
        else:
            # prefer USD if available, else first unit key
            unit_key = "USD" if "USD" in units else next(iter(units.keys()))

        items = units.get(unit_key) or []
        clean = []
        for it in items:
            if not isinstance(it, dict):
                continue
            if it.get("val") is None:
                continue
            end = it.get("end")
            fp = it.get("fp")
            form = it.get("form")
            # annual facts: fp FY and usually 10-K / 20-F / 40-F
            if not end:
                continue
            if fp != "FY":
                continue
            if form not in ("10-K", "20-F", "40-F"):
                continue
            clean.append(it)

        if len(clean) >= 1:
            clean.sort(key=lambda x: x.get("end") or "")
            latest = clean[-1]
            prev = clean[-2] if len(clean) >= 2 else None
            return latest, prev, unit_key

    return None, None, None


def _to_float(x):
    try:
        return float(x)
    except Exception:
        return None


def _clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def _pct(new: Optional[float], old: Optional[float]) -> Optional[float]:
    if new is None or old is None or old == 0:
        return None
    return (new - old) / old


def _dcf_5y(fcf0: float, g: float, r: float, tg: float, years: int = 5) -> Optional[float]:
    """Simple 5y DCF with terminal value. Returns PV of cash flows (an equity-value proxy)."""
    if years <= 0:
        return None
    if r <= tg:
        return None
    pv = 0.0
    for t in range(1, years + 1):
        fcf_t = fcf0 * ((1.0 + g) ** t)
        pv += fcf_t / ((1.0 + r) ** t)
    fcf_n = fcf0 * ((1.0 + g) ** years)
    tv = (fcf_n * (1.0 + tg)) / (r - tg)
    pv += tv / ((1.0 + r) ** years)
    return pv


def build_financial_analysis_tile(
    ticker: str,
    cik10: Optional[str],
    price_snapshot: Optional[dict],
    sec_user_agent: str,
    market_user_agent: str = "AlphaEdgeV2",
) -> tuple[str, dict, List[dict], List[dict]]:
    """Deterministic financial analysis from SEC companyfacts + simple DCF.

    Returns: (status, tile_payload, sources, errors)
    """
    sources: List[dict] = []
    errors: List[dict] = []

    # Ensure CIK
    if not cik10:
        cik10_lookup, _title, s_sources, s_errors = lookup_cik_and_title(ticker, user_agent=sec_user_agent)
        sources.extend(s_sources)
        errors.extend(s_errors)
        cik10 = cik10_lookup

    if not cik10:
        errors.append(mkerr("NO_CIK", f"Unable to map {ticker} to CIK.", True))
        return "failed", {
            "generated_at_utc": utcnow_iso(),
            "ticker": ticker,
            "inputs": {},
            "metrics": {},
            "valuation": {},
            "notes": ["No CIK available; cannot fetch SEC companyfacts."],
        }, sources, errors

    facts_json, f_sources, f_errors = fetch_company_facts(cik10, user_agent=sec_user_agent)
    sources.extend(f_sources)
    errors.extend(f_errors)

    if not isinstance(facts_json, dict):
        errors.append(mkerr("NO_COMPANYFACTS", "SEC companyfacts unavailable.", True))
        return "failed", {
            "generated_at_utc": utcnow_iso(),
            "ticker": ticker,
            "cik": cik10,
            "inputs": {},
            "metrics": {},
            "valuation": {},
            "notes": ["SEC companyfacts unavailable."],
        }, sources, errors

    # Pull key facts (annual)
    rev_latest, rev_prev, _ = _pick_latest_annual(facts_json, ["Revenues", "SalesRevenueNet"])
    ni_latest, ni_prev, _ = _pick_latest_annual(facts_json, ["NetIncomeLoss", "ProfitLoss"])
    cfo_latest, cfo_prev, _ = _pick_latest_annual(
        facts_json,
        ["NetCashProvidedByUsedInOperatingActivities", "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations"],
    )
    capex_latest, capex_prev, _ = _pick_latest_annual(
        facts_json,
        ["PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets"],
    )
    sh_latest, _sh_prev, _ = _pick_latest_annual(
        facts_json,
        ["CommonStockSharesOutstanding", "EntityCommonStockSharesOutstanding"],
        prefer_unit="shares",
    )

    revenue = _to_float((rev_latest or {}).get("val"))
    revenue_prev = _to_float((rev_prev or {}).get("val"))
    net_income = _to_float((ni_latest or {}).get("val"))
    net_income_prev = _to_float((ni_prev or {}).get("val"))
    cfo = _to_float((cfo_latest or {}).get("val"))
    capex_raw = _to_float((capex_latest or {}).get("val"))
    shares = _to_float((sh_latest or {}).get("val"))

    # Capex in SEC facts can be negative (cash outflow); treat as positive outflow
    capex_outflow = abs(capex_raw) if capex_raw is not None else None
    fcf = (cfo - capex_outflow) if (cfo is not None and capex_outflow is not None) else None

    rev_growth = _pct(revenue, revenue_prev)
    ni_growth = _pct(net_income, net_income_prev)

    ni_margin = (net_income / revenue) if (net_income is not None and revenue not in (None, 0)) else None
    fcf_margin = (fcf / revenue) if (fcf is not None and revenue not in (None, 0)) else None

    # Price snapshot (optional; if missing, we still compute intrinsic)
    price = None
    if isinstance(price_snapshot, dict):
        price = _to_float(price_snapshot.get("close"))

    # DCF assumptions (deterministic, transparent)
    base_g = 0.06
    if isinstance(rev_growth, float):
        base_g = _clamp(rev_growth, -0.02, 0.15)
    discount_rate = 0.10
    terminal_growth = 0.025

    # Use FCF if available, else fallback to CFO, else fallback to net income
    fcf0 = fcf if fcf is not None else (cfo if cfo is not None else net_income)

    valuation = {}
    if isinstance(fcf0, float) and fcf0 is not None:
        pv = _dcf_5y(fcf0, base_g, discount_rate, terminal_growth, years=5)
        intrinsic_per_share = (pv / shares) if (pv is not None and shares not in (None, 0)) else None
        upside = _pct(intrinsic_per_share, price) if (intrinsic_per_share is not None and price is not None) else None

        valuation = {
            "method": "simple_dcf_5y",
            "assumptions": {
                "fcf0_source": "fcf" if fcf is not None else ("cfo" if cfo is not None else "net_income"),
                "fcf_growth_5y": base_g,
                "discount_rate": discount_rate,
                "terminal_growth": terminal_growth,
                "years": 5,
            },
            "results": {
                "present_value_total": pv,
                "shares_outstanding": shares,
                "intrinsic_per_share": intrinsic_per_share,
                "current_price": price,
                "upside_pct": upside,
            },
        }
    else:
        errors.append(mkerr("NO_FCF0", "Unable to derive FCF/CFO/NetIncome for DCF input.", True))

    tile = {
        "generated_at_utc": utcnow_iso(),
        "ticker": ticker,
        "cik": cik10,
        "inputs": {
            "revenue_latest": revenue,
            "revenue_prev": revenue_prev,
            "net_income_latest": net_income,
            "net_income_prev": net_income_prev,
            "cfo_latest": cfo,
            "capex_latest_outflow": capex_outflow,
            "fcf_latest": fcf,
            "shares_outstanding": shares,
            "price_close": price,
            "period_end": (rev_latest or {}).get("end") or (ni_latest or {}).get("end") or (cfo_latest or {}).get("end"),
        },
        "metrics": {
            "revenue_growth_yoy": rev_growth,
            "net_income_growth_yoy": ni_growth,
            "net_income_margin": ni_margin,
            "fcf_margin": fcf_margin,
        },
        "valuation": valuation,
        "notes": [
            "Prototype financial_analysis: deterministic math from SEC XBRL companyfacts.",
            "DCF is a simplified model (no net debt / cash adjustments yet).",
            "Not investment advice; validate figures in primary filings.",
        ],
    }

    status = "ready" if (revenue is not None or net_income is not None or fcf0 is not None) else "failed"
    return status, tile, sources, errors


def build_scenario_analysis_tile(
    ticker: str,
    financial_tile: dict,
) -> tuple[str, dict, List[dict], List[dict]]:
    """Scenario analysis derived from financial_analysis base assumptions (no new data calls)."""
    sources = [{
        "type": "model",
        "provider": "internal",
        "as_of_utc": utcnow_iso(),
    }]
    errors: List[dict] = []

    valuation = (financial_tile or {}).get("valuation") or {}
    assumptions = (valuation.get("assumptions") or {})
    results = (valuation.get("results") or {})
    inputs = (financial_tile or {}).get("inputs") or {}

    fcf0_source = assumptions.get("fcf0_source")
    g_base = assumptions.get("fcf_growth_5y")
    r_base = assumptions.get("discount_rate")
    tg = assumptions.get("terminal_growth")
    years = int(assumptions.get("years") or 5)

    # Reconstruct fcf0 from inputs based on chosen source
    fcf0 = None
    if fcf0_source == "fcf":
        fcf0 = inputs.get("fcf_latest")
    elif fcf0_source == "cfo":
        fcf0 = inputs.get("cfo_latest")
    elif fcf0_source == "net_income":
        fcf0 = inputs.get("net_income_latest")

    fcf0 = _to_float(fcf0)
    shares = _to_float(results.get("shares_outstanding") or inputs.get("shares_outstanding"))
    price = _to_float(results.get("current_price") or inputs.get("price_close"))

    if fcf0 is None or g_base is None or r_base is None or tg is None:
        errors.append(mkerr("MISSING_BASE", "Base DCF inputs missing; run financial_analysis first.", True))
        return "failed", {
            "generated_at_utc": utcnow_iso(),
            "ticker": ticker,
            "scenarios": {},
            "notes": ["Scenario analysis requires financial_analysis valuation inputs."],
        }, sources, errors

    # Scenario knobs
    g_base = float(g_base)
    r_base = float(r_base)
    tg = float(tg)

    scenarios = {
        "bear": {"g": _clamp(g_base - 0.03, -0.05, 0.15), "r": _clamp(r_base + 0.02, 0.06, 0.16), "tg": _clamp(tg - 0.005, 0.00, 0.04)},
        "base": {"g": _clamp(g_base, -0.05, 0.15), "r": _clamp(r_base, 0.06, 0.16), "tg": _clamp(tg, 0.00, 0.04)},
        "bull": {"g": _clamp(g_base + 0.03, -0.05, 0.20), "r": _clamp(r_base - 0.01, 0.06, 0.16), "tg": _clamp(tg + 0.005, 0.00, 0.04)},
    }

    out = {}
    for name, a in scenarios.items():
        pv = _dcf_5y(fcf0, a["g"], a["r"], a["tg"], years=years)
        ips = (pv / shares) if (pv is not None and shares not in (None, 0)) else None
        upside = _pct(ips, price) if (ips is not None and price is not None) else None
        out[name] = {
            "assumptions": a,
            "results": {
                "present_value_total": pv,
                "intrinsic_per_share": ips,
                "current_price": price,
                "upside_pct": upside,
            },
        }

    tile = {
        "generated_at_utc": utcnow_iso(),
        "ticker": ticker,
        "scenarios": out,
        "notes": [
            "Prototype scenario_analysis: deterministic scenarios around the base DCF assumptions.",
            "Not investment advice; validate in primary filings.",
        ],
    }

    return "ready", tile, sources, errors
# -------------------------
# Step 4.6 — Sentiment analysis (deterministic, fail-soft)
# -------------------------

_POS_WORDS = {
    "beat","beats","beating","strong","strength","bull","bullish","surge","surges","surging",
    "up","upside","growth","growing","expand","expands","expanding","record","records",
    "profit","profits","profitable","win","wins","winning","raise","raises","raised",
    "upgrade","upgraded","upgrades","outperform","buy","positive","optimistic",
    "improve","improves","improved","improving","momentum","rally","rallies",
    "partnership","partnerships","launch","launches","launched","innovation","innovative",
}

_NEG_WORDS = {
    "miss","misses","missed","weak","weakness","bear","bearish","drop","drops","dropped",
    "down","downside","decline","declines","declined","fall","falls","fell","slump","slumps",
    "loss","losses","lawsuit","probe","investigation","regulatory","risk","risks","warning",
    "downgrade","downgraded","downgrades","cut","cuts","cutting","concern","concerns",
    "crash","plunge","plunges","fraud","scandal","liability","headwind","headwinds",
}


def _sentiment_score_text(text: str):
    tokens = re.findall(r"[A-Za-z']+", (text or "").lower())
    pos = sum(1 for t in tokens if t in _POS_WORDS)
    neg = sum(1 for t in tokens if t in _NEG_WORDS)
    total = pos + neg
    score = ((pos - neg) / total) if total else 0.0

    if score > 0.15:
        label = "positive"
    elif score < -0.15:
        label = "negative"
    else:
        label = "neutral"

    return {
        "score": score,
        "pos_hits": pos,
        "neg_hits": neg,
        "label": label,
        "tokens_scored": total,
    }


def build_sentiment_analysis_tile(
    ticker: str,
    headlines: Optional[List[Dict[str, Any]]] = None,
    filings: Optional[List[Dict[str, Any]]] = None,
    upstream_sources: Optional[List[Dict[str, Any]]] = None,
    max_headlines: int = 12,
) -> Tuple[str, Dict[str, Any], List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Deterministic sentiment from news headlines (+ optional filing descriptions).

    Returns: (status, tile_payload, sources, errors)
    """
    sources: List[Dict[str, Any]] = list(upstream_sources or [])
    errors: List[Dict[str, Any]] = []

    # Add a "model" source since this is derived computation
    sources.append({
        "type": "model",
        "provider": "internal",
        "as_of_utc": utcnow_iso(),
    })

    analyzed: List[Dict[str, Any]] = []
    for h in (headlines or [])[:max_headlines]:
        title = (h.get("title") or "").strip()
        if not title:
            continue
        s = _sentiment_score_text(title)
        analyzed.append({
            "title": title,
            "source": h.get("source"),
            "published_at_utc": h.get("published_at_utc"),
            "url": h.get("url"),
            **s,
        })

    pos_n = sum(1 for a in analyzed if a["label"] == "positive")
    neg_n = sum(1 for a in analyzed if a["label"] == "negative")
    neu_n = sum(1 for a in analyzed if a["label"] == "neutral")
    avg_score = (sum(a["score"] for a in analyzed) / len(analyzed)) if analyzed else 0.0

    if avg_score > 0.10:
        overall = "positive"
    elif avg_score < -0.10:
        overall = "negative"
    else:
        overall = "neutral"

    # Optional filing "activity" signals (NOT textual sentiment)
    form_counts: Dict[str, int] = {}
    recent_forms: List[Dict[str, Any]] = []
    for f in (filings or [])[:12]:
        form = (f.get("form") or "").strip()
        if form:
            form_counts[form] = form_counts.get(form, 0) + 1
        recent_forms.append({
            "form": form or None,
            "filing_date": f.get("filing_date"),
            "description": f.get("description"),
            "filing_index_url": f.get("filing_index_url"),
        })

    tile: Dict[str, Any] = {
        "generated_at_utc": utcnow_iso(),
        "ticker": ticker,
        "summary": {
            "headline_sentiment": overall,
            "headline_avg_score": avg_score,
            "headlines_analyzed": len(analyzed),
            "headlines_positive": pos_n,
            "headlines_negative": neg_n,
            "headlines_neutral": neu_n,
        },
        "headlines": analyzed,
        "filings_activity": {
            "forms_count": form_counts,
            "recent": recent_forms,
        },
        "methodology": {
            "type": "lexicon_headline_sentiment",
            "notes": [
                "Scores are computed from simple positive/negative keyword hits in headlines.",
                "This is a deterministic prototype; it does not read full articles.",
            ],
        },
    }

    status = "ready" if analyzed else "failed"
    if status == "failed":
        errors.append(mkerr("NO_HEADLINES", "No usable headlines available for sentiment scoring.", True))

    return status, tile, sources, errors

# -------------------------
# Step 4.7 — Final recommendation (deterministic, fail-soft)
# -------------------------

def _fr_clamp(x: float, lo: float, hi: float) -> float:
    return lo if x < lo else hi if x > hi else x


def _fr_dedupe_sources(sources: Optional[List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    seen = set()
    out: List[Dict[str, Any]] = []
    for s in sources or []:
        if not isinstance(s, dict):
            continue
        key = (s.get("provider"), s.get("type"), s.get("url"))
        if key in seen:
            continue
        seen.add(key)
        out.append(s)
    return out


def _fr_first_float(obj: Any, paths: List[Tuple[str, ...]]) -> Optional[float]:
    """
    Extract a float from nested dicts using candidate key-paths.

    Example paths:
      [("valuation","fair_value"), ("fair_value",)]
    """
    if not isinstance(obj, dict):
        return None

    for path in paths:
        cur: Any = obj
        ok = True
        for k in path:
            if not isinstance(cur, dict) or k not in cur:
                ok = False
                break
            cur = cur[k]
        if ok:
            try:
                return float(cur)
            except Exception:
                pass
    return None


def build_final_recommendation_tile(
    ticker: str,
    company_info: Dict[str, Any],
    sentiment: Dict[str, Any],
    financial: Optional[Dict[str, Any]] = None,
    scenario: Optional[Dict[str, Any]] = None,
    company_report: Optional[Dict[str, Any]] = None,
    upstream_sources: Optional[List[Dict[str, Any]]] = None,
) -> Tuple[str, Dict[str, Any], List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Deterministic composite score -> buy/hold/sell.

    Fail-soft: uses whatever signals exist.
    Returns: (status, tile_payload, sources, errors)
    """
    errors: List[Dict[str, Any]] = []
    sources: List[Dict[str, Any]] = list(upstream_sources or [])

    # provenance: derived calculation
    sources.append({
        "type": "model",
        "provider": "internal",
        "as_of_utc": utcnow_iso(),
    })

    # --- price inputs
    price = (company_info or {}).get("price") or {}
    px_raw = price.get("close")
    chg_raw = price.get("change_pct")

    px: Optional[float]
    chg: Optional[float]

    try:
        px = float(px_raw) if px_raw is not None else None
    except Exception:
        px = None

    try:
        chg = float(chg_raw) if chg_raw is not None else None
    except Exception:
        chg = None

    # --- sentiment inputs
    sent_summary = (sentiment or {}).get("summary") or {}
    sent_label = sent_summary.get("headline_sentiment") or "unknown"
    sent_avg_raw = sent_summary.get("headline_avg_score")

    try:
        sent_avg = float(sent_avg_raw) if sent_avg_raw is not None else None
    except Exception:
        sent_avg = None

    # --- valuation (optional for now)
    fin = financial or {}
    scen = scenario or {}

    fair_value = _fr_first_float(fin, [
        ("valuation", "fair_value"),
        ("valuation", "intrinsic_value"),
        ("summary", "fair_value"),
        ("fair_value",),
        ("intrinsic_value",),
    ])

    if fair_value is None:
        fair_value = _fr_first_float(scen, [
            ("base_case", "fair_value"),
            ("base", "fair_value"),
            ("valuation", "fair_value"),
            ("fair_value",),
        ])

    upside: Optional[float] = None
    if px is not None and fair_value is not None and px != 0:
        upside = (fair_value - px) / px

    # --- components normalized to [-1, +1]
    components: Dict[str, Any] = {}

    if sent_avg is not None:
        # sentiment avg score expected in roughly [-0.5,+0.5] for our simple lexicon
        s_norm = _fr_clamp(sent_avg, -0.5, 0.5) / 0.5
        components["sentiment"] = {
            "input": sent_avg,
            "label": sent_label,
            "normalized": s_norm,
            "weight": 0.40,
        }

    if chg is not None:
        # 1-day change: clamp to +/- 5%
        m_norm = _fr_clamp(chg, -0.05, 0.05) / 0.05
        components["momentum_1d"] = {
            "input": chg,
            "normalized": m_norm,
            "weight": 0.20,
        }

    if upside is not None:
        # upside: clamp to +/- 50%
        v_norm = _fr_clamp(upside, -0.50, 0.50) / 0.50
        components["valuation_upside"] = {
            "input": upside,
            "fair_value": fair_value,
            "normalized": v_norm,
            "weight": 0.40,
        }

    # --- errors / fail-soft status
    if px is None:
        errors.append(mkerr("MISSING_PRICE", "company_info.price.close missing; cannot compute recommendation.", True))

    if not components:
        errors.append(mkerr("INSUFFICIENT_SIGNALS", "No usable signals (sentiment/momentum/valuation) found.", True))

    # Rebalance deterministically if valuation is missing
    has_val = "valuation_upside" in components
    has_sent = "sentiment" in components
    has_mom = "momentum_1d" in components

    if not has_val:
        if has_sent and has_mom:
            components["sentiment"]["weight"] = 0.60
            components["momentum_1d"]["weight"] = 0.40
        elif has_sent:
            components["sentiment"]["weight"] = 1.00
        elif has_mom:
            components["momentum_1d"]["weight"] = 1.00

    total_w = sum(float(c.get("weight", 0.0)) for c in components.values())
    score_norm = 0.0
    if total_w > 0:
        score_norm = sum(float(c.get("normalized", 0.0)) * float(c.get("weight", 0.0)) for c in components.values()) / total_w

    score_0_100 = int(round(_fr_clamp(50.0 + 50.0 * score_norm, 0.0, 100.0)))

    if score_0_100 >= 67:
        action = "buy"
    elif score_0_100 <= 33:
        action = "sell"
    else:
        action = "hold"

    comp_count = len([k for k in ("sentiment", "momentum_1d", "valuation_upside") if k in components])
    if comp_count >= 3:
        confidence = "high"
    elif comp_count == 2:
        confidence = "medium"
    else:
        confidence = "low"

    # Filing activity info (informational only)
    filings_activity = (sentiment or {}).get("filings_activity") or {}
    form_counts = filings_activity.get("forms_count") or {}

    rationale: List[str] = []
    if sent_avg is not None:
        n = int(sent_summary.get("headlines_analyzed") or 0)
        rationale.append(f"Headline sentiment: {sent_label} (avg_score={sent_avg:.3f}, n={n}).")
    else:
        rationale.append("Headline sentiment unavailable.")

    if chg is not None:
        rationale.append(f"1-day momentum: {chg*100:.2f}% (close={px:.2f})." if px is not None else f"1-day momentum: {chg*100:.2f}%.")
    else:
        rationale.append("1-day momentum unavailable.")

    if upside is not None and fair_value is not None and px is not None:
        rationale.append(f"Valuation proxy: fair_value≈{fair_value:.2f} vs price={px:.2f} → {(upside*100):.1f}% upside.")
    else:
        rationale.append("Valuation proxy not available yet (expected until DCF/fundamentals are implemented).")

    if form_counts:
        rationale.append(f"Recent filings activity (informational): {form_counts}.")

    tile: Dict[str, Any] = {
        "generated_at_utc": utcnow_iso(),
        "ticker": ticker,
        "action": action,                 # buy|hold|sell
        "confidence": confidence,         # low|medium|high
        "score_0_100": score_0_100,
        "score_norm": score_norm,
        "components": components,
        "inputs_used": {
            "price_close": px,
            "price_change_pct": chg,
            "sentiment_avg_score": sent_avg,
            "sentiment_label": sent_label,
            "fair_value": fair_value,
            "upside_pct": (upside * 100.0) if upside is not None else None,
        },
        "rationale": rationale,
        "filings_activity": filings_activity,
        "disclaimer": "Prototype signal-based summary. Not investment advice. Verify with primary sources.",
    }

    status = "ready"
    if px is None or not components:
        status = "failed"

    return status, tile, _fr_dedupe_sources(sources), errors

# -------------------------
# Step 4.8 — Chatbot (deterministic, grounded in tiles; fail-soft)
# -------------------------

def _cb_dedupe_sources(sources: Optional[List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    seen = set()
    out: List[Dict[str, Any]] = []
    for s in sources or []:
        if not isinstance(s, dict):
            continue
        key = (s.get("provider"), s.get("type"), s.get("url"))
        if key in seen:
            continue
        seen.add(key)
        out.append(s)
    return out


def _cb_fmt_pct(x: Optional[float]) -> str:
    if x is None:
        return "n/a"
    try:
        return f"{float(x) * 100.0:.2f}%"
    except Exception:
        return "n/a"


def _cb_fmt_num(x: Optional[float], nd: int = 2) -> str:
    if x is None:
        return "n/a"
    try:
        return f"{float(x):.{nd}f}"
    except Exception:
        return "n/a"


def build_chatbot_tile(
    ticker: str,
    company_info: Dict[str, Any],
    company_report: Optional[Dict[str, Any]] = None,
    sentiment: Optional[Dict[str, Any]] = None,
    final_recommendation: Optional[Dict[str, Any]] = None,
    upstream_sources: Optional[List[Dict[str, Any]]] = None,
) -> Tuple[str, Dict[str, Any], List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Produces a lightweight "chatbot" tile that the UI can use to render
    suggested questions + quick facts. Real Q&A is served via /api/analysis/<id>/chat.
    """
    errors: List[Dict[str, Any]] = []
    sources: List[Dict[str, Any]] = list(upstream_sources or [])

    sources.append({
        "type": "model",
        "provider": "internal",
        "as_of_utc": utcnow_iso(),
    })

    info = company_info or {}
    price = (info.get("price") or {}) if isinstance(info, dict) else {}
    overview = (info.get("overview") or {}) if isinstance(info, dict) else {}

    sent = sentiment or {}
    sent_summary = (sent.get("summary") or {}) if isinstance(sent, dict) else {}

    fr = final_recommendation or {}
    action = fr.get("action")
    score = fr.get("score_0_100")
    confidence = fr.get("confidence")

    close = price.get("close")
    chg = price.get("change_pct")
    asof = price.get("as_of_date")

    company_name = overview.get("name") or overview.get("company_name") or None

    quick_facts = {
        "company_name": company_name,
        "ticker": ticker,
        "close": close,
        "as_of_date": asof,
        "change_pct": chg,
        "headline_sentiment": sent_summary.get("headline_sentiment"),
        "headline_avg_score": sent_summary.get("headline_avg_score"),
        "final_action": action,
        "final_score_0_100": score,
        "final_confidence": confidence,
    }

    suggested_questions = [
        "What is the latest price and 1-day move?",
        "What is the overall recommendation and why?",
        "Summarize recent news headlines.",
        "What does sentiment look like from headlines?",
        "What are the most recent SEC filings?",
        "Give me a quick company overview.",
    ]

    greeting = "Ask about price, filings, news, sentiment, or the final recommendation."

    tile: Dict[str, Any] = {
        "generated_at_utc": utcnow_iso(),
        "ticker": ticker,
        "greeting": greeting,
        "suggested_questions": suggested_questions,
        "quick_facts": quick_facts,
        "chat_endpoint_template": "/api/analysis/{analysis_id}/chat",
        "disclaimer": "Prototype Q&A grounded in stored tiles. Not investment advice.",
    }

    status = "ready"
    if close is None and not (sent_summary or fr or company_report):
        errors.append(mkerr("CHATBOT_NO_CONTEXT", "Chatbot has limited context (tiles missing).", True))

    return status, tile, _cb_dedupe_sources(sources), errors


def build_chatbot_reply(
    ticker: str,
    question: str,
    company_info: Dict[str, Any],
    company_report: Optional[Dict[str, Any]] = None,
    sentiment: Optional[Dict[str, Any]] = None,
    final_recommendation: Optional[Dict[str, Any]] = None,
    upstream_sources: Optional[List[Dict[str, Any]]] = None,
) -> Tuple[str, Dict[str, Any], List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Deterministic, rule-based chatbot response from already-built tiles.
    Does NOT fetch the web and does NOT call an LLM.
    """
    import re

    errors: List[Dict[str, Any]] = []
    sources: List[Dict[str, Any]] = list(upstream_sources or [])

    sources.append({
        "type": "model",
        "provider": "internal",
        "as_of_utc": utcnow_iso(),
    })

    q = (question or "").strip()
    if not q:
        errors.append(mkerr("EMPTY_QUESTION", "question/message is required", False))
        return "failed", {
            "generated_at_utc": utcnow_iso(),
            "ticker": ticker,
            "question": q,
            "intent": "error",
            "answer": "Please provide a question.",
            "suggested_questions": [],
            "disclaimer": "Prototype. Not investment advice.",
        }, _cb_dedupe_sources(sources), errors

    qn = re.sub(r"\s+", " ", q.lower())

    info = company_info or {}
    price = (info.get("price") or {}) if isinstance(info, dict) else {}
    overview = (info.get("overview") or {}) if isinstance(info, dict) else {}

    rep = company_report or {}
    rep_sec = (rep.get("sec") or {}) if isinstance(rep, dict) else {}

    sent = sentiment or {}
    sent_summary = (sent.get("summary") or {}) if isinstance(sent, dict) else {}
    sent_headlines = (sent.get("headlines") or []) if isinstance(sent, dict) else []
    sent_filings_activity = (sent.get("filings_activity") or {}) if isinstance(sent, dict) else {}

    fr = final_recommendation or {}
    fr_action = fr.get("action")
    fr_score = fr.get("score_0_100")
    fr_conf = fr.get("confidence")
    fr_rationale = fr.get("rationale") or []

    # intent detection
    intent = "summary"
    if any(k in qn for k in ["recommend", "recommendation", "buy", "sell", "hold", "score"]):
        intent = "final_recommendation"
    elif "sentiment" in qn or "bullish" in qn or "bearish" in qn:
        intent = "sentiment"
    elif any(k in qn for k in ["price", "close", "market", "trading", "move", "down", "up"]):
        intent = "price"
    elif any(k in qn for k in ["news", "headline", "headlines"]):
        intent = "news"
    elif any(k in qn for k in ["filing", "sec", "10-k", "10k", "10-q", "10q", "8-k", "8k", "def 14a", "proxy"]):
        intent = "filings"
    elif any(k in qn for k in ["overview", "what is", "who is", "company", "business", "sic"]):
        intent = "company_info"

    answer_lines: List[str] = []
    data: Dict[str, Any] = {}

    if intent == "price":
        close = price.get("close")
        asof = price.get("as_of_date")
        chg = price.get("change_pct")
        prev = price.get("previous_close")
        sym = price.get("symbol")
        answer_lines.append(f"**{ticker} price snapshot**")
        answer_lines.append(f"- Symbol: {sym or 'n/a'}")
        answer_lines.append(f"- Close: {_cb_fmt_num(close, 2)} (as of {asof or 'n/a'})")
        answer_lines.append(f"- Change vs prev close ({_cb_fmt_num(prev, 2)}): {_cb_fmt_pct(chg)}")
        data["price"] = price

    elif intent == "final_recommendation":
        answer_lines.append(f"**Final recommendation for {ticker}: {str(fr_action or 'n/a').upper()}**")
        answer_lines.append(f"- Score: {fr_score if fr_score is not None else 'n/a'} / 100")
        answer_lines.append(f"- Confidence: {fr_conf or 'n/a'}")
        if isinstance(fr_rationale, list) and fr_rationale:
            answer_lines.append("")
            answer_lines.append("**Rationale (from tiles):**")
            for r in fr_rationale[:6]:
                answer_lines.append(f"- {r}")
        data["final_recommendation"] = fr

    elif intent == "sentiment":
        label = sent_summary.get("headline_sentiment")
        avg = sent_summary.get("headline_avg_score")
        n = sent_summary.get("headlines_analyzed")
        pos = sent_summary.get("headlines_positive")
        neu = sent_summary.get("headlines_neutral")
        neg = sent_summary.get("headlines_negative")
        answer_lines.append(f"**Headline sentiment for {ticker}: {label or 'n/a'}**")
        answer_lines.append(f"- Avg score: {_cb_fmt_num(avg, 3)} (n={n or 0})")
        answer_lines.append(f"- Breakdown: +{pos or 0} / ={neu or 0} / -{neg or 0}")
        data["sentiment_summary"] = sent_summary

    elif intent == "news":
        answer_lines.append(f"**Recent headlines for {ticker} (from stored RSS headlines):**")
        items = sent_headlines if isinstance(sent_headlines, list) else []
        for h in items[:5]:
            if not isinstance(h, dict):
                continue
            t = h.get("title") or "n/a"
            src = h.get("source") or "n/a"
            dt = h.get("published_at_utc") or "n/a"
            url = h.get("url") or ""
            answer_lines.append(f"- ({dt}) [{src}] {t} — {url}")
        if not items:
            answer_lines.append("- No headlines available in the sentiment tile yet.")
        data["headlines"] = items[:10] if isinstance(items, list) else []

    elif intent == "filings":
        answer_lines.append(f"**Recent SEC filings for {ticker}:**")
        latest_8k = rep_sec.get("latest_8k")
        latest_10k = rep_sec.get("latest_10k")
        latest_10q = rep_sec.get("latest_10q")

        def _fmt_f(f):
            if not isinstance(f, dict):
                return None
            form = f.get("form") or "n/a"
            fd = f.get("filing_date") or "n/a"
            desc = f.get("description") or ""
            idx = f.get("filing_index_url") or ""
            return f"- {form} filed {fd}: {desc} {idx}"

        if latest_10k:
            answer_lines.append("Latest 10-K:")
            answer_lines.append(_fmt_f(latest_10k) or "- n/a")
        else:
            answer_lines.append("- Latest 10-K: n/a")

        if latest_10q:
            answer_lines.append("Latest 10-Q:")
            answer_lines.append(_fmt_f(latest_10q) or "- n/a")
        else:
            answer_lines.append("- Latest 10-Q: n/a")

        if latest_8k:
            answer_lines.append("Latest 8-K:")
            answer_lines.append(_fmt_f(latest_8k) or "- n/a")
        else:
            answer_lines.append("- Latest 8-K: n/a")

        recent = rep_sec.get("recent_filings") or []
        if isinstance(recent, list) and recent:
            answer_lines.append("")
            answer_lines.append("Most recent filings (top 5):")
            for f in recent[:5]:
                answer_lines.append(_fmt_f(f) or "- n/a")

        # also surface the filings activity summary from sentiment tile (informational)
        if isinstance(sent_filings_activity, dict) and sent_filings_activity.get("forms_count"):
            answer_lines.append("")
            answer_lines.append(f"Recent filings activity (informational): {sent_filings_activity.get('forms_count')}")
        data["sec"] = rep_sec

    elif intent == "company_info":
        name = overview.get("name") or "n/a"
        exch = overview.get("exchanges") or []
        sic = overview.get("sic") or "n/a"
        sicd = overview.get("sic_description") or "n/a"
        st = overview.get("state_of_incorporation") or "n/a"
        fye = overview.get("fiscal_year_end") or "n/a"
        cik = overview.get("cik") or "n/a"

        answer_lines.append(f"**Company overview: {name} ({ticker})**")
        answer_lines.append(f"- CIK: {cik}")
        answer_lines.append(f"- Exchanges: {exch if exch else 'n/a'}")
        answer_lines.append(f"- SIC: {sic} — {sicd}")
        answer_lines.append(f"- State of incorporation: {st}")
        answer_lines.append(f"- Fiscal year end: {fye}")
        data["overview"] = overview

    else:
        # summary intent
        close = price.get("close")
        asof = price.get("as_of_date")
        chg = price.get("change_pct")
        label = sent_summary.get("headline_sentiment")
        avg = sent_summary.get("headline_avg_score")
        answer_lines.append(f"**{ticker} quick summary**")
        answer_lines.append(f"- Close: {_cb_fmt_num(close, 2)} (as of {asof or 'n/a'}), 1-day move: {_cb_fmt_pct(chg)}")
        answer_lines.append(f"- Headline sentiment: {label or 'n/a'} (avg_score={_cb_fmt_num(avg, 3)})")
        if fr_action:
            answer_lines.append(f"- Recommendation: {str(fr_action).upper()} (score={fr_score if fr_score is not None else 'n/a'}, confidence={fr_conf or 'n/a'})")
        data["quick"] = {
            "price": price,
            "sentiment_summary": sent_summary,
            "final_recommendation": fr,
        }

    suggested = [
        "What is the recommendation and why?",
        "Show recent headlines.",
        "What is the latest price snapshot?",
        "What are the latest SEC filings?",
        "What is the headline sentiment summary?",
    ]

    reply: Dict[str, Any] = {
        "generated_at_utc": utcnow_iso(),
        "ticker": ticker,
        "question": q,
        "intent": intent,
        "answer_markdown": "\n".join(answer_lines).strip(),
        "data": data,
        "suggested_questions": suggested,
        "disclaimer": "Prototype. Not investment advice. Verify with primary sources.",
    }

    return "ready", reply, _cb_dedupe_sources(sources), errors
