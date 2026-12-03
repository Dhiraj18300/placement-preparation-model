"""Application configuration.

Values are read from environment variables so that no production secrets are
hard-coded in the repository. Copy ``.env.example`` to ``.env`` for local use.
"""
import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _bool_env(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


class Config:
    APP_NAME = "PlacementPro"

    SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-change-this-secret-key")

    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL",
        "mysql+pymysql://root:@127.0.0.1:3306/placement_portal?charset=utf8mb4",
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,
        "pool_recycle": 280,
    }

    # File uploads (stored under instance/uploads, never under static/)
    UPLOAD_FOLDER = str(BASE_DIR / "instance" / "uploads" / "resumes")
    MAX_CONTENT_LENGTH = int(os.getenv("MAX_CONTENT_LENGTH_MB", "5")) * 1024 * 1024
    ALLOWED_RESUME_EXTENSIONS = {"pdf", "docx"}

    # Sessions / cookies. The session interface appends ``_student`` or
    # ``_staff`` to this base name so each workspace keeps its own login.
    SESSION_COOKIE_NAME = "placementpro_session"
    PERMANENT_SESSION_LIFETIME = timedelta(
        hours=int(os.getenv("SESSION_LIFETIME_HOURS", "8"))
    )
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = _bool_env("SESSION_COOKIE_SECURE", False)
    # Remember-me is intentionally disabled: one shared remember cookie would
    # leak a login across the independent student and staff sessions.
    REMEMBER_COOKIE_NAME = "placementpro_remember_disabled"

    WTF_CSRF_ENABLED = True
    WTF_CSRF_TIME_LIMIT = None

    ITEMS_PER_PAGE = 12
    APTITUDE_GRACE_SECONDS = 45


class DevelopmentConfig(Config):
    DEBUG = True


class TestingConfig(Config):
    TESTING = True
    DEBUG = False
    SECRET_KEY = "testing-secret-key"
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    SQLALCHEMY_ENGINE_OPTIONS = {}
    WTF_CSRF_ENABLED = False
    SERVER_NAME = "localhost"
    UPLOAD_FOLDER = str(BASE_DIR / "instance" / "test-uploads")
    ITEMS_PER_PAGE = 5


class ProductionConfig(Config):
    DEBUG = False
    SESSION_COOKIE_SECURE = True


config = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}


def get_config(name: str | None = None):
    name = name or os.getenv("FLASK_ENV", "development")
    return config.get(name, DevelopmentConfig)
