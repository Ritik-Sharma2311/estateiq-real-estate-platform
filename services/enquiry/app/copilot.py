"""Lead scoring for the agent copilot. Pure rules, no model: the score is explainable and never changes between calls."""

import re
from dataclasses import dataclass

VISIT = re.compile(
    r"\b(visit|site visit|viewing|view the|see the (?:flat|house|property|apartment|villa)|tour|schedule|appointment)\b"
)
URGENT = re.compile(
    r"\b(urgent|urgently|asap|immediately|this week|this weekend|this month|next week|next month|"
    r"within \d+ (?:days?|weeks?|months?)|move in|moving|relocat\w*|shifting)\b"
)
MONEY = re.compile(
    r"(budget|₹|\brs\.?\b|\binr\b|\blakhs?\b|\bcrores?\b|\b\d+\s*(?:l|cr|k)\b|\bloan\b|pre-?approved|\bcash\b|\bdown ?payment\b)"
)
QUESTION = re.compile(r"\?")


@dataclass(frozen=True)
class LeadScore:
    score: int
    level: str  # hot | warm | cold
    reasons: list[str]


def score_lead(message: str, *, has_phone: bool, prefers_phone: bool, has_appointment: bool) -> LeadScore:
    text = message.lower()
    score, reasons = 20, []

    def add(points: int, reason: str) -> None:
        nonlocal score
        score += points
        reasons.append(reason)

    if VISIT.search(text):
        add(25, "Asked to visit the property")
    if URGENT.search(text):
        add(15, "Has a move-in timeline")
    if MONEY.search(text):
        add(10, "Mentions budget or financing")
    if has_phone:
        add(15, "Shared a phone number")
    if prefers_phone:
        add(5, "Prefers a phone call")
    if has_appointment:
        add(20, "Has requested a visit slot")
    if len(message.strip()) >= 120 or len(QUESTION.findall(message)) >= 2:
        add(10, "Detailed, specific questions")
    if len(message.strip()) < 40:
        score -= 10
        reasons.append("Very short message")
    score = max(0, min(100, score))
    level = "hot" if score >= 65 else "warm" if score >= 40 else "cold"
    return LeadScore(score, level, reasons)
