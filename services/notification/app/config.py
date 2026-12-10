from functools import lru_cache

from estateiq_common.config import ServiceSettings


class Settings(ServiceSettings):
    service_name: str = "notification-service"
    email_provider: str = "console"  # console | smtp
    email_from: str = "EstateIQ <no-reply@estateiq.demo>"
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_starttls: bool = False
    consumer_max_deliver: int = 5


@lru_cache
def get_settings() -> Settings:
    return Settings()
