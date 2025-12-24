#!/usr/bin/env bash
set -euo pipefail

TS="$(date +%F_%H%M%S)"
OUT="artifacts/release_${TS}"
mkdir -p "$OUT"

echo "Creating release snapshot: $OUT"

# Optional git metadata (if repo is a git checkout)
if command -v git >/dev/null 2>&1 && git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  git rev-parse HEAD > "$OUT/git_commit.txt" 2>/dev/null || true
  git status --porcelain > "$OUT/git_status_porcelain.txt" 2>/dev/null || true
fi

# Python deps snapshot
python -m pip freeze > "$OUT/pip_freeze.txt" 2>/dev/null || true

# Service + nginx snapshot
sudo systemctl status alphaedge --no-pager > "$OUT/alphaedge_status.txt" 2>&1 || true
sudo journalctl -u alphaedge -n 200 --no-pager > "$OUT/alphaedge_journal_tail.txt" 2>&1 || true
sudo cp /etc/systemd/system/alphaedge.service "$OUT/alphaedge.service" 2>/dev/null || true

sudo nginx -t > "$OUT/nginx_test.txt" 2>&1 || true
sudo systemctl status nginx --no-pager > "$OUT/nginx_status.txt" 2>&1 || true

# Record key app file hashes (helpful for forensics)
sha256sum app.py modules/tile_builders.py modules/analysis.py > "$OUT/app_hashes.sha256" 2>/dev/null || true

echo "DONE: $OUT"
