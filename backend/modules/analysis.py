from datetime import datetime
from typing import Dict, Any, List

from .connectors import get_price_snapshot, recent_filing_headlines, ticker_to_cik, fetch_company_submissions

def generate_analysis_payload(ticker: str) -> Dict[str, Any]:
    """
    V2 stub analysis generator.

    This intentionally returns *structured* tile payloads (one JSON blob per analysis run)
    so the UI can load tiles independently and show loading states while data is fetched.

    In the real implementation, this function will:
      - fetch market + fundamentals data
      - compute DCF + ratios
      - run sentiment + LLM summaries
      - assemble the report payload

    For now, we return placeholders that match the *capability surface area*.
    """
    t = ticker.upper().strip()

    # A single canonical payload with namespaces per tile.
    payload: Dict[str, Any] = {
        "meta": {
            "ticker": t,
            "generated_at_utc": datetime.utcnow().isoformat() + "Z",
        },
        "tiles": {
            "company_report": {
                "title": "Company Report",
                "stock_price": None,
                "pct_change_12mo": None,
                "summary": "Enter a ticker to generate a company snapshot.",
                "highlights": [],
            },
            "financial_analysis": {
                "title": "Financial Analysis",
                "stock_price": None,
                "dcf_intrinsic_value": None,
                "intrinsic_value_per_share": None,
                "ratios": {},
                "time_series_analysis": {},
            },
            "sentiment_analysis": {
                "title": "Sentiment Analysis",
                "composite_score": None,  # -1..1
                "sources": {
                    "earnings_call": {"score": None, "explanation": ""},
                    "industry": {"score": None, "explanation": ""},
                    "macro": {"score": None, "explanation": ""},
                },
            },
            "data_visualizations": {
                "title": "Data Visualizations",
                "series": {},
            },
            "final_recommendation": {
                "title": "Final Recommendation",
                "recommendation": "—",
                "total_score": None,  # 0..10
                "rationale": "",
                "key_factors": [],
                "factor_scores": {},
            },
            "chatbot": {
                "title": "Chatbot",
                "system_hint": "Ask questions about the company, its filings, and the valuation assumptions.",
            },
            "scenario_analysis": {
                "title": "Scenario Analysis",
                "base_case": {
                    "scenario": "Neutral",
                    "intrinsic_value_per_share": None,
                    "assumptions": {},
                },
                "scenarios": {},
            },
            "company_info": {
                "title": "General Company Info",
                "sector": "—",
                "industry": "—",
                "shares_outstanding": None,
                "wacc": None,
                "executives": [],
            },
        },
        "news": {
            "headlines": [],
        },
    }

    # ------------------------------------------------------------------
    # Minimal live data (fail-soft)
    # ------------------------------------------------------------------
    try:
        px = get_price_snapshot(t)
        payload["tiles"]["company_report"]["stock_price"] = px.close
        payload["tiles"]["company_report"]["pct_change_12mo"] = px.pct_change_12mo
        if px.asof_date:
            payload["meta"]["price_asof"] = px.asof_date
    except Exception:
        # If the connector fails, keep placeholders.
        pass

    # SEC-based context (company name / CIK / filings)
    try:
        cik10 = ticker_to_cik(t)
        if cik10:
            payload["meta"]["cik"] = cik10
            sub = fetch_company_submissions(cik10)
            name = sub.get("name")
            if name:
                payload["meta"]["company_name"] = name
                payload["tiles"]["company_report"]["summary"] = (
                    f"{name} ({t}) — prototype company snapshot."
                )

            # The submissions payload often includes an SIC description (a useful
            # stand-in for "industry" until we wire a richer classifier).
            sic_desc = sub.get("sicDescription")
            if sic_desc:
                payload["tiles"]["company_info"]["industry"] = sic_desc
    except Exception:
        pass

    return payload

def default_headlines_for(ticker: str) -> List[str]:
    t = ticker.upper().strip()

    # For the rebuild, we default to SEC filing headlines (high signal) and
    # can later merge in broader market news.
    try:
        headlines = recent_filing_headlines(t)
        if headlines:
            return headlines
    except Exception:
        pass

    return [
        f"{t}: News feed will appear here once the news connector is wired up.",
        "Tip: keep this a low-noise, high-signal strip (earnings, guidance, filings, major headlines).",
    ]
