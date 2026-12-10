from functools import lru_cache

from estateiq_common.config import ServiceSettings


class Settings(ServiceSettings):
    service_name: str = "enquiry-service"
    property_service_url: str = "http://localhost:8001"
    property_timeout_seconds: float = 3.0


@lru_cache
def get_settings() -> Settings:
    return Settings()
