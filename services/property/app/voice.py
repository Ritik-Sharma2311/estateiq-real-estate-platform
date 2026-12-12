"""Deepgram speech-to-text and text-to-speech, used for the browser "call".

Speech-to-text (STT) turns the customer's recorded words into text; text-to-speech (TTS) turns Maya's
reply into audio. Both are plain HTTPS calls, so no extra libraries are needed.
"""

import logging
from dataclasses import dataclass

import httpx

from app.config import Settings

log = logging.getLogger("voice")


class VoiceError(Exception):
    pass


@dataclass
class Speech:
    audio: bytes
    mime: str


class DeepgramClient:
    def __init__(self, settings: Settings, http: httpx.AsyncClient | None = None) -> None:
        self.settings = settings
        self.http = http or httpx.AsyncClient(timeout=15)

    @property
    def configured(self) -> bool:
        return bool(self.settings.deepgram_api_key)

    @property
    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Token {self.settings.deepgram_api_key}"}

    async def transcribe(self, audio: bytes, content_type: str, keyterms: list[str] | None = None) -> str:
        try:
            response = await self.http.post(
                f"{self.settings.deepgram_base_url}/v1/listen",
                params=[
                    ("model", self.settings.deepgram_stt_model),
                    ("language", self.settings.deepgram_language),
                    ("smart_format", "true"),
                    ("punctuate", "true"),
                    *[("keyterm", term) for term in (keyterms or [])],
                ],
                headers={**self._headers, "Content-Type": content_type or "audio/webm"},
                content=audio,
            )
            response.raise_for_status()
            return str(response.json()["results"]["channels"][0]["alternatives"][0]["transcript"]).strip()
        except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
            log.warning("deepgram stt failed", extra={"error": str(exc)[:200]})
            raise VoiceError("Could not understand the audio") from exc

    async def speak(self, text: str) -> Speech:
        try:
            response = await self.http.post(
                f"{self.settings.deepgram_base_url}/v1/speak",
                params={"model": self.settings.deepgram_tts_model, "encoding": "mp3"},
                headers={**self._headers, "Content-Type": "application/json"},
                json={"text": text[:900]},
            )
            response.raise_for_status()
            return Speech(response.content, "audio/mpeg")
        except httpx.HTTPError as exc:
            log.warning("deepgram tts failed", extra={"error": str(exc)[:200]})
            raise VoiceError("Could not generate speech") from exc

    async def aclose(self) -> None:
        await self.http.aclose()
