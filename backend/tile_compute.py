from __future__ import annotations

import datetime as dt
from typing import Any, Dict, List, Tuple

def _utc_iso() -> str:
    return dt.datetime.utcnow().replace(microsecond=0).isoformat() + "Z"

def compute_tile(tile_name: str, ticker: str) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    """
    Returns (payload, sources).
    Payload follows the contract: {"summary": {...}, "details": {...}}
    """
    now = _utc_iso()

    # Minimal deterministic placeholders for Step 3.
    if tile_name == "company_info":
        payload = {
            "summary": {"ticker": ticker},
            "details": {"ticker": ticker, "as_of_utc": now, "note": "Connector pending (Step 4)."}
        }
        sources = [{"type": "model", "provider": "internal", "as_of_utc": now}]
        return payload, sources

    if tile_name == "data_visualizations":
        payload = {
            "summary": {"status": "charts pending"},
            "details": {"charts": [], "as_of_utc": now}
        }
        sources = [{"type": "model", "provider": "internal", "as_of_utc": now}]
        return payload, sources

    # Default generic placeholder
    payload = {
        "summary": {"ticker": ticker, "tile": tile_name},
        "details": {"message": f"{tile_name} placeholder (Step 3)", "as_of_utc": now}
    }
    sources = [{"type": "model", "provider": "internal", "as_of_utc": now}]
    return payload, sources
