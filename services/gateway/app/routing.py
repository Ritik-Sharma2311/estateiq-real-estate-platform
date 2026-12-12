from dataclasses import dataclass


@dataclass(frozen=True)
class Route:
    prefix: str
    upstream: str  # settings attribute name


ROUTES = [
    Route("/api/v1/properties", "property_url"),
    Route("/api/v1/agent", "property_url"),
    Route("/api/v1/localities", "property_url"),
    Route("/api/v1/amenities", "property_url"),
    Route("/media", "property_url"),
    Route("/api/v1/auth", "user_url"),
    Route("/api/v1/users", "user_url"),
    Route("/api/v1/favorites", "user_url"),
    Route("/api/v1/admin/users", "user_url"),
    Route("/api/v1/enquiries", "enquiry_url"),
    Route("/api/v1/appointments", "enquiry_url"),
    Route("/api/v1/notifications", "notification_url"),
]

# (path prefix, method or None, limit per minute) – first match wins; stricter limits for abuse-prone endpoints.
SPECIAL_LIMITS = [
    ("/api/v1/auth/login", "POST", 15),
    ("/api/v1/auth/register", "POST", 10),
    ("/api/v1/enquiries/contact", "POST", 5),
    ("/api/v1/enquiries/guest", "POST", 10),
    ("/api/v1/agent/message", "POST", 40),
    ("/api/v1/agent/voice-turn", "POST", 30),
    ("/api/v1/properties/smart-search", "POST", 20),
]


def resolve(path: str) -> Route | None:
    for route in ROUTES:
        if path == route.prefix or path.startswith(route.prefix + "/"):
            return route
    return None


# AI endpoints end in these segments; they call a language model, so they get their own tighter bucket.
AI_SUFFIX_LIMITS = (
    ("/ask", "POST", 20),
    ("/price-check", "GET", 30),
    ("/copilot", "POST", 20),
    ("/enquiry-assist", "POST", 20),
)


def limit_for(path: str, method: str, default: int) -> tuple[str, int]:
    for suffix, verb, limit in AI_SUFFIX_LIMITS:
        if path.endswith(suffix) and method == verb:
            return "ai" + suffix, limit
    for prefix, verb, limit in SPECIAL_LIMITS:
        if path.startswith(prefix) and (verb is None or verb == method):
            return prefix, limit
    return "default", default
