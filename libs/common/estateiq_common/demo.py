"""Deterministic identifiers for fictional demo data, shared by every service's seed command."""

import uuid

NAMESPACE = uuid.UUID("6f1c2d3e-0000-4000-8000-00000000e5a7")


def demo_id(kind: str, key: str | int) -> uuid.UUID:
    return uuid.uuid5(NAMESPACE, f"{kind}:{key}")


DEMO_PASSWORD = "Demo@12345"
DEMO_ADMIN = "admin@estateiq.demo"
DEMO_AGENTS = [
    ("agent1@estateiq.demo", "Riya Malhotra (Demo Agent)"),
    ("agent2@estateiq.demo", "Kabir Sethi (Demo Agent)"),
    ("agent3@estateiq.demo", "Meera Kapoor (Demo Agent)"),
]
DEMO_CONSUMERS = [
    ("consumer1@estateiq.demo", "Aarav Sharma (Demo)"),
    ("consumer2@estateiq.demo", "Ishita Verma (Demo)"),
    ("consumer3@estateiq.demo", "Rohan Gupta (Demo)"),
]
