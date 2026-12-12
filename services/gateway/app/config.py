from functools import lru_cache

from estateiq_common.config import ServiceSettings


class Settings(ServiceSettings):
    service_name: str = "api-gateway"
    database_url: str = ""
    property_url: str = "http://localhost:8001"
    user_url: str = "http://localhost:8002"
    enquiry_url: str = "http://localhost:8003"
    notification_url: str = "http://localhost:8004"
    upstream_timeout_seconds: float = 25.0  # a spoken turn is speech-to-text + model + text-to-speech
    rate_limit_per_minute: int = 300
    trust_forwarded_for: bool = True
    max_body_bytes: int = 1_000_000
    upload_max_bytes: int = 6_000_000
    static_dir: str = ""  # when set, the gateway also serves the built frontend (single-service deployments)


@lru_cache
def get_settings() -> Settings:
    return Settings()
