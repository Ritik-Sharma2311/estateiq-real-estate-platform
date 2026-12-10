from functools import lru_cache

from estateiq_common.config import ServiceSettings


class Settings(ServiceSettings):
    service_name: str = "property-service"

    storage_backend: str = "local"  # local | s3
    media_root: str = "./media"
    media_base_url: str = "/media"
    s3_endpoint_url: str = "http://localhost:9000"
    s3_bucket: str = "estateiq-media"
    s3_access_key: str = "estateiq"
    s3_secret_key: str = "estateiq-secret"
    s3_region: str = "us-east-1"
    s3_public_base_url: str = "http://localhost:9000/estateiq-media"
    max_upload_bytes: int = 5_000_000

    search_cache_ttl: int = 60
    detail_cache_ttl: int = 300

    xai_api_key: str = ""
    xai_base_url: str = "https://api.x.ai/v1"
    xai_model: str = "grok-3-mini"
    llm_timeout_seconds: float = 8.0


@lru_cache
def get_settings() -> Settings:
    return Settings()
