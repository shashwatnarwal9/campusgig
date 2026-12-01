"""Application configuration, driven entirely by environment variables."""

from functools import lru_cache
from typing import Literal

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Sentinel value. The app refuses to boot in production while this is in use.
DEFAULT_AUTH_SECRET = "dev-only-insecure-secret-change-me"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore", case_sensitive=False
    )

    environment: str = "development"
    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/campusgig"
    auth_secret: str = DEFAULT_AUTH_SECRET
    frontend_url: str = "http://localhost:5173"
    api_v1_prefix: str = "/api/v1"

    # Institutional access
    allowed_email_domain: str = "thapar.edu"

    # Session
    session_cookie_name: str = "campusgig_session"
    session_ttl_minutes: int = 60 * 24 * 7

    # Login lockout
    login_max_failures: int = 10
    login_lockout_minutes: int = 15

    # Uploaded avatars and resumes
    media_root: str = "media"
    max_avatar_bytes: int = 2 * 1024 * 1024
    max_resume_bytes: int = 5 * 1024 * 1024

    # Deliverables: a private object store, reached only through signed URLs.
    # Never under media_root, which is served publicly.
    deliverable_root: str = "deliverables"
    max_deliverable_bytes: int = 25 * 1024 * 1024
    signed_url_ttl_seconds: int = 300

    # Contract lifecycle (SRS Figure 3.1)
    confirmation_window_hours: int = 72
    max_revisions: int = 2

    # Timeout sweeper: confirmation windows and missed delivery deadlines
    sweeper_enabled: bool = True
    sweeper_interval_seconds: int = 60
    # Serverless hosts have no long-lived process for the background thread.
    # With this on, a request runs a sweep pass when the last one in this
    # process is older than SWEEPER_INTERVAL_SECONDS (row locks keep it safe).
    sweeper_on_request: bool = False
    # Bearer token the scheduler sends to the sweep endpoint (Vercel Cron sends
    # CRON_SECRET). Unset disables the endpoint.
    cron_secret: str | None = None

    # Where uploaded files live. "local": MEDIA_ROOT and DELIVERABLE_ROOT on
    # disk (one process). "database": the stored_files table, shared by every
    # instance and kept across redeploys.
    storage_backend: Literal["local", "database"] = "local"

    # Razorpay (real UPI top-ups). Unset key id keeps the simulated top-up.
    # The key id is public; the secrets never leave the server.
    razorpay_key_id: str | None = None
    razorpay_key_secret: str | None = None
    razorpay_webhook_secret: str | None = None

    # "null" opens a connection per request and closes it after, which suits
    # serverless functions behind a connection pooler (PgBouncer, Neon).
    database_pool: Literal["default", "null"] = "default"

    @field_validator("database_url")
    @classmethod
    def _psycopg_driver(cls, value: str) -> str:
        """Hosting providers hand out postgres:// or postgresql:// URLs; SQLAlchemy
        needs the driver named, and this project uses psycopg 3."""
        for prefix in ("postgres://", "postgresql://"):
            if value.startswith(prefix):
                return "postgresql+psycopg://" + value.removeprefix(prefix)
        return value

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.frontend_url.split(",") if origin.strip()]

    @model_validator(mode="after")
    def _production_guards(self) -> "Settings":
        if self.is_production and self.auth_secret == DEFAULT_AUTH_SECRET:
            raise ValueError("AUTH_SECRET must be set to a unique value in production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
