"""AI features that sit on top of the listing data.

* ``ask``          - retrieval-augmented Q&A about ONE listing, with numbered citations.
* ``price_check``  - deterministic comparable-sales statistics, narrated by the model when available.
* ``enquiry_assist`` - summary and reply draft for an agent (the lead score is computed by the enquiry service).

Retrieval is lexical (BM25 over a handful of short chunks built from the database), so it needs no embedding
service or vector store. Every model answer is checked before it is returned (it must cite real sources, and
the price verdict is computed by code, never by the model); when the model is missing, slow or ungrounded the
deterministic path answers instead, and every attempt is logged to ``llm_usage``.
"""

import json
import logging
import math
import re
import statistics
import time
from collections import Counter
from dataclasses import dataclass
from decimal import Decimal

import httpx
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import Settings
from app.llm import GrokClient
from app.models import LlmUsage
from app.schemas import (
    AskResponse,
    Citation,
    Comparable,
    EnquiryAssistRequest,
    EnquiryAssistResponse,
    PriceCheckResponse,
    PropertyDetail,
)

log = logging.getLogger("assistant")

NO_INFO = "I don't have that information in this listing."
MIN_COMPARABLES = 3
RADIUS_M = 5000

# ---- retrieval ------------------------------------------------------------------------------------
STOPWORDS = frozenset(
    "a an and are as at be been but by can could did do does for from get give has have how i if in is it its me my "
    "of on or please should so tell that the their there these this those to us was we what when where which who will "
    "with would you your about any much many there's whats".split()
)
# Words people use -> the word the listing text uses. Kept small and obvious on purpose.
SYNONYMS = {
    "flat": "apartment",
    "bhk": "bedroom",
    "bedrooms": "bedroom",
    "bed": "bedroom",
    "beds": "bedroom",
    "baths": "bathroom",
    "bathrooms": "bathroom",
    "washroom": "bathroom",
    "toilet": "bathroom",
    "sqft": "area",
    "size": "area",
    "sq": "area",
    "carpet": "area",
    "square": "area",
    "cost": "price",
    "costs": "price",
    "pricing": "price",
    "expensive": "market",
    "cheap": "market",
    "rent": "price",
    "rental": "price",
    "afford": "price",
    "overpriced": "market",
    "fair": "market",
    "worth": "market",
    "furnished": "furnishing",
    "unfurnished": "furnishing",
    "furniture": "furnishing",
    "semi": "furnishing",
    "gym": "gymnasium",
    "fitness": "gymnasium",
    "pool": "swimming",
    "lift": "elevator",
    "parking": "park",
    "garage": "park",
    "car": "park",
    "security": "guard",
    "cctv": "guard",
    "gated": "guard",
    "address": "location",
    "located": "location",
    "locality": "location",
    "city": "location",
    "where": "location",
    "agent": "agent",
    "broker": "agent",
    "owner": "agent",
    "seller": "agent",
    "contact": "agent",
    "listed": "agent",
    "popular": "views",
    "viewed": "views",
    "available": "status",
    "availability": "status",
    "sold": "status",
    "market": "market",
    "comparable": "market",
    "comparables": "market",
    "average": "market",
    "median": "market",
}


def tokenize(text_: str) -> list[str]:
    out: list[str] = []
    for word in re.findall(r"[a-z0-9]+", text_.lower()):
        if word in STOPWORDS:
            continue
        word = SYNONYMS.get(word, word)
        if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
            word = word[:-1]
        word = SYNONYMS.get(word, word)
        out.append(word)
    return out


@dataclass(frozen=True)
class Chunk:
    label: str
    text: str
    keywords: str = ""  # topic words matched in addition to the text (e.g. "price cost" for the pricing chunk)

    @property
    def tokens(self) -> list[str]:
        return tokenize(f"{self.label} {self.text} {self.keywords}")


def _money(value: Decimal | float, listing_type: str = "SALE") -> str:
    v = float(value)
    if listing_type == "RENT":
        return f"₹{v:,.0f} per month"
    if v >= 1e7:
        return f"₹{v / 1e7:.2f} crore"
    if v >= 1e5:
        return f"₹{v / 1e5:.2f} lakh"
    return f"₹{v:,.0f}"


def build_chunks(p: PropertyDetail, market_line: str | None = None) -> list[Chunk]:
    kind = p.property_type.replace("_", " ").lower()
    listing = "for rent" if p.listing_type == "RENT" else "for sale"
    chunks = [
        Chunk(
            "Overview",
            f"{p.title}. A {p.bedrooms} BHK {kind} {listing} in {p.locality.name}, {p.locality.city}. "
            f"Area {p.area_sqft} sq ft, {p.bedrooms} bedrooms and {p.bathrooms} bathrooms. "
            f"Furnishing: {p.furnishing_status.replace('_', ' ').lower()}.",
            "bedroom bathroom area size type furnishing",
        ),
        Chunk(
            "Pricing",
            f"Asking {'rent' if p.listing_type == 'RENT' else 'price'} is {_money(p.price, p.listing_type)} "
            f"(₹{float(p.price) / p.area_sqft:,.0f} per sq ft{' per month' if p.listing_type == 'RENT' else ''}).",
            "price cost rent per sqft",
        ),
    ]
    if p.price_history:
        steps = "; ".join(f"{h.changed_at:%d %b %Y}: {_money(h.price, p.listing_type)}" for h in p.price_history[-5:])
        chunks.append(Chunk("Price history", f"Recorded price changes: {steps}.", "price history reduced drop change"))
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", p.description.strip()) if s.strip()]
    for i in range(0, len(sentences), 2):
        chunks.append(Chunk("Description", " ".join(sentences[i : i + 2])))
    if p.amenities:
        chunks.append(
            Chunk("Amenities", "Amenities listed: " + ", ".join(a.name for a in p.amenities) + ".", "amenity facility")
        )
    else:
        chunks.append(Chunk("Amenities", "No amenities are listed for this property.", "amenity facility"))
    chunks.append(
        Chunk(
            "Location",
            f"Address: {p.address}. Locality: {p.locality.name}, {p.locality.city}, {p.locality.state}. "
            f"Coordinates {p.latitude:.4f}, {p.longitude:.4f}.",
            "location address where city nearby",
        )
    )
    chunks.append(
        Chunk(
            "Listing info",
            f"Listed by {p.agent_name}. Status: {p.status.replace('_', ' ').lower()}. "
            f"Posted {p.created_at:%d %b %Y}. Viewed {p.view_count} times and saved by {p.favorite_count} people.",
            "agent contact status available views popular posted",
        )
    )
    if market_line:
        chunks.append(Chunk("Market comparison", market_line, "market price fair comparable average overpriced"))
    return chunks


def retrieve(question: str, chunks: list[Chunk], k: int = 3, min_score: float = 0.6) -> list[tuple[Chunk, float]]:
    """BM25 over the listing's own chunks. Returns the best chunks whose score clears ``min_score``."""
    query = set(tokenize(question))
    if not query or not chunks:
        return []
    docs = [Counter(c.tokens) for c in chunks]
    lengths = [sum(d.values()) or 1 for d in docs]
    avg = sum(lengths) / len(lengths)
    n = len(chunks)
    scored: list[tuple[Chunk, float]] = []
    for chunk, doc, length in zip(chunks, docs, lengths, strict=True):
        score = 0.0
        for term in query:
            tf = doc.get(term, 0)
            if not tf:
                continue
            df = sum(1 for d in docs if term in d)
            idf = math.log(1 + (n - df + 0.5) / (df + 0.5))
            score += idf * (tf * 2.5) / (tf + 1.5 * (0.25 + 0.75 * length / avg))
        if score >= min_score:
            scored.append((chunk, score))
    scored.sort(key=lambda x: -x[1])
    return scored[:k]


ASK_SYSTEM = """You answer a home-buyer's question about ONE property listing.
Use ONLY the numbered sources. Cite the sources you used like [1] or [2][3] right after the claim.
If the sources do not contain the answer, reply exactly: I don't have that information in this listing.
If the sources list amenities or features but not the one asked about, say it is not listed.
Be concise (at most 3 sentences). Never invent facts, numbers, distances or amenities."""


def _cited(answer: str, count: int) -> list[int]:
    seen: list[int] = []
    for m in re.finditer(r"\[(\d+)\]", answer):
        n = int(m.group(1))
        if 1 <= n <= count and n not in seen:
            seen.append(n)
    return seen


# ---- price check ------------------------------------------------------------------------------------
def verdict_for(delta_percent: float) -> str:
    if delta_percent <= -10:
        return "below_market"
    if delta_percent < 10:
        return "fair"
    if delta_percent <= 25:
        return "above_market"
    return "well_above_market"


def price_template(p: PropertyDetail, ppsf: float, median: float, delta: float, count: int, scope: str) -> str:
    where = {"locality": f"in {p.locality.name}", "within_5km": "within 5 km", "within_15km": "within 15 km"}[scope]
    unit = "per sq ft per month" if p.listing_type == "RENT" else "per sq ft"
    if abs(delta) < 10:
        rel = "in line with"
    else:
        rel = f"about {abs(delta):.0f}% {'below' if delta < 0 else 'above'}"
    return (
        f"At ₹{ppsf:,.0f} {unit}, this listing is {rel} the median of ₹{median:,.0f} {unit} "
        f"across {count} comparable {p.property_type.replace('_', ' ').lower()} listings {where}."
    )


PRICE_SYSTEM = """You are a real-estate analyst. Explain in at most 3 plain sentences whether the listing's price is
fair, using ONLY the figures in the JSON the user sends. Do not introduce any number that is not in the JSON and do
not change the verdict."""

ASSIST_SYSTEM = """You help a real-estate agent in India handle a buyer's enquiry. Reply with ONE JSON object:
{"summary": "<=2 sentences: who the buyer is and what they want>",
 "suggested_reply": "<a friendly, professional reply of 3-5 short sentences that answers what they asked, uses only
the listing facts given, proposes a next step (a call or a site visit) and ends with the agent's name>"}
Never invent facts (prices, availability, amenities) that are not in the provided data."""


class AssistantService:
    def __init__(self, settings: Settings, client: GrokClient, sessionmaker: async_sessionmaker[AsyncSession]) -> None:
        self.settings = settings
        self.client = client
        self.sessionmaker = sessionmaker

    # ---- ask --------------------------------------------------------------------------------------
    async def ask(self, session: AsyncSession, prop: PropertyDetail, question: str) -> AskResponse:
        started = time.perf_counter()
        stats = await self._market(session, prop)
        market_line = None
        if stats["verdict"] != "insufficient_data":
            market_line = price_template(
                prop,
                stats["ppsf"],
                stats["median"],
                stats["delta"],
                stats["count"],
                stats["scope"],
            )
        chunks = build_chunks(prop, market_line)
        hits = retrieve(question, chunks)
        if not hits:
            await self._record("ask_property", "fallback", {}, started, "no_relevant_source")
            return AskResponse(answer=NO_INFO, source="extractive", grounded=True, citations=[])

        sources = [c for c, _ in hits]
        citations = [Citation(n=i + 1, label=c.label, text=c.text) for i, c in enumerate(sources)]
        error: str | None = None
        usage: dict = {}
        if self.client.configured:
            numbered = "\n".join(f"[{c.n}] ({c.label}) {c.text}" for c in citations)
            try:
                answer, usage = await self.client.complete_text(
                    ASK_SYSTEM, f"Sources:\n{numbered}\n\nQuestion: {question}", max_tokens=220
                )
                if answer.strip().startswith(NO_INFO[:30]):
                    await self._record("ask_property", "ok", usage, started, None)
                    return AskResponse(answer=NO_INFO, source="model", grounded=True, citations=[])
                used = _cited(answer, len(citations))
                if used:  # grounded: it cites sources that exist
                    await self._record("ask_property", "ok", usage, started, None)
                    return AskResponse(
                        answer=answer, source="model", grounded=True, citations=[c for c in citations if c.n in used]
                    )
                error = "ungrounded_answer"
            except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
                error = f"{type(exc).__name__}: {exc}"[:300]
                log.warning("ask model call failed", extra={"error": error})
        else:
            error = "not_configured"

        top = citations[:2]
        answer = "Here is what the listing says: " + " ".join(f"{c.text} [{c.n}]" for c in top)
        await self._record("ask_property", "fallback", usage, started, error)
        return AskResponse(answer=answer, source="extractive", grounded=True, citations=top)

    # ---- price check ---------------------------------------------------------------------------
    async def _comparables(self, session: AsyncSession, p: PropertyDetail) -> tuple[list[dict], str]:
        base = """
            SELECT p.id, p.title, p.price, p.area_sqft, p.bedrooms, l.name AS locality,
                   (p.price / p.area_sqft) AS ppsf
            FROM properties p JOIN localities l ON l.id = p.locality_id
            WHERE p.id <> :id AND p.listing_type = :lt AND p.property_type = :pt
              AND p.status IN ('ACTIVE', 'UNDER_OFFER')
              AND p.area_sqft BETWEEN :amin AND :amax
              AND (CAST(:beds AS int) = 0 OR p.bedrooms BETWEEN CAST(:beds AS int) - 1 AND CAST(:beds AS int) + 1)
        """
        params = {
            "id": p.id, "lt": p.listing_type, "pt": p.property_type,
            "amin": int(p.area_sqft * 0.6), "amax": int(p.area_sqft * 1.6), "beds": p.bedrooms,
            "area": p.area_sqft,
        }  # fmt: skip
        order = " ORDER BY abs(p.area_sqft - :area) LIMIT 60"
        for scope, radius in (("locality", None), ("within_5km", 5000), ("within_15km", 15000)):
            if radius is None:
                query = text(base + " AND p.locality_id = :loc" + order)
                extra = {"loc": p.locality.id}
            else:
                query = text(
                    base
                    + " AND ST_DWithin(p.location, ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography, :radius)"
                    + order
                )
                extra = {"lon": p.longitude, "lat": p.latitude, "radius": radius}
            rows = (await session.execute(query, {**params, **extra})).mappings().all()
            if len(rows) >= MIN_COMPARABLES:
                return [dict(r) for r in rows], scope
        return [], "none"

    async def _market(self, session: AsyncSession, p: PropertyDetail) -> dict:
        rows, scope = await self._comparables(session, p)
        ppsf = float(p.price) / p.area_sqft
        if len(rows) < MIN_COMPARABLES:
            return {"verdict": "insufficient_data", "ppsf": ppsf, "scope": scope, "count": len(rows), "rows": rows}
        values = [float(r["ppsf"]) for r in rows]
        median = statistics.median(values)
        delta = (ppsf / median - 1) * 100
        q1, _, q3 = statistics.quantiles(values, n=4, method="inclusive")
        return {
            "verdict": verdict_for(delta), "ppsf": ppsf, "median": median, "delta": delta, "scope": scope,
            "count": len(rows), "rows": rows, "q1": q1, "q3": q3,
        }  # fmt: skip

    async def price_check(self, session: AsyncSession, p: PropertyDetail) -> PriceCheckResponse:
        started = time.perf_counter()
        m = await self._market(session, p)
        ppsf = Decimal(str(round(m["ppsf"], 2)))
        if m["verdict"] == "insufficient_data":
            return PriceCheckResponse(
                verdict="insufficient_data",
                listing_price_per_sqft=ppsf,
                market_median_per_sqft=None,
                delta_percent=None,
                typical_price_low=None,
                typical_price_high=None,
                comparables_count=m["count"],
                scope="none",
                comparables=[],
                explanation="There are not enough similar listings nearby to judge this price reliably.",
                explanation_source="template",
            )
        comps = [
            Comparable(
                id=r["id"],
                title=r["title"],
                locality=r["locality"],
                bedrooms=r["bedrooms"],
                area_sqft=r["area_sqft"],
                price=r["price"],
                price_per_sqft=Decimal(str(round(float(r["ppsf"]), 2))),
            )
            for r in m["rows"][:5]
        ]
        template = price_template(p, m["ppsf"], m["median"], m["delta"], m["count"], m["scope"])
        explanation, source, usage, error = template, "template", {}, None
        if self.client.configured:
            facts = {
                "listing_type": p.listing_type, "bedrooms": p.bedrooms, "area_sqft": p.area_sqft,
                "asking_price": float(p.price), "price_per_sqft": round(m["ppsf"]),
                "market_median_per_sqft": round(m["median"]), "difference_percent": round(m["delta"], 1),
                "verdict": m["verdict"], "comparable_listings": m["count"], "scope": m["scope"],
                "typical_price_range": [round(m["q1"] * p.area_sqft), round(m["q3"] * p.area_sqft)],
            }  # fmt: skip
            try:
                text_, usage = await self.client.complete_text(PRICE_SYSTEM, json.dumps(facts), max_tokens=200)
                if text_:
                    explanation, source = text_, "model"
            except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
                error = f"{type(exc).__name__}: {exc}"[:300]
        else:
            error = "not_configured"
        await self._record("price_check", "ok" if source == "model" else "fallback", usage, started, error)
        return PriceCheckResponse(
            verdict=m["verdict"],
            listing_price_per_sqft=ppsf,
            market_median_per_sqft=Decimal(str(round(m["median"], 2))),
            delta_percent=round(m["delta"], 1),
            typical_price_low=Decimal(str(round(m["q1"] * p.area_sqft))),
            typical_price_high=Decimal(str(round(m["q3"] * p.area_sqft))),
            comparables_count=m["count"],
            scope=m["scope"],
            comparables=comps,
            explanation=explanation,
            explanation_source=source,
        )

    # ---- enquiry assist -----------------------------------------------------------------------
    async def enquiry_assist(
        self, req: EnquiryAssistRequest, prop: PropertyDetail | None, agent_name: str
    ) -> EnquiryAssistResponse:
        started = time.perf_counter()
        first = (req.buyer_name.split() or ["there"])[0]
        where = f"{prop.title} in {prop.locality.name}" if prop else "your enquiry"
        facts = (
            f"{prop.bedrooms} BHK {prop.property_type.replace('_', ' ').lower()} "
            f"{'for rent' if prop.listing_type == 'RENT' else 'for sale'}, {prop.area_sqft} sq ft, "
            f"asking {_money(prop.price, prop.listing_type)}, status {prop.status.replace('_', ' ').lower()}"
            if prop
            else ""
        )
        snippet = " ".join(req.message.split())[:140]
        template = EnquiryAssistResponse(
            summary=f'{req.buyer_name} ({req.lead_level} lead) asks about {where}: "{snippet}"'
            + (f" Signals: {', '.join(req.signals)}." if req.signals else ""),
            suggested_reply=(
                f"Hi {first}, thank you for your interest in {where}. "
                + (f"It is a {facts}. " if facts else "")
                + "I'd be happy to answer your questions and arrange a visit. "
                f"Could you share a day and time that suits you? Regards, {agent_name}"
            ),
            source="template",
        )
        if not self.client.configured:
            await self._record("enquiry_assist", "fallback", {}, started, "not_configured")
            return template
        user = (
            f"Agent name: {agent_name}\nBuyer: {req.buyer_name} (lead level: {req.lead_level}; "
            f"prefers {req.preferred_contact.lower()})\nBuyer message: {req.message[:1500]}\n"
            f"Listing facts: {facts or 'none (general enquiry)'}\nSignals: {', '.join(req.signals) or 'none'}"
        )
        try:
            raw, usage = await self.client.complete_json(ASSIST_SYSTEM, user)
            summary, reply = str(raw.get("summary", "")).strip(), str(raw.get("suggested_reply", "")).strip()
            if not summary or not reply:
                raise ValueError("incomplete model output")
            await self._record("enquiry_assist", "ok", usage, started, None)
            return EnquiryAssistResponse(summary=summary[:400], suggested_reply=reply[:1200], source="model")
        except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
            await self._record("enquiry_assist", "fallback", {}, started, f"{type(exc).__name__}: {exc}"[:300])
            return template

    # ---- usage log -------------------------------------------------------------------------------
    async def _record(self, feature: str, outcome: str, usage: dict, started: float, error: str | None) -> None:
        try:
            async with self.sessionmaker() as session, session.begin():
                session.add(
                    LlmUsage(
                        feature=feature,
                        model=self.settings.xai_model,
                        outcome=outcome,
                        prompt_tokens=int(usage.get("prompt_tokens", 0)),
                        completion_tokens=int(usage.get("completion_tokens", 0)),
                        total_tokens=int(usage.get("total_tokens", 0)),
                        latency_ms=int((time.perf_counter() - started) * 1000),
                        error=error,
                    )
                )
        except Exception as exc:  # noqa: BLE001 - usage logging must never break a feature
            log.error("usage logging failed", extra={"error": str(exc)})
