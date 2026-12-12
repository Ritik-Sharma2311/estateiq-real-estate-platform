"""Smart Search: turns a free-text request into structured listing filters.

A hosted Grok model (xAI chat-completions API) does the interpretation. If no key is configured, the
call fails, or the output does not validate, a deterministic rules parser answers instead so the
feature never goes down with the provider. Every attempt is recorded in `llm_usage`.
"""

import json
import logging
import re
import time
from decimal import Decimal

import httpx
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import Settings
from app.models import LlmUsage
from app.places import PlaceIndex, as_index, unknown_place_phrases, unsupported_notes
from app.schemas import SmartSearchFilters, SmartSearchResponse

log = logging.getLogger("smart-search")

SYSTEM_PROMPT = """You convert a home-search request for an Indian real-estate website into JSON filters.
Reply with ONE JSON object and nothing else, using exactly these keys:
- listing_type: "SALE", "RENT" or null
- property_type: array of APARTMENT, VILLA, INDEPENDENT_HOUSE, BUILDER_FLOOR, PLOT, STUDIO
- bedrooms: array of integers (BHK counts)
- min_price, max_price: numbers in INR or null (1 lakh = 100000, 1 crore = 10000000; rent is INR per month)
- locality: array of slugs chosen ONLY from: {slugs}
- furnishing_status: "UNFURNISHED", "SEMI_FURNISHED", "FURNISHED" or null
- q: short free-text keywords not covered above, or null
- summary: a plain description of the filters, max 140 characters
Never invent localities. Use null or [] for anything the request does not specify."""

UNITS = {
    "cr": 10_000_000,
    "crore": 10_000_000,
    "crores": 10_000_000,
    "l": 100_000,
    "lac": 100_000,
    "lacs": 100_000,
    "lakh": 100_000,
    "lakhs": 100_000,
    "k": 1_000,
    "thousand": 1_000,
}
_NUM = r"(\d+(?:\.\d+)?)\s*(cr|crores?|lakhs?|lacs?|l|k|thousand)?"
_PROPERTY_WORDS = [
    (r"\bvillas?\b", "VILLA"),
    (r"\b(apartments?|flats?)\b", "APARTMENT"),
    (r"\b(independent house|house)\b", "INDEPENDENT_HOUSE"),
    (r"\bbuilder floors?\b", "BUILDER_FLOOR"),
    (r"\b(plots?|land)\b", "PLOT"),
    (r"\bstudios?\b", "STUDIO"),
]


def _amount(number: str, unit: str | None, default_unit: int = 1) -> Decimal:
    return Decimal(number) * (UNITS.get(unit or "", default_unit))


def parse_with_rules(text: str, localities: "list[tuple[str, str]] | PlaceIndex") -> SmartSearchFilters:
    t = " " + text.lower().strip() + " "
    f = SmartSearchFilters()
    if re.search(r"\b(rent|rental|lease|renting)\b", t):
        f.listing_type = "RENT"
    elif re.search(r"\b(buy|sale|purchase|own)\b", t):
        f.listing_type = "SALE"

    f.bedrooms = sorted({int(n) for n in re.findall(r"(\d)\s*-?\s*(?:bhk|bed(?:room)?s?)\b", t) if int(n) <= 10})
    for pattern, kind in _PROPERTY_WORDS:
        if re.search(pattern, t) and kind not in f.property_type:
            f.property_type.append(kind)

    if m := re.search(rf"between\s+{_NUM}\s+(?:and|to)\s+{_NUM}", t) or re.search(
        rf"\b{_NUM}\s*(?:-|to)\s*{_NUM}\b(?!\s*bhk)", t
    ):
        lo_n, lo_u, hi_n, hi_u = m.groups()
        lo_u = lo_u or hi_u
        f.min_price, f.max_price = _amount(lo_n, lo_u), _amount(hi_n, hi_u)
    else:
        if m := re.search(
            rf"(?:under|below|upto|up to|less than|within|max(?:imum)?|budget(?: of)?)\s*(?:rs\.?|inr|₹)?\s*{_NUM}", t
        ):
            f.max_price = _amount(m.group(1), m.group(2))
        if m := re.search(rf"(?:above|over|more than|at least|min(?:imum)?|starting)\s*(?:rs\.?|inr|₹)?\s*{_NUM}", t):
            f.min_price = _amount(m.group(1), m.group(2))

    f.locality, _ = as_index(localities).find_in_text(text)

    if re.search(r"\bunfurnished\b", t):
        f.furnishing_status = "UNFURNISHED"
    elif re.search(r"\bsemi[- ]furnished\b", t):
        f.furnishing_status = "SEMI_FURNISHED"
    elif re.search(r"\b(fully[- ])?furnished\b", t):
        f.furnishing_status = "FURNISHED"
    return f


def describe(f: SmartSearchFilters) -> str:
    parts: list[str] = []
    if f.bedrooms:
        parts.append("/".join(str(b) for b in f.bedrooms) + " BHK")
    if f.property_type:
        parts.append(", ".join(p.replace("_", " ").title() for p in f.property_type))
    if f.listing_type:
        parts.append("for " + ("rent" if f.listing_type == "RENT" else "sale"))
    if f.locality:
        parts.append("in " + ", ".join(s.replace("-", " ").title() for s in f.locality))
    if f.min_price and f.max_price:
        parts.append(f"₹{f.min_price:,.0f}–₹{f.max_price:,.0f}")
    elif f.max_price:
        parts.append(f"up to ₹{f.max_price:,.0f}")
    elif f.min_price:
        parts.append(f"from ₹{f.min_price:,.0f}")
    if f.furnishing_status:
        parts.append(f.furnishing_status.replace("_", " ").lower())
    return " ".join(parts) or "All listings"


class GrokClient:
    def __init__(self, settings: Settings, http: httpx.AsyncClient | None = None) -> None:
        self.settings = settings
        self.http = http or httpx.AsyncClient(timeout=settings.llm_timeout_seconds)

    @property
    def configured(self) -> bool:
        return bool(self.settings.xai_api_key)

    def _extra(self, model: str) -> dict:
        """Reasoning models (e.g. gpt-oss on Groq) think before answering; keep that short so replies stay fast."""
        return {"reasoning_effort": self.settings.llm_reasoning_effort} if "gpt-oss" in model else {}

    async def complete_json(self, system: str, user: str) -> tuple[dict, dict]:
        response = await self.http.post(
            f"{self.settings.xai_base_url}/chat/completions",
            headers={"Authorization": f"Bearer {self.settings.xai_api_key}"},
            json={
                "model": self.settings.xai_model,
                "temperature": 0,
                "max_tokens": 600,
                **self._extra(self.settings.xai_model),
                "response_format": {"type": "json_object"},
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            },
        )
        response.raise_for_status()
        body = response.json()
        content = body["choices"][0]["message"]["content"]
        return json.loads(content), body.get("usage", {})

    async def complete_text(self, system: str, user: str, max_tokens: int = 350) -> tuple[str, dict]:
        response = await self.http.post(
            f"{self.settings.xai_base_url}/chat/completions",
            headers={"Authorization": f"Bearer {self.settings.xai_api_key}"},
            json={
                "model": self.settings.xai_model,
                "temperature": 0.2,
                "max_tokens": max(max_tokens, 400) if "gpt-oss" in self.settings.xai_model else max_tokens,
                **self._extra(self.settings.xai_model),
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            },
        )
        response.raise_for_status()
        body = response.json()
        return str(body["choices"][0]["message"]["content"]).strip(), body.get("usage", {})

    async def chat(
        self, messages: list[dict], tools: list[dict] | None = None, *, model: str | None = None, max_tokens: int = 300
    ) -> tuple[dict, dict]:
        """One chat-completions round, optionally with tools. Returns (assistant message, usage)."""
        payload: dict = {
            "model": model or self.settings.xai_model,
            "temperature": 0.2,
            "max_tokens": max(max_tokens, 500) if "gpt-oss" in (model or self.settings.xai_model) else max_tokens,
            "messages": messages,
            **self._extra(model or self.settings.xai_model),
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        response = await self.http.post(
            f"{self.settings.xai_base_url}/chat/completions",
            headers={"Authorization": f"Bearer {self.settings.xai_api_key}"},
            json=payload,
        )
        response.raise_for_status()
        body = response.json()
        return body["choices"][0]["message"], body.get("usage", {})

    async def aclose(self) -> None:
        await self.http.aclose()


class SmartSearchService:
    def __init__(self, settings: Settings, client: GrokClient, sessionmaker: async_sessionmaker[AsyncSession]) -> None:
        self.settings = settings
        self.client = client
        self.sessionmaker = sessionmaker

    async def interpret(self, text: str, localities: "list[tuple[str, str]] | PlaceIndex") -> SmartSearchResponse:
        started = time.perf_counter()
        usage: dict = {}
        error: str | None = None
        index = as_index(localities)
        slugs = set(index.all_slugs)
        filters: SmartSearchFilters | None = None
        summary = ""
        if self.client.configured:
            try:
                raw, usage = await self.client.complete_json(SYSTEM_PROMPT.format(slugs=", ".join(sorted(slugs))), text)
                summary = str(raw.pop("summary", ""))[:140]
                filters = SmartSearchFilters.model_validate(raw)
                filters.locality = [s for s in index.resolve(filters.locality).slugs if s in slugs]
                filters.bedrooms = [b for b in filters.bedrooms if 0 <= b <= 10]
            except (httpx.HTTPError, ValidationError, ValueError, KeyError, IndexError) as exc:
                error = f"{type(exc).__name__}: {exc}"[:300]
                log.warning("model call failed, using rules parser", extra={"error": error})
                filters = None
        else:
            error = "not_configured"

        source = "model"
        if filters is None:
            source = "rules"
            filters = parse_with_rules(text, index)
            summary = describe(filters)
        # Place names are matched in code, not trusted to the model: what the user typed wins over its guess.
        in_text, rest = index.find_in_text(text)
        unknown = unknown_place_phrases(rest, text)
        if in_text:
            filters.locality = in_text
        elif unknown:
            filters.locality = []
        if source == "model" and (not summary or unknown):
            summary = describe(filters)
        if unknown:
            summary = f"{summary} in {', '.join(unknown)}".strip()

        latency_ms = int((time.perf_counter() - started) * 1000)
        await self._record(source, usage, latency_ms, error)
        return SmartSearchResponse(
            filters=filters, source=source, summary=summary, unknown_locations=unknown, notes=unsupported_notes(text)
        )

    async def _record(self, source: str, usage: dict, latency_ms: int, error: str | None) -> None:
        try:
            async with self.sessionmaker() as session, session.begin():
                session.add(
                    LlmUsage(
                        feature="smart_search",
                        model=self.settings.xai_model,
                        outcome="ok" if source == "model" else "fallback",
                        prompt_tokens=int(usage.get("prompt_tokens", 0)),
                        completion_tokens=int(usage.get("completion_tokens", 0)),
                        total_tokens=int(usage.get("total_tokens", 0)),
                        latency_ms=latency_ms,
                        error=error,
                    )
                )
        except Exception as exc:  # noqa: BLE001 - usage logging must never break search
            log.error("usage logging failed", extra={"error": str(exc)})
