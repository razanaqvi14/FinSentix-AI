from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./local.db"

    @field_validator("database_url")
    @classmethod
    def _use_psycopg_driver(cls, url):
        # Render and most hosts hand out postgres:// or postgresql:// URLs;
        # SQLAlchemy needs to be told to use psycopg 3.
        for prefix in ("postgres://", "postgresql://"):
            if url.startswith(prefix):
                return "postgresql+psycopg://" + url[len(prefix) :]
        return url
    max_upload_mb: int = 10
    # Shared secret the website sends in the X-API-Key header. Leave unset for
    # local development; set it wherever the API has a public URL.
    api_key: str | None = None
    # Browser origins allowed to call the API directly. Not needed when the
    # frontend proxies /api through Next.js (the default setup).
    cors_origins: list[str] = ["http://localhost:3000"]
    # Load the models in the background at startup so the first analysis
    # doesn't wait for them. Turned off in tests.
    preload_models: bool = True

    @property
    def max_upload_bytes(self):
        return self.max_upload_mb * 1024 * 1024


@lru_cache
def get_settings():
    return Settings()
