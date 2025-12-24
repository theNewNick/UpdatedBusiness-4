from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash
from flask_login import UserMixin
from .extensions import db

class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    def set_password(self, raw_password: str) -> None:
        self.password_hash = generate_password_hash(raw_password)

    def check_password(self, raw_password: str) -> bool:
        return check_password_hash(self.password_hash, raw_password)

class AnalysisRun(db.Model):
    __tablename__ = "analysis_runs"

    id = db.Column(db.String(32), primary_key=True)  # hex token
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    ticker = db.Column(db.String(16), nullable=False, index=True)
    status = db.Column(db.String(32), nullable=False, default="ready")  # stub: ready
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    # Cached JSON for tiles + news
    payload_json = db.Column(db.Text, nullable=False, default="{}")

class AnalysisTileResult(db.Model):
    __tablename__ = "analysis_tile_results"

    id = db.Column(db.Integer, primary_key=True)

    analysis_id = db.Column(db.String(32), nullable=False, index=True)  # matches AnalysisRun.id
    tile_name = db.Column(db.String(64), nullable=False, index=True)

    status = db.Column(db.String(16), nullable=False, default="queued")

    payload_json = db.Column(db.Text, nullable=False, default="{}")
    sources_json = db.Column(db.Text, nullable=False, default="[]")
    errors_json = db.Column(db.Text, nullable=False, default="[]")

    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    __table_args__ = (
        db.UniqueConstraint("analysis_id", "tile_name", name="uix_analysis_tile"),
    )
