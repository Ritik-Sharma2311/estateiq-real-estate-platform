"""Idempotent demo accounts (local-only credentials, documented in the README)."""

import asyncio

from estateiq_common.db import make_engine, make_sessionmaker
from estateiq_common.demo import DEMO_ADMIN, DEMO_AGENTS, DEMO_CONSUMERS, DEMO_PASSWORD, demo_id
from sqlalchemy.dialects.postgresql import insert

from app.config import get_settings
from app.models import User, UserProfile
from app.service import hasher


async def seed() -> dict:
    engine = make_engine(get_settings())
    sessionmaker = make_sessionmaker(engine)
    accounts = (
        [(DEMO_ADMIN, "EstateIQ Admin (Demo)", "ADMIN")]
        + [(e, n, "AGENT") for e, n in DEMO_AGENTS]
        + [(e, n, "CONSUMER") for e, n in DEMO_CONSUMERS]
    )
    password_hash = hasher.hash(DEMO_PASSWORD)
    created = 0
    async with sessionmaker() as session, session.begin():
        for email, name, role in accounts:
            uid = demo_id("user", email)
            result = await session.execute(
                insert(User)
                .values(id=uid, email=email, password_hash=password_hash, role=role)
                .on_conflict_do_nothing()
                .returning(User.id)
            )
            if result.scalar_one_or_none():
                created += 1
                await session.execute(insert(UserProfile).values(user_id=uid, full_name=name, city="Delhi NCR"))
    await engine.dispose()
    return {"accounts_created": created, "accounts_total": len(accounts)}


if __name__ == "__main__":
    print(asyncio.run(seed()))
