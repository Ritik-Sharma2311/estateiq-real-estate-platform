"""End-to-end smoke test against a running stack (gateway on :8000). Usage: python scripts/smoke.py [base_url]"""

import sys
import time
import uuid

import httpx

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"


def main() -> None:
    c = httpx.Client(base_url=BASE, timeout=15)
    email = f"smoke-{uuid.uuid4().hex[:8]}@example.com"
    reg = c.post("/api/v1/auth/register", json={"email": email, "password": "Smoke1234", "full_name": "Smoke Tester"})
    assert reg.status_code == 201, reg.text
    token = reg.json()["access_token"]
    auth = {"authorization": f"Bearer {token}"}

    props = c.get("/api/v1/properties", params={"page_size": 1}).json()["items"]
    pid = props[0]["id"]
    assert c.put(f"/api/v1/favorites/{pid}", headers=auth).status_code == 200
    enq = c.post(
        "/api/v1/enquiries", headers=auth, json={"property_id": pid, "message": "Is this demo listing available?"}
    )
    assert enq.status_code == 201, enq.text
    eid = enq.json()["id"]
    agent_login = c.post("/api/v1/auth/login", json={"email": "agent1@estateiq.demo", "password": "Demo@12345"}).json()
    admin_login = c.post("/api/v1/auth/login", json={"email": "admin@estateiq.demo", "password": "Demo@12345"}).json()
    st = c.patch(
        f"/api/v1/enquiries/{eid}/status",
        headers={"authorization": f"Bearer {admin_login['access_token']}"},
        json={"status": "CONTACTED"},
    )
    assert st.status_code == 200, st.text
    time.sleep(4)
    notes = c.get("/api/v1/notifications", headers=auth).json()
    print("notifications:", [n["title"] for n in notes["items"]])
    assert notes["total"] >= 2, "expected welcome + enquiry notifications via NATS"
    fav = c.get(f"/api/v1/properties/{pid}").json()["favorite_count"]
    print("favorite_count after event:", fav)
    print("agent role:", agent_login["user"]["role"], "| smoke OK")


if __name__ == "__main__":
    main()
