import os

from alembic import context
from app.models import Base
from estateiq_common.config import sync_database_url
from sqlalchemy import create_engine

config = context.config
target_metadata = Base.metadata


def _sync_url() -> str:
    return sync_database_url(os.environ["DATABASE_URL"])


def run_migrations_online() -> None:
    engine = create_engine(_sync_url())
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


run_migrations_online()
