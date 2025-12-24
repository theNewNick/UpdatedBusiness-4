from __future__ import annotations

SCHEMA_VERSION = "2.0"

TILES_8 = [
    "company_report",
    "financial_analysis",
    "sentiment_analysis",
    "data_visualizations",
    "final_recommendation",
    "chatbot",
    "scenario_analysis",
    "company_info",
]

TILE_STATUSES = {"queued", "running", "ready", "failed"}

def normalize_ticker(raw: str) -> str:
    if not raw:
        return ""
    raw = raw.strip().upper()
    cleaned = "".join(ch for ch in raw if ch.isalnum() or ch in ".-")
    return cleaned

def is_valid_tile(tile_name: str) -> bool:
    return tile_name in TILES_8
