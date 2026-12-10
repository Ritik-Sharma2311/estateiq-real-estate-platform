"""initial user schema

Revision ID: 0001
Revises:
"""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

SCHEMA = [
    """CREATE TABLE users (
        id uuid PRIMARY KEY,
        email varchar(254) NOT NULL,
        password_hash varchar(255) NOT NULL,
        role varchar(20) NOT NULL DEFAULT 'CONSUMER' CHECK (role IN ('CONSUMER','AGENT','ADMIN')),
        is_active boolean NOT NULL DEFAULT true,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        last_login_at timestamptz
    )""",
    "CREATE UNIQUE INDEX uq_users_email_lower ON users (lower(email))",
    "CREATE INDEX idx_users_role_created ON users (role, created_at DESC)",
    """CREATE TABLE user_profiles (
        user_id uuid PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
        full_name varchar(120) NOT NULL,
        phone varchar(20),
        city varchar(80),
        about varchar(500),
        updated_at timestamptz NOT NULL DEFAULT now()
    )""",
    """CREATE TABLE favorites (
        id uuid PRIMARY KEY,
        user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        property_id uuid NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT uq_favorites_user_property UNIQUE (user_id, property_id)
    )""",
    "CREATE INDEX idx_favorites_user_created ON favorites (user_id, created_at DESC)",
    """CREATE TABLE refresh_tokens (
        id uuid PRIMARY KEY,
        user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        family_id uuid NOT NULL,
        token_hash varchar(64) NOT NULL UNIQUE,
        expires_at timestamptz NOT NULL,
        revoked_at timestamptz,
        replaced_by uuid,
        created_at timestamptz NOT NULL DEFAULT now()
    )""",
    "CREATE INDEX idx_refresh_tokens_family ON refresh_tokens (family_id)",
    "CREATE INDEX idx_refresh_tokens_user_active ON refresh_tokens (user_id) WHERE revoked_at IS NULL",
    """CREATE TABLE user_outbox (
        id uuid PRIMARY KEY,
        event_type varchar NOT NULL,
        payload jsonb NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now(),
        published_at timestamptz,
        attempts integer NOT NULL DEFAULT 0,
        last_error text
    )""",
    "CREATE INDEX idx_user_outbox_pending ON user_outbox (created_at) WHERE published_at IS NULL",
]


def upgrade() -> None:
    for statement in SCHEMA:
        op.execute(statement)


def downgrade() -> None:
    for table in ("user_outbox", "refresh_tokens", "favorites", "user_profiles", "users"):
        op.execute(f"DROP TABLE IF EXISTS {table} CASCADE")
