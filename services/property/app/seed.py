"""Deterministic, idempotent demo data. Every record is fictional and flagged `is_demo`."""

import asyncio
import random
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from estateiq_common.db import make_engine, make_sessionmaker
from estateiq_common.demo import DEMO_AGENTS, demo_id
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert

from app.config import get_settings
from app.models import Amenity, Locality, PriceHistory, Property, PropertyImage, property_amenities

# name, slug, lat, lon, price/sqft range (sale), rent/sqft range (monthly)
LOCALITIES = [
    ("Dwarka", "dwarka", 28.5921, 77.0460, (9000, 13500), (24, 38)),
    ("Rohini", "rohini", 28.7495, 77.0565, (8000, 12500), (20, 34)),
    ("Janakpuri", "janakpuri", 28.6219, 77.0878, (12000, 18500), (28, 45)),
    ("Noida", "noida", 28.5355, 77.3910, (6800, 10500), (20, 36)),
    ("Greater Noida", "greater-noida", 28.4744, 77.5040, (4200, 6800), (14, 26)),
    ("Gurugram", "gurugram", 28.4595, 77.0266, (11500, 21000), (30, 62)),
    ("Faridabad", "faridabad", 28.4089, 77.3178, (4600, 7800), (14, 28)),
    ("Vasant Kunj", "vasant-kunj", 28.5200, 77.1590, (21000, 36000), (45, 85)),
    ("Indirapuram", "indirapuram", 28.6460, 77.3690, (7200, 10800), (20, 34)),
]
STATE_BY_SLUG = {
    "dwarka": "Delhi",
    "rohini": "Delhi",
    "janakpuri": "Delhi",
    "vasant-kunj": "Delhi",
    "gurugram": "Haryana",
    "faridabad": "Haryana",
    "noida": "Uttar Pradesh",
    "greater-noida": "Uttar Pradesh",
    "indirapuram": "Uttar Pradesh",
}
AMENITIES = [
    ("Car Parking", "car-parking", "car"),
    ("Power Backup", "power-backup", "zap"),
    ("Lift", "lift", "arrow-up-down"),
    ("Swimming Pool", "swimming-pool", "waves"),
    ("Gymnasium", "gymnasium", "dumbbell"),
    ("Clubhouse", "clubhouse", "building"),
    ("24x7 Security", "security", "shield"),
    ("CCTV Surveillance", "cctv", "video"),
    ("Children's Play Area", "play-area", "baby"),
    ("Landscaped Garden", "garden", "trees"),
    ("Metro Nearby", "metro-nearby", "train"),
    ("Rainwater Harvesting", "rainwater", "droplets"),
    ("Intercom", "intercom", "phone"),
    ("Visitor Parking", "visitor-parking", "parking-square"),
    ("Gated Community", "gated", "door-closed"),
    ("Modular Kitchen", "modular-kitchen", "cooking-pot"),
]
TYPES = ["APARTMENT"] * 6 + ["BUILDER_FLOOR"] * 2 + ["VILLA", "INDEPENDENT_HOUSE", "STUDIO", "PLOT"]
STATUS_POOL = ["ACTIVE"] * 17 + ["UNDER_OFFER", "SOLD", "RENTED", "DRAFT"]
STYLES = ["Sunlit", "Spacious", "Elegant", "Modern", "Well-ventilated", "Corner", "Park-facing", "Premium"]


def _pool(prefix: str, count: int, alt: str) -> list[tuple[str, str]]:
    return [(f"{prefix}-{n}", alt) for n in range(1, count + 1)]


APARTMENT_COVERS = _pool("exterior-apartment", 5, "Apartment building exterior") + _pool(
    "exterior-highrise", 4, "High-rise apartment towers"
)
HOUSE_COVERS = _pool("exterior-house", 8, "House exterior")
VILLA_COVERS = _pool("exterior-villa", 7, "Villa exterior")
COVERS = {
    "APARTMENT": APARTMENT_COVERS,
    "BUILDER_FLOOR": HOUSE_COVERS[:5] + APARTMENT_COVERS[:3],
    "VILLA": VILLA_COVERS,
    "INDEPENDENT_HOUSE": HOUSE_COVERS,
    "STUDIO": _pool("interior-living", 6, "Studio living area"),
    "PLOT": [("neighbourhood-1", "Neighbourhood homes")] + VILLA_COVERS[:2] + HOUSE_COVERS[:2],
}
GALLERY = (
    _pool("interior-living", 6, "Living room")
    + _pool("interior-bedroom", 5, "Bedroom")
    + _pool("interior-kitchen", 4, "Kitchen")
    + [("interior-view-1", "View from the window"), ("balcony-1", "Balcony")]
)
PROPERTY_COUNT = 120


def _pick_images(i: int, ptype: str, last_used: dict[str, int]) -> list[tuple[str, str]]:
    """The cover is the type's photo that has gone unused the longest, so neighbouring listings never share one."""
    rng = random.Random(f"images-{i}")  # separate stream, so listing data stays identical to earlier seeds
    cover = min(COVERS[ptype], key=lambda c: last_used.get(c[0], 0))
    last_used[cover[0]] = i
    gallery = [g for g in GALLERY if g[0] != cover[0]]
    return [cover, *rng.sample(gallery, rng.randint(3, 5))]


def build_properties() -> list[dict]:
    rng = random.Random(42)
    rows = []
    last_used: dict[str, int] = {}
    for i in range(1, PROPERTY_COUNT + 1):
        name, slug, lat, lon, sale_range, rent_range = LOCALITIES[(i - 1) % len(LOCALITIES)]
        ptype = rng.choice(TYPES)
        listing = "RENT" if rng.random() < 0.38 else "SALE"
        if ptype == "PLOT":
            listing, bhk, bath, area = "SALE", 0, 0, rng.choice([900, 1200, 1800, 2400])
        elif ptype == "STUDIO":
            bhk, bath, area = 0, 1, rng.randint(320, 520)
        elif ptype in ("VILLA", "INDEPENDENT_HOUSE"):
            bhk = rng.choice([3, 4, 4, 5, 6])
            bath, area = bhk, rng.randint(1800, 4200)
        else:
            bhk = rng.choice([1, 2, 2, 3, 3, 3, 4])
            bath, area = max(1, bhk - rng.choice([0, 0, 1])), 380 + bhk * rng.randint(330, 480)
        if listing == "SALE":
            raw = area * rng.randint(*sale_range)
            price = Decimal(round(raw, -4))
        else:
            price = Decimal(round(area * rng.randint(*rent_range), -2))
        agent_email, agent_name = DEMO_AGENTS[i % len(DEMO_AGENTS)]
        shape = ptype.replace("_", " ").title()
        title = (
            f"{rng.choice(STYLES)} {bhk} BHK {shape} in {name}" if bhk else f"{rng.choice(STYLES)} {shape} in {name}"
        )
        status = rng.choice(STATUS_POOL)
        if status == "SOLD" and listing == "RENT":
            status = "RENTED"
        if status == "RENTED" and listing == "SALE":
            status = "SOLD"
        rows.append(
            {
                "id": demo_id("property", i),
                "title": title,
                "description": (
                    f"Fictional demonstration listing for EstateIQ. {rng.choice(STYLES)} {shape.lower()} of {area} sq ft "
                    f"in {name}, designed to showcase search, filtering and comparison features. "
                    "Details, pricing and photographs are illustrative sample data and do not describe a real property."
                ),
                "property_type": ptype,
                "listing_type": listing,
                "price": price,
                "area_sqft": area,
                "bedrooms": bhk,
                "bathrooms": bath,
                "furnishing_status": rng.choice(["UNFURNISHED", "SEMI_FURNISHED", "FURNISHED"]),
                "address": f"Demo Plot {i}, Sample Residency Road, {name}",
                "latitude": round(lat + rng.uniform(-0.018, 0.018), 6),
                "longitude": round(lon + rng.uniform(-0.018, 0.018), 6),
                "status": status,
                "agent_id": demo_id("user", agent_email),
                "agent_name": agent_name,
                "is_demo": True,
                "favorite_count": 0,
                "view_count": rng.randint(5, 400),
                "_n": i,
                "_slug": slug,
                "_amenities": rng.sample(range(len(AMENITIES)), rng.randint(4, 9)),
                "_images": _pick_images(i, ptype, last_used),
            }
        )
    return rows


async def seed() -> dict:
    engine = make_engine(get_settings())
    sessionmaker = make_sessionmaker(engine)
    props = build_properties()
    now = datetime.now(UTC).replace(tzinfo=None)
    async with sessionmaker() as session, session.begin():
        await session.execute(
            insert(Locality)
            .values(
                [
                    {
                        "id": demo_id("locality", s),
                        "name": n,
                        "slug": s,
                        "city": "Delhi NCR",
                        "state": STATE_BY_SLUG[s],
                        "latitude": la,
                        "longitude": lo,
                    }
                    for n, s, la, lo, _, _ in LOCALITIES
                ]
            )
            .on_conflict_do_nothing(index_elements=[Locality.id])
        )
        await session.execute(
            insert(Amenity)
            .values([{"id": demo_id("amenity", s), "name": n, "slug": s, "icon": ic} for n, s, ic in AMENITIES])
            .on_conflict_do_nothing(index_elements=[Amenity.id])
        )
        for p in props:
            slug, amen, imgs = p.pop("_slug"), p.pop("_amenities"), p.pop("_images")
            # Spread creation times so "newest first" follows the listing number (neighbouring cards get different photos).
            created = now - timedelta(minutes=PROPERTY_COUNT - p["_n"])
            row = {
                **{k: v for k, v in p.items() if k != "_n"},
                "locality_id": demo_id("locality", slug),
                "created_at": created,
            }
            keep = {"id", "view_count", "favorite_count"}
            await session.execute(
                insert(Property)
                .values(row)
                .on_conflict_do_update(
                    index_elements=[Property.id], set_={k: v for k, v in row.items() if k not in keep}
                )
            )
            await session.execute(
                insert(property_amenities)
                .values([{"property_id": p["id"], "amenity_id": demo_id("amenity", AMENITIES[a][1])} for a in amen])
                .on_conflict_do_nothing()
            )
            await session.execute(delete(PropertyImage).where(PropertyImage.property_id == p["id"]))
            await session.execute(
                insert(PropertyImage)
                .values(
                    [
                        {
                            "id": demo_id("image", f"{p['id']}:{pos}"),
                            "property_id": p["id"],
                            "url": f"/photos/{n}.jpg",
                            "alt_text": f"{p['title']} – {alt}",
                            "position": pos,
                            "is_primary": pos == 0,
                        }
                        for pos, (n, alt) in enumerate(imgs)
                    ]
                )
                .on_conflict_do_nothing(index_elements=[PropertyImage.id])
            )
            await session.execute(
                insert(PriceHistory)
                .values({"id": demo_id("price", p["id"]), "property_id": p["id"], "price": p["price"]})
                .on_conflict_do_nothing(index_elements=[PriceHistory.id])
            )
        total = len((await session.execute(select(Property.id).where(Property.is_demo))).all())
    await engine.dispose()
    return {"demo_properties": total}


if __name__ == "__main__":
    print(asyncio.run(seed()))
