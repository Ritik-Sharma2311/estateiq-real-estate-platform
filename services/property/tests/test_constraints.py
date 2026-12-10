import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from tests.conftest import DWARKA


async def insert(app, **overrides):
    values = {
        "price": 100,
        "lat": 28.5,
        "lon": 77.0,
        "ptype": "APARTMENT",
        "status": "ACTIVE",
        "loc": str(DWARKA),
        "beds": 2,
    }
    values.update(overrides)
    async with app.state.engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO properties (id,title,description,property_type,listing_type,price,area_sqft,bedrooms,bathrooms,"
                "locality_id,address,latitude,longitude,status,agent_id,agent_name) VALUES (gen_random_uuid(),'t','d',:ptype,'SALE',:price,100,:beds,1,"
                ":loc,'a',:lat,:lon,:status,gen_random_uuid(),'x')"
            ),
            values,
        )


@pytest.mark.parametrize(
    "bad",
    [
        {"price": 0},
        {"price": -1},
        {"lat": 91},
        {"lon": 181},
        {"ptype": "CASTLE"},
        {"status": "LOST"},
        {"beds": 11},
        {"loc": "00000000-0000-4000-8000-000000000001"},
    ],
)
async def test_database_rejects_invalid_rows(app, bad):
    with pytest.raises(IntegrityError):
        await insert(app, **bad)


async def test_generated_columns_and_indexes_exist(app):
    await insert(app)
    async with app.state.engine.connect() as conn:
        row = (
            await conn.execute(text("SELECT ST_AsText(location::geometry), search_vector IS NOT NULL FROM properties"))
        ).one()
        assert row[0] == "POINT(77 28.5)" and row[1] is True
        names = {
            r[0] for r in await conn.execute(text("SELECT indexname FROM pg_indexes WHERE tablename='properties'"))
        }
    assert {
        "idx_properties_locality_price",
        "idx_properties_listing_status",
        "idx_properties_bedrooms_price",
        "idx_properties_location",
        "idx_properties_search_vector",
    } <= names


async def test_money_is_numeric(app):
    async with app.state.engine.connect() as conn:
        kind = (
            await conn.execute(
                text(
                    "SELECT data_type FROM information_schema.columns WHERE table_name='properties' AND column_name='price'"
                )
            )
        ).scalar_one()
    assert kind == "numeric"
