from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def err(code: str, message: str, retryable: bool) -> Dict[str, Any]:
    return {"code": code, "message": message, "retryable": retryable}
