import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from tests.conftest import register


async def outbox(app):
    async with app.state.engine.connect() as conn:
        return [
            (r[0], r[1]["payload"]["action"])
            for r in await conn.execute(
                text(
                    "SELECT event_type, payload FROM user_outbox WHERE event_type='user.favorited_property' ORDER BY created_at"
                )
            )
        ]


async def test_favorites_are_private_idempotent_and_emit_events(client, app):
    alice, bob = await register(client), await register(client)
    pid = uuid.uuid4()
    assert (await client.put(f"/api/v1/favorites/{pid}", headers=alice["headers"])).status_code == 200
    assert (await client.put(f"/api/v1/favorites/{pid}", headers=alice["headers"])).status_code == 200  # idempotent
    assert [f["property_id"] for f in (await client.get("/api/v1/favorites", headers=alice["headers"])).json()] == [
        str(pid)
    ]
    assert (await client.get("/api/v1/favorites", headers=bob["headers"])).json() == []  # another consumer sees nothing
    assert await outbox(app) == [("user.favorited_property", "added")]  # one event despite two PUTs
    assert (await client.delete(f"/api/v1/favorites/{pid}", headers=bob["headers"])).status_code == 204  # no-op for bob
    assert (await client.get("/api/v1/favorites", headers=alice["headers"])).json() != []
    assert (await client.delete(f"/api/v1/favorites/{pid}", headers=alice["headers"])).status_code == 204
    assert await outbox(app) == [("user.favorited_property", "added"), ("user.favorited_property", "removed")]


async def test_favorites_require_authentication(client):
    assert (await client.get("/api/v1/favorites")).status_code == 401
    assert (await client.put(f"/api/v1/favorites/{uuid.uuid4()}")).status_code == 401


async def test_database_enforces_unique_favorites(client, app):
    user = await register(client)
    pid = uuid.uuid4()
    async with app.state.engine.begin() as conn:
        for _ in range(1):
            await conn.execute(
                text("INSERT INTO favorites (id,user_id,property_id) VALUES (gen_random_uuid(),:u,:p)"),
                {"u": user["user"]["id"], "p": pid},
            )
    with pytest.raises(IntegrityError):
        async with app.state.engine.begin() as conn:
            await conn.execute(
                text("INSERT INTO favorites (id,user_id,property_id) VALUES (gen_random_uuid(),:u,:p)"),
                {"u": user["user"]["id"], "p": pid},
            )


async def test_admin_endpoints_enforce_roles(client, make_admin):
    consumer = await register(client)
    admin = await make_admin(client)
    assert (await client.get("/api/v1/admin/users")).status_code == 401
    assert (await client.get("/api/v1/admin/users", headers=consumer["headers"])).status_code == 403
    listing = (await client.get("/api/v1/admin/users", headers=admin["headers"])).json()
    assert listing["total"] == 2
    created = await client.post(
        "/api/v1/admin/users",
        json={"email": "agent@example.com", "password": "Passw0rd!x", "full_name": "New Agent", "role": "AGENT"},
        headers=admin["headers"],
    )
    assert created.status_code == 201 and created.json()["role"] == "AGENT"
    agent_login = (
        await client.post("/api/v1/auth/login", json={"email": "agent@example.com", "password": "Passw0rd!x"})
    ).json()
    agent_headers = {"authorization": f"Bearer {agent_login['access_token']}"}
    # an agent can never reach administration or promote anyone
    assert (await client.get("/api/v1/admin/users", headers=agent_headers)).status_code == 403
    target = consumer["user"]["id"]
    assert (
        await client.patch(f"/api/v1/admin/users/{target}", json={"role": "ADMIN"}, headers=agent_headers)
    ).status_code == 403
    promoted = await client.patch(f"/api/v1/admin/users/{target}", json={"role": "AGENT"}, headers=admin["headers"])
    assert promoted.json()["role"] == "AGENT"


async def test_admin_cannot_modify_self_and_deactivation_revokes_sessions(client, make_admin):
    admin = await make_admin(client)
    me = admin["user"]["id"]
    assert (
        await client.patch(f"/api/v1/admin/users/{me}", json={"is_active": False}, headers=admin["headers"])
    ).status_code == 403
    victim = await register(client)
    await client.patch(
        f"/api/v1/admin/users/{victim['user']['id']}", json={"is_active": False}, headers=admin["headers"]
    )
    assert (
        await client.post("/api/v1/auth/refresh", json={"refresh_token": victim["refresh_token"]})
    ).status_code == 401
    assert (
        await client.post("/api/v1/auth/login", json={"email": victim["email"], "password": "Passw0rd!x"})
    ).status_code == 401


async def test_user_search_and_stats(client, make_admin):
    admin = await make_admin(client)
    await register(client, "findme@example.com", name="Findable Person")
    found = (await client.get("/api/v1/admin/users", params={"q": "findable"}, headers=admin["headers"])).json()
    assert found["total"] == 1
    stats = (await client.get("/api/v1/admin/users/stats", headers=admin["headers"])).json()
    assert stats["total"] == 2 and stats["admins"] == 1 and stats["consumers"] == 1
