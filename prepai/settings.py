"""Django settings for PrepAI."""

import logging
import os
import sys
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from django.contrib.messages import constants as message_constants
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent

_env_name = os.getenv("DJANGO_ENV", os.getenv("FLASK_ENV", "development")).lower()
_debug_env = os.getenv("DJANGO_DEBUG", os.getenv("FLASK_DEBUG", ""))
if _debug_env != "":
    DEBUG = _debug_env.strip().lower() in {"1", "true", "yes", "on"}
else:
    DEBUG = _env_name != "production"

TESTING = (
    "pytest" in sys.modules
    or (len(sys.argv) > 1 and sys.argv[1] == "test")
    or _env_name == "testing"
)

SECRET_KEY = (
    os.getenv("DJANGO_SECRET_KEY")
    or os.getenv("FLASK_SECRET_KEY")
    or os.getenv("SECRET_KEY")
)
if not SECRET_KEY:
    if not (DEBUG or TESTING):
        logger.warning(
            "DJANGO_SECRET_KEY is not set; using fallback key. "
            "Set DJANGO_SECRET_KEY in your environment variables."
        )
    SECRET_KEY = "django-insecure-prepai-fallback-key"

_raw_hosts = os.getenv("ALLOWED_HOSTS", "").strip()
_render_host = os.getenv("RENDER_EXTERNAL_HOSTNAME", "").strip()
_is_render = bool(os.getenv("RENDER") or _render_host)
if _raw_hosts:
    ALLOWED_HOSTS = [h.strip() for h in _raw_hosts.split(",") if h.strip()]
else:
    ALLOWED_HOSTS = ["localhost", "127.0.0.1", "testserver"]
    if _render_host:
        ALLOWED_HOSTS.append(_render_host)
    if _is_render:
        ALLOWED_HOSTS.append(".onrender.com")

_csrf_origins = os.getenv("CSRF_TRUSTED_ORIGINS", "").strip()
if _csrf_origins:
    CSRF_TRUSTED_ORIGINS = [o.strip() for o in _csrf_origins.split(",") if o.strip()]
else:
    CSRF_TRUSTED_ORIGINS = []
    if _render_host:
        CSRF_TRUSTED_ORIGINS.append(f"https://{_render_host}")
    if _is_render:
        CSRF_TRUSTED_ORIGINS.append("https://*.onrender.com")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "core",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    *(["whitenoise.middleware.WhiteNoiseMiddleware"] if not TESTING else []),
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "prepai.urls"
APPEND_SLASH = False

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "core.context_processors.globals_context",
            ],
        },
    },
]

WSGI_APPLICATION = "prepai.wsgi.application"
ASGI_APPLICATION = "prepai.asgi.application"


def _sqlite_config(path: Path | str) -> dict:
    return {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": str(path),
    }


def _parse_database_url(raw_url: str, fallback_on_unreachable: bool = True) -> dict:
    raw = (raw_url or "").strip()
    if not raw or ("<" in raw and ">" in raw):
        return _sqlite_config(BASE_DIR / "db.sqlite3")

    parsed = urlparse(raw)
    scheme = (parsed.scheme or "").lower()

    if scheme.startswith("sqlite"):
        db_path = unquote(parsed.path or "").lstrip("/")
        if not db_path or db_path == ":memory:":
            return _sqlite_config(":memory:")
        return _sqlite_config(BASE_DIR / db_path)

    if scheme.startswith("mysql"):
        qs = parse_qs(parsed.query)
        charset = qs.get("charset", ["utf8mb4"])[0]
        host = parsed.hostname or "localhost"
        port = parsed.port or 3306
        user = unquote(parsed.username or "root")
        password = unquote(parsed.password or "")
        name = unquote((parsed.path or "").lstrip("/"))

        if fallback_on_unreachable:
            try:
                import pymysql

                conn = pymysql.connect(
                    host=host,
                    port=port,
                    user=user,
                    password=password,
                    database=name,
                    charset=charset,
                    connect_timeout=2,
                )
                conn.close()
            except Exception as exc:
                logger.warning(
                    "Primary MySQL connection failed (%s). Falling back to local SQLite.",
                    exc,
                )
                return _sqlite_config(BASE_DIR / "db.sqlite3")

        return {
            "ENGINE": "django.db.backends.mysql",
            "NAME": name,
            "USER": user,
            "PASSWORD": password,
            "HOST": host,
            "PORT": str(port),
            "CONN_MAX_AGE": 280,
            "CONN_HEALTH_CHECKS": True,
            "OPTIONS": {
                "charset": charset,
                "init_command": "SET sql_mode='STRICT_TRANS_TABLES'",
            },
        }

    return _sqlite_config(BASE_DIR / "db.sqlite3")


if TESTING:
    test_db_url = os.getenv("TEST_DATABASE_URL", "").strip()
    if test_db_url:
        DATABASES = {"default": _parse_database_url(test_db_url, fallback_on_unreachable=True)}
    else:
        DATABASES = {"default": _sqlite_config(":memory:")}
else:
    DATABASES = {
        "default": _parse_database_url(os.getenv("DATABASE_URL", ""), fallback_on_unreachable=True)
    }

AUTH_USER_MODEL = "core.User"
LOGIN_URL = "/auth"
LOGIN_REDIRECT_URL = "/dashboard"
LOGOUT_REDIRECT_URL = "/"

PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.BCryptSHA256PasswordHasher",
    "django.contrib.auth.hashers.ScryptPasswordHasher",
]

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 6}},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}
if DEBUG or TESTING:
    STORAGES["staticfiles"] = {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Session & Cookie Security
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_AGE = 7 * 24 * 60 * 60
SESSION_COOKIE_SECURE = not DEBUG and not TESTING
CSRF_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SECURE = not DEBUG and not TESTING
DATA_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024  # 2 MB
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_BROWSER_XSS_FILTER = True
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"

# Flash Message CSS Classes
MESSAGE_TAGS = {
    message_constants.DEBUG: "info",
    message_constants.INFO: "info",
    message_constants.SUCCESS: "success",
    message_constants.WARNING: "warning",
    message_constants.ERROR: "error",
}

# AI Service Configuration
AI_API_KEY = os.getenv("AI_API_KEY", "")
AI_MODEL = os.getenv("AI_MODEL", "gemini-3.1-flash-lite")
