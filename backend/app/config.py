"""Application settings, read from environment variables or a .env file."""

from typing import Literal
from urllib.parse import urlsplit

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# The development default of SECRET_KEY. The app refuses to start in production with it.
DEV_SECRET_KEY = "dev-only-insecure-secret-key-do-not-use-in-production"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # "production" turns on the startup checks in backend/app/startup_checks.py (a real
    # SECRET_KEY, Secure cookies, https origins) and turns off the API documentation pages.
    environment: Literal["development", "production"] = "development"
    # Keys the CSRF token derived from each session (HMAC-SHA256). At least 32 random characters
    # in production, e.g. python -c "import secrets; print(secrets.token_urlsafe(48))".
    secret_key: str = DEV_SECRET_KEY

    # SQLite for local development; set a PostgreSQL URL in deployment.
    database_url: str = "sqlite:///./cvere.db"

    # Self-hosted model served by Ollama. No external AI service is used.
    llm_base_url: str = "http://localhost:11434"
    llm_model: str = "qwen2.5:3b"
    # Longest answer to ask for, in tokens. Stops a small model that starts to repeat itself.
    llm_max_tokens: int = 1500
    # Extra attempts when the model server answers with a 5xx error (its runner restarts now and
    # then, for instance when memory is short).
    llm_server_retries: int = 2
    # Cache model answers on disk, keyed by model, prompt and temperature. Off for the server;
    # the evaluation harness turns it on.
    llm_cache: bool = False
    llm_cache_dir: str = "data/cache/llm"
    # Embedding model for the B1 baseline (evaluation/baselines); not used by the application.
    baseline_embed_model: str = "nomic-embed-text"

    # How the section agents turn evidence into levels: "holistic", "checklist" or "hybrid".
    assessment_mode: Literal["holistic", "checklist", "hybrid"] = "hybrid"
    # Dimensions per model call in checklist and hybrid mode; 0 puts a whole section in one call.
    # On the labelled set two per call ranked candidates better than a whole section per call
    # (evaluation/README.md), at about twice the number of calls.
    checklist_batch_size: int = 2

    # Credential verification (M5): "off" checks nothing, "offline" runs only the checks that need
    # no network, "online" also reads the public links the candidate gave and a few fixed public
    # APIs. The .env file or environment sets it; tests run with "off".
    verification_mode: Literal["off", "offline", "online"] = "online"
    # Optional; raises GitHub's hourly request limit. Sent to api.github.com only.
    github_token: str = ""
    http_cache_dir: str = "data/cache/http"
    # Minimum seconds between two requests to the same domain.
    http_rate_interval: float = 1.0
    # Refuse links whose host resolves to a private or local address.
    verification_resolve_hosts: bool = True

    # Start the two background workers with the app. The tests turn this off and run the queue
    # themselves.
    job_workers: bool = True
    # Seconds a job may spend running (not queued), per kind of job.
    job_timeout_parse: float = 900
    job_timeout_rubric: float = 900
    job_timeout_assess: float = 900
    job_timeout_verify: float = 300
    job_timeout_rank: float = 120
    job_timeout_interview_kit: float = 900
    job_timeout_expire_offers: float = 120
    job_timeout_retention_sweep: float = 600

    # Data retention (docs/privacy.md). The personal data of candidates who were not hired is
    # removed this many days after the job closed; a hired candidate's application is kept until
    # an admin archives it.
    retention_days_after_close: int = 180

    # Logins. The session cookie is Secure unless the request is to localhost; set this to true or
    # false to force it either way (the tests run over plain http on a made-up host name).
    cookie_secure: bool | None = None
    session_hours: float = 8
    login_max_failures: int = 5
    # Failed logins from one IP address in the window, whatever the email, before it is refused.
    login_max_failures_per_ip: int = 20
    login_window_minutes: float = 15

    # Where candidates open the site; used in the status links of interview invitations.
    public_base_url: str = "http://localhost:5173"

    # Decision packet (M8): how the interview mean and the CV level are mixed into one combined
    # level per dimension. Interviews count more because a structured interview shows what a
    # person can do; the CV still carries what the interview did not cover. See
    # agents/decision/packet.py.
    decision_interview_weight: float = 0.6
    decision_cv_weight: float = 0.4

    # Largest request body accepted, in bytes; a larger one gets 413. The CV limit is 5 MB, and
    # the rest of the application form is small.
    max_request_bytes: int = 6 * 1024 * 1024

    upload_dir: str = "data/uploads"
    # Offer letters (PDF), served only through the protected endpoints.
    offer_dir: str = "data/offers"
    # The front end's origins (scheme, host and port), as a JSON list. Only these may call the API
    # from a browser, with credentials (the session cookie). "*" is refused.
    cors_origins: list[str] = ["http://localhost:5173"]
    # The built front end (frontend/dist) to serve from this process, with its security headers.
    # Empty: the front end is served elsewhere (the Vite dev server in development).
    frontend_dist: str = ""

    @field_validator("cors_origins")
    @classmethod
    def _exact_origins(cls, origins: list[str]) -> list[str]:
        """Each entry must be an exact origin; a wildcard with credentials would let any site act
        as the logged-in user."""
        clean = []
        for origin in origins:
            origin = origin.strip().rstrip("/")
            parts = urlsplit(origin)
            if (
                "*" in origin
                or parts.scheme not in ("http", "https")
                or not parts.hostname
                or parts.path
                or parts.query
                or parts.fragment
                or parts.username
            ):
                raise ValueError(f"CORS_ORIGINS entry {origin!r} is not an exact http(s) origin")
            clean.append(origin)
        return clean


settings = Settings()
