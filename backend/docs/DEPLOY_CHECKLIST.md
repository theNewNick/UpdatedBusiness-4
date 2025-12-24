# AlphaEdge V2 — Deploy Checklist (Step 5.7)

This checklist is designed for small, safe production updates.

## A) Pre-deploy (on the EC2 host)

1) Confirm you’re in the correct directory + venv:
- `pwd` should be `/home/ec2-user/alphaedge_v2/alphaedge_v2/backend`
- `python -V` should show the project Python (e.g. 3.9.x)
- `which python` should point inside `.venv`

2) Create quick backups of critical files:
- `cp app.py "app.py.bak_$(date +%F_%H%M%S)"`
- `cp modules/tile_builders.py "modules/tile_builders.py.bak_$(date +%F_%H%M%S)"` (if touched)
- `sudo cp /etc/systemd/system/alphaedge.service "/etc/systemd/system/alphaedge.service.bak_$(date +%F_%H%M%S)" || true`

3) Syntax check:
- `python -m py_compile app.py modules/tile_builders.py modules/analysis.py`

4) Nginx config test:
- `sudo nginx -t`

## B) Deploy

1) Restart app:
- `sudo systemctl daemon-reload` (only if service changed)
- `sudo systemctl restart alphaedge`
- `sudo systemctl status alphaedge --no-pager`

2) Reload nginx:
- `sudo systemctl reload nginx`

## C) Post-deploy validation (must pass)

1) Health endpoint:
- `curl -i http://127.0.0.1/healthz | head -n 20`

2) Login page:
- `curl -I http://127.0.0.1/login | head -n 5`

3) Full smoke test:
- `bash scripts/smoke_test.sh`

## D) Rollback (fast path)

If deployment breaks:

1) Check logs:
- `sudo journalctl -u alphaedge -n 200 --no-pager`

2) Restore last known-good code/config backups (examples):
- `cp app.py.bak_<TIMESTAMP> app.py`
- `cp modules/tile_builders.py.bak_<TIMESTAMP> modules/tile_builders.py`
- `sudo cp /etc/systemd/system/alphaedge.service.bak_<TIMESTAMP> /etc/systemd/system/alphaedge.service`

3) Restart services:
- `python -m py_compile app.py modules/tile_builders.py`
- `sudo systemctl daemon-reload`
- `sudo systemctl restart alphaedge`
- `sudo systemctl reload nginx`

4) Re-run smoke test:
- `bash scripts/smoke_test.sh`

