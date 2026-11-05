"""Refuse to start in production with an unsafe configuration (OWASP A02, A05, A07).

With ENVIRONMENT=production the app does not start while any of these holds:

- SECRET_KEY is empty, the development default, shorter than 32 characters or a well-known
  placeholder;
- DATABASE_URL carries a well-known default password;
- the session cookie is forced to be sent without Secure (COOKIE_SECURE=false);
- PUBLIC_BASE_URL or a CORS origin is plain http or points at localhost.

In development nothing is checked, so the defaults in .env.example work as they are.
"""

from urllib.parse import urlsplit

from .config import DEV_SECRET_KEY, Settings

MIN_SECRET_LENGTH = 32
PLACEHOLDERS = {"", "changeme", "change-me", "secret", "secret-key", "password", "default"}
DEFAULT_DB_PASSWORDS = {"cvere", "postgres", "password", "changeme", "admin", "root", "secret"}
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


def _is_local_or_plain(url: str) -> bool:
    parts = urlsplit(url)
    return parts.scheme != "https" or (parts.hostname or "") in LOCAL_HOSTS


def production_problems(config: Settings) -> list[str]:
    """Every reason the configuration is not fit for production; empty when it is."""
    if config.environment != "production":
        return []
    problems = []
    key = config.secret_key.strip()
    if key == DEV_SECRET_KEY or key.lower() in PLACEHOLDERS:
        problems.append("SECRET_KEY is empty or the development default; set a random value")
    elif len(key) < MIN_SECRET_LENGTH:
        problems.append(f"SECRET_KEY must be at least {MIN_SECRET_LENGTH} characters")
    password = urlsplit(config.database_url).password
    if password is not None and password.lower() in DEFAULT_DB_PASSWORDS:
        problems.append("DATABASE_URL uses a default password")
    if config.cookie_secure is False:
        problems.append("COOKIE_SECURE=false sends the session cookie over plain http")
    if _is_local_or_plain(config.public_base_url):
        problems.append("PUBLIC_BASE_URL must be an https address that is not localhost")
    for origin in config.cors_origins:
        if _is_local_or_plain(origin):
            problems.append(f"CORS_ORIGINS entry {origin} must be https and not localhost")
    return problems


def check_production(config: Settings) -> None:
    problems = production_problems(config)
    if problems:
        raise RuntimeError(
            "Refusing to start in production: " + "; ".join(problems) + " (see .env.example)"
        )
