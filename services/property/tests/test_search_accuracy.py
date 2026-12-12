"""Every result must satisfy every active filter. Builds a grid of listings and checks searches against a
brute-force oracle, so a filter that is dropped, loosened or OR-ed with another shows up immediately."""

import itertools
from decimal import Decimal

import psycopg
import pytest
from estateiq_common.demo import demo_id

from tests.conftest import DWARKA, NOIDA

FARIDABAD, GURUGRAM, GNOIDA = (demo_id("loc", s) for s in ("faridabad", "gurugram", "greater-noida"))
PLACES = {DWARKA: "dwarka", NOIDA: "noida", FARIDABAD: "faridabad", GURUGRAM: "gurugram", GNOIDA: "greater-noida"}
GRID = list(
    itertools.product(PLACES, [1, 2, 3], ["SALE", "RENT"], ["APARTMENT", "VILLA"], ["FURNISHED", "UNFURNISHED"])
)


@pytest.fixture
async def grid(app, database_url, make_property):
    with psycopg.connect(database_url.replace("postgresql+asyncpg://", "postgresql://"), autocommit=True) as conn:
        conn.execute(
            "INSERT INTO localities (id,name,slug,city,state,latitude,longitude) VALUES "
            "(%s,'Faridabad','faridabad','Delhi NCR','Haryana',28.4089,77.3178),"
            "(%s,'Gurugram','gurugram','Delhi NCR','Haryana',28.4595,77.0266),"
            "(%s,'Greater Noida','greater-noida','Delhi NCR','Uttar Pradesh',28.4744,77.504)",
            (FARIDABAD, GURUGRAM, GNOIDA),
        )
    from app.service import _PLACES

    _PLACES.clear()  # new localities were just inserted
    rows = []
    for n, (loc, bhk, listing, ptype, furn) in enumerate(GRID):
        price = Decimal(2_000_000 + n * 150_000) if listing == "SALE" else Decimal(15_000 + n * 400)
        await make_property(
            title=f"{bhk} BHK {ptype} {PLACES[loc]} {listing} {n}",
            bedrooms=bhk,
            locality_id=loc,
            listing_type=listing,
            property_type=ptype,
            furnishing_status=furn,
            price=price,
            latitude=28.4 + n * 0.001,
            longitude=77.0 + n * 0.002,
        )
        rows.append({"loc": PLACES[loc], "bhk": bhk, "listing": listing, "type": ptype, "furn": furn, "price": price})
    return rows


async def fetch_all(client, **params):
    items, page = [], 1
    while True:
        r = await client.get("/api/v1/properties", params={**params, "page": page, "page_size": 60})
        assert r.status_code == 200, r.text
        body = r.json()
        items += body["items"]
        if page >= body["total_pages"]:
            return items, body
        page += 1


def oracle(rows, *, loc=None, bhk=None, listing=None, ptype=None, furn=None, lo=None, hi=None):
    return [
        r
        for r in rows
        if (not loc or r["loc"] in loc)
        and (not bhk or r["bhk"] in bhk)
        and (not listing or r["listing"] == listing)
        and (not ptype or r["type"] in ptype)
        and (not furn or r["furn"] == furn)
        and (lo is None or r["price"] >= lo)
        and (hi is None or r["price"] <= hi)
    ]


CASES = [
    dict(loc=["faridabad"], bhk=[2]),
    dict(loc=["gurugram"], bhk=[3]),
    dict(loc=["faridabad"]),
    dict(bhk=[2]),
    dict(loc=["noida"], bhk=[1], listing="SALE"),
    dict(loc=["dwarka", "noida"], bhk=[1, 2], listing="RENT"),
    dict(loc=["faridabad"], bhk=[2], listing="SALE", hi=Decimal("20000000")),
    dict(bhk=[3], ptype=["VILLA"], furn="FURNISHED"),
    dict(loc=["greater-noida"], listing="SALE", lo=Decimal("17000000"), hi=Decimal("19000000")),
    dict(loc=["noida"], bhk=[2], ptype=["APARTMENT"], listing="RENT", furn="UNFURNISHED"),
]


def to_params(c):
    p = {}
    if c.get("loc"):
        p["locality"] = c["loc"]
    if c.get("bhk"):
        p["bedrooms"] = c["bhk"]
    for key, name in (("listing", "listing_type"), ("ptype", "property_type"), ("furn", "furnishing_status")):
        if c.get(key):
            p[name] = c[key]
    if c.get("lo") is not None:
        p["min_price"] = str(c["lo"])
    if c.get("hi") is not None:
        p["max_price"] = str(c["hi"])
    return p


@pytest.mark.parametrize("case", CASES, ids=[str(sorted(c)) + str(i) for i, c in enumerate(CASES)])
async def test_every_result_satisfies_every_filter(client, grid, case):
    items, body = await fetch_all(client, **to_params(case))
    expected = oracle(grid, **case)
    assert len(items) == body["total"] == len(expected) > 0
    for it in items:
        assert not case.get("loc") or it["locality"]["slug"] in case["loc"]
        assert not case.get("bhk") or it["bedrooms"] in case["bhk"]
        assert not case.get("listing") or it["listing_type"] == case["listing"]
        assert not case.get("ptype") or it["property_type"] in case["ptype"]
        assert not case.get("furn") or it["furnishing_status"] == case["furn"]
        assert case.get("lo") is None or Decimal(str(it["price"])) >= case["lo"]
        assert case.get("hi") is None or Decimal(str(it["price"])) <= case["hi"]


async def test_two_bhk_in_faridabad_never_returns_another_place(client, grid):
    items, body = await fetch_all(client, bedrooms=2, locality="faridabad")
    assert items and {i["locality"]["slug"] for i in items} == {"faridabad"}
    assert {i["bedrooms"] for i in items} == {2}


async def test_locality_accepts_names_aliases_case_and_whitespace(client, grid):
    for value in ("Faridabad", "  FARIDABAD ", "faridabad"):
        items, body = await fetch_all(client, locality=value, bedrooms=2)
        assert {i["locality"]["slug"] for i in items} == {"faridabad"}
        assert body["unknown_localities"] == []
    items, _ = await fetch_all(client, locality="Gurgaon")
    assert {i["locality"]["slug"] for i in items} == {"gurugram"}


async def test_noida_does_not_pull_in_greater_noida(client, grid):
    items, _ = await fetch_all(client, locality="noida")
    assert {i["locality"]["slug"] for i in items} == {"noida"}
    items, _ = await fetch_all(client, locality="greater noida")
    assert {i["locality"]["slug"] for i in items} == {"greater-noida"}


async def test_region_names_expand_to_their_localities(client, grid):
    items, _ = await fetch_all(client, locality="Haryana")
    assert {i["locality"]["slug"] for i in items} == {"faridabad", "gurugram"}
    items, _ = await fetch_all(client, locality="delhi", bedrooms=1)
    assert {i["locality"]["slug"] for i in items} == {"dwarka"}


async def test_unknown_place_returns_nothing_and_says_so(client, grid):
    items, body = await fetch_all(client, locality="Mumbai", bedrooms=2)
    assert items == [] and body["total"] == 0 and body["unknown_localities"] == ["Mumbai"]
    items, body = await fetch_all(client, locality=["faridabad", "Mumbai"])
    assert {i["locality"]["slug"] for i in items} == {"faridabad"} and body["unknown_localities"] == ["Mumbai"]


async def test_pagination_keeps_filters_and_walks_every_row_once(client, grid):
    seen, page = [], 1
    while True:
        r = await client.get(
            "/api/v1/properties", params={"locality": "gurugram", "bedrooms": 2, "page": page, "page_size": 3}
        )
        body = r.json()
        assert all(i["locality"]["slug"] == "gurugram" and i["bedrooms"] == 2 for i in body["items"])
        seen += [i["id"] for i in body["items"]]
        if page >= body["total_pages"]:
            break
        page += 1
    expected = oracle(grid, loc=["gurugram"], bhk=[2])
    assert len(seen) == len(set(seen)) == len(expected) == body["total"]


@pytest.mark.parametrize("sort", ["price_asc", "price_desc", "area_desc", "newest"])
async def test_sorting_applies_to_the_filtered_set(client, grid, sort):
    items, body = await fetch_all(client, locality="faridabad", listing_type="SALE", sort=sort)
    assert body["total"] == len(oracle(grid, loc=["faridabad"], listing="SALE"))
    assert {i["locality"]["slug"] for i in items} == {"faridabad"} and {i["listing_type"] for i in items} == {"SALE"}
    prices = [Decimal(str(i["price"])) for i in items]
    if sort == "price_asc":
        assert prices == sorted(prices)
    if sort == "price_desc":
        assert prices == sorted(prices, reverse=True)


async def test_near_combines_with_other_filters(client, grid):
    r = await client.get(
        "/api/v1/properties",
        params={
            "near_lat": 28.4,
            "near_lon": 77.0,
            "radius_m": 50_000,
            "bedrooms": 2,
            "locality": "faridabad",
            "sort": "distance",
            "page_size": 60,
        },
    )
    assert r.status_code == 200, r.text
    items = r.json()["items"]
    assert items and all(i["bedrooms"] == 2 and i["locality"]["slug"] == "faridabad" for i in items)
    tight = await client.get(
        "/api/v1/properties", params={"near_lat": 28.4, "near_lon": 77.0, "radius_m": 300, "bedrooms": 3}
    )
    assert all(i["bedrooms"] == 3 for i in tight.json()["items"])


async def test_invalid_inputs_are_rejected_cleanly(client, grid):
    for params in (
        {"bedrooms": "two"},
        {"min_price": -5},
        {"min_price": 9, "max_price": 3},
        {"sort": "distance"},
        {"near_lat": 28.4},
        {"listing_type": "LEASE"},
    ):
        assert (await client.get("/api/v1/properties", params=params)).status_code in (400, 422), params
    body = (await client.get("/api/v1/properties", params={"locality": ""})).json()
    assert body["total"] == len(GRID)  # an empty value is "no filter", not "nothing"
