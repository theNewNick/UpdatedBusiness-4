import os

BASE_DIR = os.path.abspath(os.path.dirname(__file__))

class Config:
    # Step 5.8: cookie hardening (toggle AE_COOKIE_SECURE=1 only after HTTPS is live)
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = os.getenv("AE_COOKIE_SAMESITE", "Lax")
    SESSION_COOKIE_SECURE = os.getenv("AE_COOKIE_SECURE", "0") == "1"
    REMEMBER_COOKIE_SECURE = os.getenv("AE_COOKIE_SECURE", "0") == "1"

    # For local dev only. Override via environment variables in prod.
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-change-me")
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL",
        "sqlite:///" + os.path.join(BASE_DIR, "alphaedge.db"),
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Feature flags / placeholders
    ENABLE_NEWS_TICKER = True
