from __future__ import annotations

import datetime as dt

# Try the common scaffolding patterns for where `db` is defined.
try:
    from modules.extensions import db  # type: ignore
except Exception:
    try:
        from extensions import db  # type: ignore
    except Exception:
        # Last resort: assume db is in app.py (less common but possible)
        from app import db  # type: ignore


class AnalysisTileResult(db.Model):
    __tablename__ = "analysis_tile_results"

    id = db.Column(db.Integer, primary_key=True)

    analysis_id = db.Column(db.String(64), nullable=False, index=True)
    tile_name = db.Column(db.String(64), nullable=False, index=True)

    status = db.Column(db.String(16), nullable=False, default="queued")

    payload_json = db.Column(db.Text, nullable=False, default="{}")
    sources_json = db.Column(db.Text, nullable=False, default="[]")
    errors_json = db.Column(db.Text, nullable=False, default="[]")

    created_at = db.Column(db.DateTime, nullable=False, default=dt.datetime.utcnow)
    updated_at = db.Column(
        db.DateTime, nullable=False, default=dt.datetime.utcnow, onupdate=dt.datetime.utcnow
    )

    __table_args__ = (
        db.UniqueConstraint("analysis_id", "tile_name", name="uix_analysis_tile"),
    )
