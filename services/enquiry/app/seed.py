"""Idempotent demo enquiries. Listing facts are read from the Property service API (no cross-database access)."""

import asyncio
from datetime import UTC, datetime, timedelta

import httpx
from estateiq_common.db import make_engine, make_sessionmaker
from estateiq_common.demo import DEMO_CONSUMERS, demo_id
from sqlalchemy.dialects.postgresql import insert

from app.config import get_settings
from app.models import Appointment, Enquiry, StatusHistory

STATUS_CYCLE = ["PENDING", "CONTACTED", "SCHEDULED", "COMPLETED", "PENDING", "CANCELLED", "CONTACTED", "PENDING"]
MESSAGES = [
    "Hello, I would like to know if this demo listing is still available and the earliest viewing slot.",
    "Is the price negotiable? Please share maintenance charges and parking details for this sample property.",
    "Could you share a floor plan and let me know about nearby schools? This is a demonstration enquiry.",
]


async def seed() -> dict:
    settings = get_settings()
    async with httpx.AsyncClient(timeout=10) as http:
        response = await http.get(
            f"{settings.property_service_url}/api/v1/properties", params={"page_size": 24, "sort": "newest"}
        )
        response.raise_for_status()
        listings = response.json()["items"]
    detail_ids = [item["id"] for item in listings][: len(STATUS_CYCLE)]
    engine = make_engine(settings)
    sessionmaker = make_sessionmaker(engine)
    created = 0
    async with sessionmaker() as session, session.begin(), httpx.AsyncClient(timeout=10) as http:
        for index, property_id in enumerate(detail_ids):
            body = (await http.get(f"{settings.property_service_url}/api/v1/properties/{property_id}")).json()
            consumer_email, consumer_name = DEMO_CONSUMERS[index % len(DEMO_CONSUMERS)]
            status = STATUS_CYCLE[index]
            enquiry_id = demo_id("enquiry", index)
            when = datetime.now(UTC) - timedelta(days=index + 1)
            result = await session.execute(
                insert(Enquiry)
                .values(
                    id=enquiry_id,
                    kind="PROPERTY",
                    consumer_id=demo_id("user", consumer_email),
                    agent_id=body["agent_id"],
                    property_id=property_id,
                    property_title=body["title"],
                    property_locality=body["locality"]["name"],
                    property_image_url=body.get("primary_image_url"),
                    contact_name=consumer_name,
                    contact_email=consumer_email,
                    preferred_contact="EMAIL",
                    message=MESSAGES[index % len(MESSAGES)],
                    status=status,
                    created_at=when,
                )
                .on_conflict_do_nothing()
                .returning(Enquiry.id)
            )
            if result.scalar_one_or_none() is None:
                continue
            created += 1
            await session.execute(
                insert(StatusHistory).values(
                    id=demo_id("history", f"{index}:0"),
                    enquiry_id=enquiry_id,
                    to_status="PENDING",
                    note="Enquiry submitted",
                    created_at=when,
                )
            )
            if status != "PENDING":
                await session.execute(
                    insert(StatusHistory).values(
                        id=demo_id("history", f"{index}:1"),
                        enquiry_id=enquiry_id,
                        from_status="PENDING",
                        to_status=status,
                        created_at=when + timedelta(hours=5),
                    )
                )
            if status == "SCHEDULED":
                await session.execute(
                    insert(Appointment).values(
                        id=demo_id("appointment", index),
                        enquiry_id=enquiry_id,
                        consumer_id=demo_id("user", consumer_email),
                        agent_id=body["agent_id"],
                        scheduled_at=datetime.now(UTC) + timedelta(days=3, hours=index),
                        status="CONFIRMED",
                    )
                )
    await engine.dispose()
    return {"enquiries_created": created}


if __name__ == "__main__":
    print(asyncio.run(seed()))
