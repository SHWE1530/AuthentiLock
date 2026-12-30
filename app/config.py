import os
from datetime import timedelta
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
INSTANCE_DIR = os.path.join(BASE_DIR, "instance")


def _default_sqlite_uri(filename: str = "authentilock.db") -> str:
    db_path = os.path.join(INSTANCE_DIR, filename).replace("\\", "/")
    return f"sqlite:///{db_path}"


class BaseConfig:
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-authentilock-insecure-key-change-me")
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        "connect_args": {"check_same_thread": False, "timeout": 30}
    }

    # Session & CSRF
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    REMEMBER_COOKIE_DURATION = timedelta(days=7)
    WTF_CSRF_TIME_LIMIT = 3600

    # Uploads stored inside persistent instance dir for Docker compatibility
    UPLOAD_FOLDER = os.environ.get(
        "UPLOAD_FOLDER", os.path.join(INSTANCE_DIR, "uploads")
    )
    GENERATED_FOLDER = os.environ.get(
        "GENERATED_FOLDER", os.path.join(INSTANCE_DIR, "generated")
    )
    MAX_CONTENT_LENGTH = 8 * 1024 * 1024  # 8 MB max upload
    ALLOWED_EXTENSIONS = {"pdf", "png", "jpg", "jpeg"}

    # Demo & App Settings
    DEMO_MODE = os.environ.get("DEMO_MODE", "true").lower() in ("1", "true", "yes")
    DEMO_PASSWORD = os.environ.get("DEMO_PASSWORD", "DemoPass@2026")
    APP_BASE_URL = os.environ.get("APP_BASE_URL", "http://localhost:5000")

    # Optional SMTP
    MAIL_SERVER = os.environ.get("MAIL_SERVER", "")
    MAIL_PORT = int(os.environ.get("MAIL_PORT", 587))
    MAIL_USERNAME = os.environ.get("MAIL_USERNAME", "")
    MAIL_PASSWORD = os.environ.get("MAIL_PASSWORD", "")
    MAIL_USE_TLS = os.environ.get("MAIL_USE_TLS", "true").lower() in ("1", "true", "yes")

    # Verification throttling
    VERIFY_RATE_LIMIT_MAX = int(os.environ.get("VERIFY_RATE_LIMIT_MAX", 15))
    VERIFY_RATE_LIMIT_WINDOW_MIN = int(os.environ.get("VERIFY_RATE_LIMIT_WINDOW_MIN", 10))


class DevelopmentConfig(BaseConfig):
    DEBUG = True
    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL") or _default_sqlite_uri(
        "authentilock.db"
    )


class TestingConfig(BaseConfig):
    TESTING = True
    WTF_CSRF_ENABLED = False
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    DEMO_MODE = True
    DEMO_PASSWORD = "TestDemoPass@2026"


class ProductionConfig(BaseConfig):
    DEBUG = False
    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL") or _default_sqlite_uri(
        "authentilock.db"
    )
    SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "false").lower() in (
        "1",
        "true",
        "yes",
    )


CONFIG_MAP = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}
