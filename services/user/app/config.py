from functools import lru_cache

from estateiq_common.config import ServiceSettings


class Settings(ServiceSettings):
    service_name: str = "user-service"
    access_token_minutes: int = 15
    refresh_token_days: int = 14
    login_max_failures: int = 5
    login_lock_seconds: int = 900


@lru_cache
def get_settings() -> Settings:
    return Settings()
