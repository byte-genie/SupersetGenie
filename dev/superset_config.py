"""Development only. Bind the local key to one Superset account."""
import os
import secrets
from pathlib import Path

home = Path("/app/superset_home")
if os.environ.get("SUPERSET_SECRET_KEY"):
    SECRET_KEY = os.environ["SUPERSET_SECRET_KEY"]
else:
    secret = home / "genie_secret"
    if not secret.exists():
        secret.write_text(secrets.token_hex(48))
    SECRET_KEY = secret.read_text()

raw_db_url = os.environ.get("DATABASE_URL", "").strip()
if raw_db_url:
    if raw_db_url.startswith("postgres://"):
        raw_db_url = "postgresql+psycopg2://" + raw_db_url[len("postgres://"):]
    elif raw_db_url.startswith("postgresql://"):
        raw_db_url = "postgresql+psycopg2://" + raw_db_url[len("postgresql://"):]
    SQLALCHEMY_DATABASE_URI = raw_db_url
FEATURE_FLAGS = {"ENABLE_EXTENSIONS": True}
LOCAL_EXTENSIONS = ["/app/extension"]
ENABLE_PROXY_FIX = True
if os.environ.get("SUPERSET_PROXY_HTTPS", "").lower() in {"1", "true", "yes"}:
    PREFERRED_URL_SCHEME = "https"
    SESSION_COOKIE_SAMESITE = "Lax"
    WTF_CSRF_SSL_STRICT = False
BYTEGENIE_API_URL = os.environ["BYTEGENIE_API_URL"]
BYTEGENIE_APP_URL = os.environ.get("BYTEGENIE_APP_URL", "https://app.byte-genie.com")
BYTEGENIE_API_KEYS = {"admin": os.environ.get("BYTEGENIE_API_KEY", "")}
