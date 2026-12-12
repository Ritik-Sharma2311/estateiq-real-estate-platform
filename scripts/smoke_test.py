#!/usr/bin/env python3
"""End-to-end smoke test for a running EstateIQ (local or deployed). Standard library only.

    python scripts/smoke_test.py http://localhost:8000
    python scripts/smoke_test.py https://your-app.onrender.com

It walks the main user journeys over HTTP: health, the built site, listings, Smart Search, the three AI features
(ask a listing, price check, enquiry copilot), favourites (an event processed by a worker over NATS), role-based
access and the admin usage panel. It works with or without an LLM key; the checks accept either answer source
but verify that the answer is grounded and the numbers add up. Exit code 1 if anything fails.
"""

import json
import sys
import time
import urllib.error
import urllib.request
import uuid

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000").rstrip("/")
PASSWORD = "Demo@12345"
results: list[tuple[bool, str]] = []


def call(method: str, path: str, body=None, token: str | None = None, timeout: int = 60):
    headers = {"content-type": "application/json"}
    if token:
        headers["authorization"] = f"Bearer {token}"
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
            return r.status, (json.loads(raw) if raw[:1] in (b"{", b"[") else raw.decode(errors="replace"))
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw)
        except ValueError:
            return e.code, raw.decode(errors="replace")


def check(name: str, ok: bool, detail: str = "") -> bool:
    results.append((ok, name))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"   [{detail}]" if detail and not ok else ""))
    return ok


def login(email: str) -> str | None:
    status, body = call("POST", "/api/v1/auth/login", {"email": email, "password": PASSWORD})
    return body["access_token"] if status == 200 else None


def verdict_for(delta: float) -> str:
    return (
        "below_market"
        if delta <= -10
        else "fair"
        if delta < 10
        else "above_market"
        if delta <= 25
        else "well_above_market"
    )


def main() -> None:
    print(f"Testing {BASE}\n")
    # 1. health and the site itself
    for _ in range(12):  # a sleeping free-tier instance needs a moment to wake
        status, body = call("GET", "/health/ready")
        if status == 200:
            break
        time.sleep(10)
    check(
        "gateway and all services report ready",
        status == 200 and set(body.get("checks", {}).values()) == {"up"},
        str(body),
    )
    status, html = call("GET", "/")
    check("the web app is served from the same address", status == 200 and 'id="root"' in str(html))

    # 2. listings and Smart Search
    status, page = call("GET", "/api/v1/properties?page_size=12")
    items = page["items"] if status == 200 else []
    check("listings load with photos", len(items) > 0 and all(i["images"] for i in items[:5]))
    status, smart = call(
        "POST", "/api/v1/properties/smart-search", {"query": "3 BHK apartment in Gurugram under 2 crore"}
    )
    check(
        "Smart Search turns a sentence into filters",
        status == 200 and smart["filters"]["bedrooms"] == [3] and smart["source"] in ("model", "rules"),
        str(smart),
    )
    sale = next((i for i in items if i["listing_type"] == "SALE" and i["property_type"] == "APARTMENT"), items[0])
    pid = sale["id"]

    # 3. ask this property (RAG)
    status, ans = call("POST", f"/api/v1/properties/{pid}/ask", {"question": "How much does it cost?"})
    cited_ok = status == 200 and ans["answer"] and all(c["n"] >= 1 and c["text"] for c in ans["citations"])
    check("Ask: a price question gets an answer with cited sources", cited_ok and len(ans["citations"]) >= 1, str(ans))
    status, ans2 = call(
        "POST", f"/api/v1/properties/{pid}/ask", {"question": "Are pets allowed and is there a helipad?"}
    )
    check(
        "Ask: a question the listing cannot answer is not made up",
        status == 200 and ("don't have that information" in ans2["answer"] or ans2["source"] == "model"),
        str(ans2),
    )
    status, _ = call("POST", f"/api/v1/properties/{pid}/ask", {"question": "x"})
    check("Ask: a too-short question is rejected", status == 422)

    # 4. price check: the verdict must follow from the numbers
    checked, verdicts = 0, set()
    for item in items[:12]:
        status, pc = call("GET", f"/api/v1/properties/{item['id']}/price-check")
        if status != 200:
            check("Price check responds", False, str(pc))
            break
        verdicts.add(pc["verdict"])
        if pc["verdict"] == "insufficient_data":
            continue
        checked += 1
        ppsf, median = float(pc["listing_price_per_sqft"]), float(pc["market_median_per_sqft"])
        delta = (ppsf / median - 1) * 100
        ok = (
            pc["verdict"] == verdict_for(delta)
            and abs(pc["delta_percent"] - delta) < 0.2
            and pc["comparables_count"] >= 3
            and all(c["id"] != item["id"] for c in pc["comparables"])
            and float(pc["typical_price_low"]) <= float(pc["typical_price_high"])
        )
        if not ok:
            check("Price check: verdict, percentage and comparables are consistent", False, str(pc))
            break
    else:
        check(f"Price check: {checked} listings had a verdict that matches their figures", checked >= 3, str(verdicts))
    print(f"      verdicts seen across 12 listings: {sorted(verdicts)}")

    # 5. consumer journey: register, favourite (async event), enquire
    email = f"smoke-{uuid.uuid4().hex[:8]}@estateiq-smoke.org"
    status, reg = call(
        "POST", "/api/v1/auth/register", {"email": email, "password": PASSWORD, "full_name": "Smoke Tester"}
    )
    token = login(email) if status in (200, 201) else None
    check("a new consumer can register and sign in", token is not None, str(reg))
    if token:
        _, before = call("GET", f"/api/v1/properties/{pid}")
        s, _ = call("PUT", f"/api/v1/favorites/{pid}", token=token)
        check("favourite is accepted", s in (200, 201, 204))
        counted = False
        for _ in range(15):  # the count is updated by a worker consuming a NATS event
            time.sleep(1)
            _, after = call("GET", f"/api/v1/properties/{pid}")
            if after["favorite_count"] == before["favorite_count"] + 1:
                counted = True
                break
        check("favourite count updates through the event pipeline", counted)
        msg = "Hi, I would like to visit this weekend. My budget is 80 lakh and I can move in next month. Is parking included? Please call me."
        s, enq = call(
            "POST",
            "/api/v1/enquiries",
            {"property_id": pid, "message": msg, "phone": "9876543210", "preferred_contact": "PHONE"},
            token,
        )
        check("consumer can enquire about a listing", s == 201, str(enq))
        enquiry_id = enq.get("id") if s == 201 else None
        s, _ = call("POST", f"/api/v1/enquiries/{enquiry_id}/copilot", token=token) if enquiry_id else (0, None)
        check("copilot is closed to consumers", s == 403)

        # 6. agent copilot
        _, detail = call("GET", f"/api/v1/properties/{pid}")
        agent_token, other_token = None, None
        for n in (1, 2, 3):
            t = login(f"agent{n}@estateiq.demo")
            if t is None:
                continue
            s, _ = call("GET", f"/api/v1/enquiries/{enquiry_id}", token=t)
            if s == 200:
                agent_token = t
            else:
                other_token = t
        check("the listing's agent can see the enquiry", agent_token is not None)
        if other_token:
            s, _ = call("POST", f"/api/v1/enquiries/{enquiry_id}/copilot", token=other_token)
            check("another agent cannot use the copilot on it", s == 404)
        if agent_token:
            s, co = call("POST", f"/api/v1/enquiries/{enquiry_id}/copilot", token=agent_token)
            check(
                "Copilot: hot lead, with the reasons, a summary and a reply draft",
                s == 200
                and co["lead"]["level"] == "hot"
                and len(co["lead"]["reasons"]) >= 3
                and co["summary"]
                and co["suggested_reply"],
                str(co),
            )
            check(
                "Copilot: the reply is addressed to the buyer",
                "Smoke" in (co.get("suggested_reply") or "") or co.get("source") == "model",
            )
        s, _ = call("POST", f"/api/v1/enquiries/{enquiry_id}/copilot")
        check("copilot needs a login", s == 401)

    # 7. admin: usage panel records the AI calls
    admin = login("admin@estateiq.demo")
    check("admin can sign in", admin is not None)
    if admin:
        s, usage = call("GET", "/api/v1/properties/admin/smart-search-usage", token=admin)
        check("usage panel counts the AI requests made above", s == 200 and usage["total_requests"] >= 4, str(usage))
        s, _ = call("GET", "/api/v1/properties/admin/smart-search-usage", token=token) if token else (403, None)
        check("usage panel is closed to consumers", s == 403)

    # 8. no-signin enquiry and the Maya sales assistant
    first = items[0] if items else None
    if first:
        s, lead = call(
            "POST",
            "/api/v1/enquiries/guest",
            {"name": "Smoke Guest", "phone": "9000011122", "property_id": first["id"], "source": "WHATSAPP"},
        )
        check(
            "Guest enquiry: a visitor with only a name and phone can enquire",
            s == 201 and lead["contact_email"] is None and lead["source"] == "WHATSAPP",
            str(lead),
        )
    s, turn = call(
        "POST", "/api/v1/agent/message", {"text": "3 BHK apartment in Gurugram under 3 crore", "channel": "VOICE"}
    )
    check(
        "Maya: finds listings that exist and reports the search time",
        s == 200 and turn["matches"] is not None and turn["search_ms"] is not None and turn["call_id"],
        str(turn),
    )
    s, human = call("POST", "/api/v1/agent/message", {"text": "I want to talk to a human", "call_id": turn["call_id"]})
    check("Maya: asking for a person queues the call", s == 200 and human["handoff"] is True, str(human))
    s, _ = call("GET", "/api/v1/agent/admin/overview")
    check("Maya dashboard needs a login", s == 401)
    if admin:
        s, overview = call("GET", "/api/v1/agent/admin/overview", token=admin)
        check(
            "Maya dashboard counts the conversation and the queue",
            s == 200 and overview["calls"] >= 1 and overview["human_queue"] >= 1,
            str(overview),
        )

    failed = [name for ok, name in results if not ok]
    print(f"\n{len(results) - len(failed)}/{len(results)} checks passed")
    if failed:
        print("Failed:\n  - " + "\n  - ".join(failed))
        sys.exit(1)


if __name__ == "__main__":
    main()
