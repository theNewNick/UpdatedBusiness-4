# AlphaEdge V2 — Operator Runbook (Step 5.7)

## Service locations
- App code: `/home/ec2-user/alphaedge_v2/alphaedge_v2/backend`
- Virtualenv: `/home/ec2-user/alphaedge_v2/alphaedge_v2/backend/.venv`
- Systemd service: `/etc/systemd/system/alphaedge.service`
- Nginx config: `/etc/nginx` (site config varies by install)
- Nginx logs (typical): `/var/log/nginx/access.log`, `/var/log/nginx/error.log`

## Health & quick checks
- Health: `curl -s http://127.0.0.1/healthz | python -m json.tool`
- Login page: `curl -I http://127.0.0.1/login | head -n 5`

## App service (Gunicorn)
- Status:
  - `sudo systemctl status alphaedge --no-pager`
- Restart:
  - `sudo systemctl restart alphaedge`
- Logs:
  - `sudo journalctl -u alphaedge -n 200 --no-pager`
  - Follow logs:
    - `sudo journalctl -u alphaedge -f`

## Nginx
- Config test:
  - `sudo nginx -t`
- Reload:
  - `sudo systemctl reload nginx`
- Restart (rarely needed):
  - `sudo systemctl restart nginx`

## Common failure modes

### 1) 502 Bad Gateway
Usually gunicorn is down / bootlooping.
- `sudo systemctl status alphaedge --no-pager`
- `sudo journalctl -u alphaedge -n 200 --no-pager`

### 2) JSON parsing errors from /api/*
Often means nginx returned HTML error or upstream is failing.
- Confirm `/healthz` and `/login` work locally.
- Check alphaedge logs.

### 3) SEC/News/Market data hiccups
External sources can be slow or rate-limited.
- Verify the app is “fail-soft” (tile returns JSON with `errors: []` or structured error items).
- Verify Nginx/Gunicorn timeouts (Step 5.6).

## Repeatable validation
Use:
- `bash scripts/smoke_test.sh`

## Collect diagnostics bundle
Use:
- `bash scripts/diag_bundle.sh`

This creates a timestamped folder under `artifacts/` with:
- service status
- journal tail
- nginx test output
- relevant config snapshots (when accessible)
