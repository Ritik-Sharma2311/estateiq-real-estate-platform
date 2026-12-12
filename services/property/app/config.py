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
    # Fast model used when the main one is rate limited (any OpenAI-compatible provider, e.g. Groq).
    llm_fallback_model: str = "openai/gpt-oss-20b"
    llm_reasoning_effort: str = "low"  # only used by reasoning models such as gpt-oss

    # Sales assistant ("Maya"): voice through Deepgram, leads go to the Enquiry service.
    deepgram_api_key: str = ""
    deepgram_base_url: str = "https://api.deepgram.com"
    deepgram_stt_model: str = "nova-3"
    deepgram_tts_model: str = "aura-asteria-en"  # Aura 1: the whole reply in ~0.4s; Aura 2 streams at playback speed
    deepgram_language: str = "en-IN"
    enquiry_service_url: str = "http://localhost:8003"
    whatsapp_number: str = ""  # digits only, e.g. 919876543210; the "chat on WhatsApp" button hides without it


@lru_cache
def get_settings() -> Settings:
    return Settings()
