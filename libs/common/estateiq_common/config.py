from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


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

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_development(self) -> bool:
        return self.environment == "development"
