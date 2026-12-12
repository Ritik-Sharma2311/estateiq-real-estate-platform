"""Resolve place words in a search to localities.

Matching is by whole words after normalising case, punctuation and whitespace, never by substring, so
"noida" can't match "greater noida" and a typo can't match half the catalogue. A word can name a
locality (by name, slug or alias) or a region (a `state` value shared by several localities, e.g. all
localities in Delhi). Anything that resolves to nothing is reported back so the caller can say so
instead of silently dropping the condition.
"""

import re
from dataclasses import dataclass, field

# Common alternative spellings and names, keyed by the canonical locality name or region they stand for.
ALIASES: dict[str, str] = {
    "gurgaon": "gurugram",
    "gurugram haryana": "gurugram",
    "g noida": "greater noida",
    "gr noida": "greater noida",
    "greater noida west": "greater noida",
    "noida extension": "greater noida",
    "new delhi": "delhi",
    "nai dilli": "delhi",
    "vasantkunj": "vasant kunj",
    "indrapuram": "indirapuram",
    "janak puri": "janakpuri",
}
# Words that describe the whole catalogue rather than a place.
WHOLE_AREA = {"ncr", "delhi ncr", "national capital region", "india"}


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", text.lower())).strip()


@dataclass
class Place:
    name: str
    slug: str
    state: str


@dataclass
class Resolution:
    slugs: list[str] = field(default_factory=list)
    unknown: list[str] = field(default_factory=list)


class PlaceIndex:
    def __init__(self, places: list[Place]) -> None:
        self.places = places
        self.by_key: dict[str, list[str]] = {}
        for p in places:
            for key in (norm(p.name), norm(p.slug)):
                self.by_key.setdefault(key, [p.slug])
        regions: dict[str, list[str]] = {}
        for p in places:
            if norm(p.state) not in ("", "india"):
                regions.setdefault(norm(p.state), []).append(p.slug)
        for key, slugs in regions.items():
            self.by_key.setdefault(key, slugs)  # a locality of the same name wins over its region
        for alias, target in ALIASES.items():
            if (slugs := self.by_key.get(target)) is not None:
                self.by_key.setdefault(alias, slugs)
        self.all_slugs = [p.slug for p in places]

    def lookup(self, value: str) -> list[str] | None:
        key = norm(value)
        if key in WHOLE_AREA:
            return self.all_slugs
        return self.by_key.get(key)

    def resolve(self, values: list[str]) -> Resolution:
        """Slugs for explicit filter values (slug, name, alias or region); unknown values are reported."""
        out = Resolution()
        for value in values:
            if not value or not value.strip():
                continue
            slugs = self.lookup(value)
            if slugs is None:
                out.unknown.append(value.strip())
                continue
            out.slugs.extend(s for s in slugs if s not in out.slugs)
        return out

    def find_in_text(self, text: str) -> tuple[list[str], str]:
        """Places mentioned in free text, longest names first. Returns (slugs, text with the places removed)."""
        t = f" {norm(text)} "
        found: list[str] = []
        for key in sorted(self.by_key, key=len, reverse=True):
            pattern = f" {key} "
            if pattern in t:
                found.extend(s for s in self.by_key[key] if s not in found)
                t = t.replace(pattern, " ", 1) if t.count(pattern) == 1 else t.replace(pattern, " ")
        return found, t.strip()


_PLACE_PHRASE = re.compile(
    r"\b(?:in|at|near|around|from)\s+([a-z][a-z .'-]{2,30}?)(?=\s+(?:under|below|above|over|for|with|within|upto|up to|between|budget|having|and|that|which|ready|available|furnished|semi|fully|unfurnished|on|rent|sale|near)\b|[,.;]|\s*\d|$)"
)


def unknown_place_phrases(text_without_known: str, original: str) -> list[str]:
    """Phrases like "in Mumbai" that name a place we have no locality for."""
    out: list[str] = []
    lowered = original.lower()
    for m in _PLACE_PHRASE.finditer(lowered):
        phrase = norm(m.group(1))
        if not phrase or phrase in _NOT_PLACES or any(w in _NOT_PLACES for w in phrase.split()[:1]):
            continue
        if f" {phrase} " in f" {text_without_known} ":
            out.append(phrase.title())
    return out


_NOT_PLACES = {
    "ready",
    "budget",
    "lakh",
    "lakhs",
    "crore",
    "crores",
    "rent",
    "sale",
    "bhk",
    "a",
    "an",
    "the",
    "good",
    "new",
    "gated",
    "furnished",
    "unfurnished",
    "my",
    "your",
    "this",
    "that",
    "one",
    "two",
    "three",
    "four",
    "main",
    "possession",
    "under",
    "construction",
    "low",
    "high",
    "range",
    "any",
    "city",
    "area",
    "society",
    "locality",
}


def as_index(localities) -> "PlaceIndex":
    """Accept a PlaceIndex or the legacy list of (name, slug) pairs."""
    if isinstance(localities, PlaceIndex):
        return localities
    return PlaceIndex([Place(n, s, "") for n, s in localities])


# Things people ask for that the listing data cannot filter on. Said out loud rather than ignored.
UNSUPPORTED = [
    (r"\bready[- ]to[- ]move\b|\bready possession\b|\bimmediate possession\b", "Ready to move"),
    (r"\bunder[- ]construction\b|\bnew launch(?:es)?\b|\bpre[- ]launch\b", "Construction status"),
    (r"\bresale\b|\bnew booking\b", "Resale / new booking"),
    (r"\b(?:east|west|north|south)[- ]facing\b", "Facing direction"),
    (r"\b(?:\d+(?:st|nd|rd|th)|ground|top) floor\b", "Floor"),
]


def unsupported_notes(text: str) -> list[str]:
    t = text.lower()
    return [
        f"“{label}” isn't a filter we have reliable data for, so it wasn't applied."
        for pattern, label in UNSUPPORTED
        if re.search(pattern, t)
    ]
