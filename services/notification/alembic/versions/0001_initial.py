"""initial notification schema

Revision ID: 0001
Revises:
"""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

SCHEMA = [
    """CREATE TABLE notifications (
        id uuid PRIMARY KEY,
        user_id uuid NOT NULL,
        type varchar(50) NOT NULL,
        title varchar(200) NOT NULL,
        body text NOT NULL,
        data jsonb NOT NULL DEFAULT '{}'::jsonb,
        is_read boolean NOT NULL DEFAULT false,
        read_at timestamptz,
        source_event_id uuid,
        created_at timestamptz NOT NULL DEFAULT now()
    )""",
    "CREATE INDEX idx_notifications_user_created ON notifications (user_id, created_at DESC)",
    "CREATE INDEX idx_notifications_user_unread ON notifications (user_id) WHERE is_read = false",
    """CREATE TABLE notification_deliveries (
        id uuid PRIMARY KEY,
        notification_id uuid REFERENCES notifications(id) ON DELETE CASCADE,
        user_id uuid NOT NULL,
        channel varchar(10) NOT NULL CHECK (channel IN ('IN_APP','EMAIL')),
        provider varchar(30) NOT NULL,
        recipient varchar(254),
        status varchar(10) NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING','SENT','FAILED')),
        attempts integer NOT NULL DEFAULT 0,
        last_error varchar(300),
        source_event_id uuid,
        sent_at timestamptz,
        created_at timestamptz NOT NULL DEFAULT now()
    )""",
    "CREATE INDEX idx_deliveries_created ON notification_deliveries (created_at DESC)",
    "CREATE INDEX idx_deliveries_status ON notification_deliveries (status) WHERE status <> 'SENT'",
    """CREATE TABLE notification_preferences (
        user_id uuid PRIMARY KEY,
        email_enabled boolean NOT NULL DEFAULT true,
        in_app_enabled boolean NOT NULL DEFAULT true,
        updated_at timestamptz NOT NULL DEFAULT now()
    )""",
    """CREATE TABLE processed_events (
        consumer varchar NOT NULL,
        event_id uuid NOT NULL,
        processed_at timestamptz NOT NULL DEFAULT now(),
        PRIMARY KEY (consumer, event_id)
    )""",
]


def upgrade() -> None:
    for statement in SCHEMA:
        op.execute(statement)


def downgrade() -> None:
    for table in ("processed_events", "notification_preferences", "notification_deliveries", "notifications"):
        op.execute(f"DROP TABLE IF EXISTS {table} CASCADE")
