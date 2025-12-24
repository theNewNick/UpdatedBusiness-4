#!/usr/bin/env bash
set -euo pipefail

TS="$(date +%F_%H%M%S)"
OUT="artifacts/diag_${TS}"
mkdir -p "$OUT"

echo "Writing diagnostics to: $OUT"
echo

{
  echo "## DATE"
  date -u
  echo
  echo "## UPTIME"
  uptime || true
  echo
  echo "## DISK"
  df -h || true
  echo
  echo "## MEMORY"
  free -m || true
  echo
  echo "## PYTHON"
  python -V || true
  which python || true
} > "$OUT/system.txt" 2>&1

sudo systemctl status alphaedge --no-pager > "$OUT/alphaedge_status.txt" 2>&1 || true
sudo journalctl -u alphaedge -n 400 --no-pager > "$OUT/alphaedge_journal_tail.txt" 2>&1 || true

sudo nginx -t > "$OUT/nginx_test.txt" 2>&1 || true
sudo systemctl status nginx --no-pager > "$OUT/nginx_status.txt" 2>&1 || true

# Capture key configs (best effort)
sudo cp /etc/systemd/system/alphaedge.service "$OUT/alphaedge.service" 2>/dev/null || true

# Try to capture nginx config(s) that proxy to gunicorn
NGX_HITS="$(sudo grep -R "proxy_pass http://127.0.0.1:8000" -n /etc/nginx 2>/dev/null | head -n 20 || true)"
echo "$NGX_HITS" > "$OUT/nginx_proxy_hits.txt"

echo
echo "DONE. Bundle created: $OUT"
