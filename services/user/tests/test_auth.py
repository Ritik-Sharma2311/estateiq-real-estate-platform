import uuid

from sqlalchemy import text

from tests.conftest import register


async def test_register_returns_tokens_hashes_password_and_queues_event(client, app):
    data = await register(client, "New.User@Example.com", "Sup3rSecret!")
    assert data["user"]["role"] == "CONSUMER" and data["user"]["email"] == "new.user@example.com"
    async with app.state.engine.connect() as conn:
        stored = (await conn.execute(text("SELECT password_hash FROM users"))).scalar_one()
        events = [r[0] for r in await conn.execute(text("SELECT event_type FROM user_outbox"))]
    assert stored.startswith("$argon2id$") and "Sup3rSecret" not in stored
    assert events == ["user.registered"]


async def test_cannot_register_with_elevated_role(client):
    data = await register(client, role="ADMIN")  # mass-assignment attempt: unknown field is ignored
    assert data["user"]["role"] == "CONSUMER"


async def test_duplicate_email_is_rejected_case_insensitively(client):
    await register(client, "dup@example.com")
    response = await client.post(
        "/api/v1/auth/register", json={"email": "DUP@example.com", "password": "Passw0rd!x", "full_name": "Other"}
    )
    assert response.status_code == 409 and response.json()["error"]["code"] == "email_taken"


async def test_password_policy_and_email_validation(client):
    for bad in (
        {"password": "short1"},
        {"password": "onlyletters"},
        {"password": "12345678"},
        {"email": "not-an-email"},
    ):
        body = {"email": "a@example.com", "password": "Passw0rd!x", "full_name": "Name Here", **bad}
        assert (await client.post("/api/v1/auth/register", json=body)).status_code == 422


async def test_login_success_and_generic_failure(client):
    await register(client, "login@example.com")
    ok = await client.post("/api/v1/auth/login", json={"email": "LOGIN@example.com", "password": "Passw0rd!x"})
    assert ok.status_code == 200 and ok.json()["expires_in"] == 900
    wrong = await client.post("/api/v1/auth/login", json={"email": "login@example.com", "password": "nope-nope1"})
    missing = await client.post("/api/v1/auth/login", json={"email": "ghost@example.com", "password": "nope-nope1"})
    assert wrong.status_code == missing.status_code == 401
    assert wrong.json()["error"]["message"] == missing.json()["error"]["message"]  # no account enumeration


async def test_repeated_failures_lock_the_account(client):
    await register(client, "lock@example.com")
    for _ in range(5):
        await client.post("/api/v1/auth/login", json={"email": "lock@example.com", "password": "wrong-pass1"})
    locked = await client.post("/api/v1/auth/login", json={"email": "lock@example.com", "password": "Passw0rd!x"})
    assert locked.status_code == 429 and locked.json()["error"]["code"] == "account_locked"


async def test_refresh_rotates_and_reuse_revokes_the_family(client):
    first = await register(client)
    second = (await client.post("/api/v1/auth/refresh", json={"refresh_token": first["refresh_token"]})).json()
    assert second["refresh_token"] != first["refresh_token"]
    reuse = await client.post("/api/v1/auth/refresh", json={"refresh_token": first["refresh_token"]})
    assert reuse.status_code == 401 and reuse.json()["error"]["code"] == "token_reuse_detected"
    # the legitimately rotated token was revoked along with the compromised family
    assert (
        await client.post("/api/v1/auth/refresh", json={"refresh_token": second["refresh_token"]})
    ).status_code == 401


async def test_logout_revokes_refresh_token(client):
    data = await register(client)
    assert (await client.post("/api/v1/auth/logout", json={"refresh_token": data["refresh_token"]})).status_code == 204
    assert (await client.post("/api/v1/auth/refresh", json={"refresh_token": data["refresh_token"]})).status_code == 401


async def test_unknown_and_expired_refresh_tokens_rejected(client, app):
    assert (await client.post("/api/v1/auth/refresh", json={"refresh_token": "x" * 40})).status_code == 401
    data = await register(client)
    async with app.state.engine.begin() as conn:
        await conn.execute(text("UPDATE refresh_tokens SET expires_at = now() - interval '1 hour'"))
    expired = await client.post("/api/v1/auth/refresh", json={"refresh_token": data["refresh_token"]})
    assert expired.json()["error"]["code"] == "refresh_token_expired"


async def test_refresh_tokens_are_stored_hashed(client, app):
    data = await register(client)
    async with app.state.engine.connect() as conn:
        hashes = [r[0] for r in await conn.execute(text("SELECT token_hash FROM refresh_tokens"))]
    assert data["refresh_token"] not in hashes and len(hashes[0]) == 64


async def test_profile_requires_auth_and_can_be_updated(client):
    assert (await client.get("/api/v1/users/me")).status_code == 401
    data = await register(client)
    updated = await client.patch(
        "/api/v1/users/me",
        json={"full_name": "Renamed Person", "city": "Noida", "phone": "+91 98765 43210"},
        headers=data["headers"],
    )
    assert updated.status_code == 200 and updated.json()["city"] == "Noida"
    assert (await client.get("/api/v1/users/me", headers=data["headers"])).json()["full_name"] == "Renamed Person"
    assert (await client.patch("/api/v1/users/me", json={"phone": "abc"}, headers=data["headers"])).status_code == 422


async def test_invalid_uuid_in_token_subject_is_unauthorized(client):
    assert (
        await client.get("/api/v1/users/me", headers={"authorization": f"Bearer {uuid.uuid4()}"})
    ).status_code == 401
