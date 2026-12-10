from decimal import Decimal

import pytest

from tests.conftest import NOIDA


@pytest.fixture
async def catalogue(make_property):
    await make_property(title="Cheap 1 BHK flat Dwarka", bedrooms=1, price=Decimal("3000000"), area_sqft=550)
    await make_property(title="Mid 2 BHK Dwarka", bedrooms=2, price=Decimal("6000000"), area_sqft=900)
    await make_property(
        title="Large 3 BHK Noida",
        bedrooms=3,
        price=Decimal("9000000"),
        locality_id=NOIDA,
        area_sqft=1400,
        latitude=28.5355,
        longitude=77.391,
    )
    await make_property(
        title="Rental 2 BHK Noida",
        bedrooms=2,
        listing_type="RENT",
        price=Decimal("30000"),
        locality_id=NOIDA,
        furnishing_status="FURNISHED",
        latitude=28.5355,
        longitude=77.391,
    )
    await make_property(
        title="Luxury villa with pool Gurugram",
        property_type="VILLA",
        bedrooms=5,
        price=Decimal("90000000"),
        area_sqft=4000,
    )
    await make_property(title="Hidden draft", status="DRAFT")


async def titles(client, **params) -> list[str]:
    response = await client.get("/api/v1/properties", params=params)
    assert response.status_code == 200, response.text
    return [p["title"] for p in response.json()["items"]]


async def test_defaults_hide_drafts(client, catalogue):
    body = (await client.get("/api/v1/properties")).json()
    assert body["total"] == 5
    assert "Hidden draft" not in [p["title"] for p in body["items"]]
    assert (await client.get("/api/v1/properties")).headers["x-total-count"] == "5"


async def test_filters_combine(client, catalogue):
    assert await titles(client, listing_type="RENT") == ["Rental 2 BHK Noida"]
    assert await titles(client, locality="noida", listing_type="SALE") == ["Large 3 BHK Noida"]
    assert set(await titles(client, bedrooms=[1, 2], listing_type="SALE")) == {
        "Cheap 1 BHK flat Dwarka",
        "Mid 2 BHK Dwarka",
    }
    assert await titles(client, min_price=5_000_000, max_price=7_000_000) == ["Mid 2 BHK Dwarka"]
    assert await titles(client, property_type="VILLA") == ["Luxury villa with pool Gurugram"]
    assert await titles(client, furnishing_status="FURNISHED") == ["Rental 2 BHK Noida"]
    assert await titles(client, bedrooms=5) == ["Luxury villa with pool Gurugram"]  # 5 means "5+"


async def test_full_text_search_matches_stemmed_words(client, catalogue):
    assert await titles(client, q="villa pool") == ["Luxury villa with pool Gurugram"]
    assert await titles(client, q="flats") == ["Cheap 1 BHK flat Dwarka"]  # 'flats' stems to 'flat'
    assert await titles(client, q="zzzzz") == []


async def test_sorting(client, catalogue):
    asc = await client.get("/api/v1/properties", params={"sort": "price_asc", "listing_type": "SALE"})
    prices = [Decimal(p["price"]) for p in asc.json()["items"]]
    assert prices == sorted(prices)
    desc = await client.get("/api/v1/properties", params={"sort": "price_desc", "listing_type": "SALE"})
    assert [Decimal(p["price"]) for p in desc.json()["items"]] == sorted(prices, reverse=True)
    area = await client.get("/api/v1/properties", params={"sort": "area_desc"})
    areas = [p["area_sqft"] for p in area.json()["items"]]
    assert areas == sorted(areas, reverse=True)


async def test_offset_pagination(client, catalogue):
    first = (await client.get("/api/v1/properties", params={"page_size": 2, "page": 1, "sort": "price_asc"})).json()
    second = (await client.get("/api/v1/properties", params={"page_size": 2, "page": 2, "sort": "price_asc"})).json()
    assert first["total"] == 5 and first["total_pages"] == 3
    assert not {p["id"] for p in first["items"]} & {p["id"] for p in second["items"]}


async def test_cursor_pagination_walks_every_row_once(client, catalogue):
    seen, cursor = [], None
    for _ in range(10):
        params = {"page_size": 2, "sort": "price_desc"}
        if cursor:
            params["cursor"] = cursor
        body = (await client.get("/api/v1/properties", params=params)).json()
        seen += [p["id"] for p in body["items"]]
        cursor = body["next_cursor"]
        if not cursor:
            break
    assert len(seen) == 5 and len(set(seen)) == 5


async def test_invalid_filters_are_rejected(client):
    assert (await client.get("/api/v1/properties", params={"min_price": 10, "max_price": 5})).status_code == 400
    assert (await client.get("/api/v1/properties", params={"sort": "bogus"})).status_code == 422
    assert (await client.get("/api/v1/properties", params={"page_size": 500})).status_code == 422


async def test_manage_view_requires_agent_and_scopes_to_owner(client, catalogue, agent, other_agent, admin, consumer):
    assert (await client.get("/api/v1/properties", params={"manage": True})).status_code == 400
    assert (await client.get("/api/v1/properties", params={"manage": True}, headers=consumer)).status_code == 400
    mine = (await client.get("/api/v1/properties", params={"manage": True}, headers=agent)).json()
    assert mine["total"] == 6 and "Hidden draft" in [p["title"] for p in mine["items"]]
    assert (await client.get("/api/v1/properties", params={"manage": True}, headers=other_agent)).json()["total"] == 0
    assert (await client.get("/api/v1/properties", params={"manage": True, "status": "DRAFT"}, headers=admin)).json()[
        "total"
    ] == 1


async def test_nearby_uses_postgis_distance(client, catalogue):
    response = await client.get("/api/v1/properties/nearby", params={"lat": 28.59, "lon": 77.05, "radius_m": 2000})
    assert response.status_code == 200
    items = response.json()
    assert items and all(i["locality"]["slug"] == "dwarka" for i in items)
    distances = [i["distance_m"] for i in items]
    assert distances == sorted(distances) and max(distances) <= 2000
    far = await client.get("/api/v1/properties/nearby", params={"lat": 28.5355, "lon": 77.391, "radius_m": 500})
    assert {i["locality"]["slug"] for i in far.json()} == {"noida"}


async def test_nearby_validates_coordinates(client):
    assert (await client.get("/api/v1/properties/nearby", params={"lat": 120, "lon": 77})).status_code == 422
    assert (await client.get("/api/v1/properties/nearby", params={"lat": 28, "lon": 200})).status_code == 422


async def test_ids_filter_supports_favorites_lookup(client, make_property):
    a = await make_property(title="Favourite one")
    await make_property(title="Not requested")
    response = await client.get("/api/v1/properties", params={"ids": str(a)})
    assert [p["id"] for p in response.json()["items"]] == [str(a)]


async def test_list_query_count_has_no_n_plus_one(client, app, make_property):
    from sqlalchemy import event

    for i in range(8):
        await make_property(title=f"Listing number {i}")
    statements: list[str] = []

    @event.listens_for(app.state.engine.sync_engine, "before_cursor_execute")
    def count(conn, cursor, statement, *args):
        statements.append(statement)

    await client.get("/api/v1/properties", params={"page_size": 8})
    # count + page + images (selectinload) -- independent of the number of rows returned
    assert len(statements) <= 3, statements


async def test_malformed_ids_are_rejected(client):
    assert (await client.get("/api/v1/properties", params={"ids": "nope"})).status_code == 400
