#!/usr/bin/env bash
set -euo pipefail

BASE_URL="${BASE_URL:-http://127.0.0.1}"
TICKER="${TICKER:-MSFT}"

EMAIL="ae_smoke_$(date +%s)@example.com"
PASS="TestPass123!"
JAR="${JAR:-/tmp/ae_smoke_cookies.txt}"

echo "== AlphaEdge smoke test =="
echo "BASE_URL=$BASE_URL"
echo "TICKER=$TICKER"
echo "EMAIL=$EMAIL"
echo

echo "-> Health"
curl -s "$BASE_URL/healthz" | python -m json.tool >/dev/null
echo "OK: /healthz"
echo

echo "-> Register (also logs in via session cookie)"
curl -s -i \
  -c "$JAR" \
  -H "Content-Type: application/x-www-form-urlencoded" \
  --data-urlencode "email=$EMAIL" \
  --data-urlencode "password=$PASS" \
  --data-urlencode "confirm_password=$PASS" \
  "$BASE_URL/register" | head -n 20
echo

echo "-> Kick off analysis"
ANALYZE_JSON="$(curl -s \
  -b "$JAR" \
  -H "Content-Type: application/json" \
  -d "{\"ticker\":\"$TICKER\"}" \
  "$BASE_URL/api/analyze")"

echo "$ANALYZE_JSON" | python -m json.tool >/dev/null
ANALYSIS_ID="$(echo "$ANALYZE_JSON" | python -c 'import sys,json; print(json.load(sys.stdin)["analysis_id"])')"
echo "ANALYSIS_ID=$ANALYSIS_ID"
echo

echo "-> Verify all 8 tiles return valid JSON"
for TILE in company_info company_report data_visualizations financial_analysis scenario_analysis sentiment_analysis final_recommendation chatbot; do
  echo "   TILE=$TILE"
  curl -s -b "$JAR" "$BASE_URL/api/analysis/$ANALYSIS_ID/tile/$TILE" \
    | python -m json.tool >/dev/null
done
echo "OK: all tiles parse as JSON"
echo

echo "-> Verify chat endpoint works"
curl -s -b "$JAR" \
  -H "Content-Type: application/json" \
  -d '{"message":"What is the recommendation and why?"}' \
  "$BASE_URL/api/analysis/$ANALYSIS_ID/chat" \
  | python -m json.tool | sed -n '1,120p'

echo
echo "SMOKE TEST PASSED"
