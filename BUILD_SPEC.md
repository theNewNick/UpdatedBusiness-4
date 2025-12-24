# AlphaEdge V2 — Build Spec (Single Source of Truth)
Version: 2.0
Last updated: 2025-12-23

## UX (exactly 2 screens)
1) Login + Registration
2) Dashboard (8 tiles)
   - Ticker search in top bar
   - Tiles blank until search
   - Tiles show loading while loading
   - Optional bottom headlines strip
   - Download report button (top-right)

## Non-negotiables
- No user document uploads.
- Tiles load independently; partial results are acceptable.
- Deterministic math for numbers; LLM for synthesis with provenance.

## Tiles (canonical names)
- company_report
- financial_analysis
- sentiment_analysis
- data_visualizations
- final_recommendation
- chatbot
- scenario_analysis
- company_info

## Tile status model
queued | running | ready | failed

## API contracts
### Start analysis
POST /api/analyze
Request: { "ticker": "MSFT" }
Response:
{
  "analysis_id": "<id>",
  "ticker": "MSFT",
  "status": "ready",
  "tiles": { "<tile>": "ready", ... }
}

### Get tile
GET /api/analysis/<analysis_id>/tile/<tile_name>
Response envelope (always):
{
  "schema_version": "2.0",
  "analysis_id": "<id>",
  "tile_name": "<tile_name>",
  "status": "queued|running|ready|failed",
  "meta": { "ticker": "MSFT", "generated_at_utc": "..." },
  "tile": { ...tile payload... },
  "sources": [ ... ],
  "errors": [ ... ]
}

## Source object (minimum)
{
  "type": "market_data|fundamentals|filing|news|model",
  "provider": "SEC|<vendor>|internal",
  "as_of_utc": "2025-12-23T00:00:00Z",
  "id": "<optional>",
  "url": "<optional>"
}

## Error object (minimum)
{
  "code": "STRING_CODE",
  "message": "Human readable message",
  "retryable": true|false
}
