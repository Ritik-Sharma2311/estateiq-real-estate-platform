from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _strip_driver(url: str) -> str:
    for prefix in ("postgresql+asyncpg://", "postgresql+psycopg://", "postgresql://", "postgres://"):
        if url.startswith(prefix):
            return url[len(prefix) :]
    return url


def _asyncpg_query(rest: str) -> str:
    """asyncpg takes `ssl=`, not libpq's `sslmode=`, and has no channel_binding option."""
    base, sep, query = rest.partition("?")
    if not sep:
        return rest
    params = []
    for part in query.split("&"):
        key, _, value = part.partition("=")
        if key == "channel_binding":
            continue
        params.append(f"ssl={value}" if key == "sslmode" else part)
    return base + ("?" + "&".join(params) if params else "")


def async_database_url(url: str) -> str:
    """Accept any PostgreSQL URL form (hosting providers hand out postgres://) and return the asyncpg one."""
    url = url.strip().strip("'\"").strip()
    if "://" not in url or not url.startswith("postgres"):
        return url
    return "postgresql+asyncpg://" + _asyncpg_query(_strip_driver(url))


def sync_database_url(url: str) -> str:
    """Same, for Alembic (psycopg driver)."""
    url = url.strip().strip("'\"").strip()
    return url if "://" not in url or not url.startswith("postgres") else "postgresql+psycopg://" + _strip_driver(url)


class ServiceSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    service_name: str = "service"
    environment: str = "development"
    log_level: str = "INFO"

    database_url: str
    db_pool_size: int = 10
    db_max_overflow: int = 10
    db_echo: bool = False
    slow_query_ms: int = 200

    redis_url: str = "redis://localhost:6379/0"
    nats_url: str = "nats://localhost:4222"

    jwt_secret: str = Field(min_length=16)
    jwt_algorithm: str = "HS256"

    cors_origins: str = "http://localhost:5173,http://localhost:8080"
    max_body_bytes: int = 1_000_000

    @field_validator("database_url")
    @classmethod
    def _normalise_database_url(cls, value: str) -> str:
        return async_database_url(value)

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_development(self) -> bool:
        return self.environment == "development"
