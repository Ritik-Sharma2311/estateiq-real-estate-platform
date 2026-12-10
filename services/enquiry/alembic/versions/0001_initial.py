"""initial enquiry schema

Revision ID: 0001
Revises:
"""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

SCHEMA = [
    """CREATE TABLE enquiries (
        id uuid PRIMARY KEY,
        kind varchar(10) NOT NULL DEFAULT 'PROPERTY' CHECK (kind IN ('PROPERTY','GENERAL')),
        consumer_id uuid,
        agent_id uuid,
        property_id uuid,
        property_title varchar(200),
        property_locality varchar(80),
        property_image_url varchar(500),
        contact_name varchar(120) NOT NULL,
        contact_email varchar(254) NOT NULL,
        contact_phone varchar(20),
        preferred_contact varchar(10) NOT NULL DEFAULT 'EMAIL' CHECK (preferred_contact IN ('EMAIL','PHONE')),
        message text NOT NULL,
        status varchar(12) NOT NULL DEFAULT 'PENDING'
            CHECK (status IN ('PENDING','CONTACTED','SCHEDULED','COMPLETED','CANCELLED')),
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT ck_property_enquiry_has_target CHECK (kind = 'GENERAL' OR (property_id IS NOT NULL AND consumer_id IS NOT NULL))
    )""",
    "CREATE INDEX idx_enquiries_consumer_created ON enquiries (consumer_id, created_at DESC)",
    "CREATE INDEX idx_enquiries_agent_status ON enquiries (agent_id, status, created_at DESC)",
    "CREATE INDEX idx_enquiries_status_created ON enquiries (status, created_at DESC)",
    "CREATE INDEX idx_enquiries_property ON enquiries (property_id)",
    """CREATE UNIQUE INDEX uq_enquiries_open_per_consumer_property ON enquiries (consumer_id, property_id)
        WHERE status IN ('PENDING','CONTACTED','SCHEDULED') AND property_id IS NOT NULL""",
    """CREATE TABLE enquiry_status_history (
        id uuid PRIMARY KEY,
        enquiry_id uuid NOT NULL REFERENCES enquiries(id) ON DELETE CASCADE,
        from_status varchar(12),
        to_status varchar(12) NOT NULL,
        changed_by uuid,
        note varchar(300),
        created_at timestamptz NOT NULL DEFAULT now()
    )""",
    "CREATE INDEX idx_status_history_enquiry ON enquiry_status_history (enquiry_id, created_at)",
    """CREATE TABLE appointments (
        id uuid PRIMARY KEY,
        enquiry_id uuid NOT NULL REFERENCES enquiries(id) ON DELETE CASCADE,
        consumer_id uuid NOT NULL,
        agent_id uuid,
        scheduled_at timestamptz NOT NULL,
        status varchar(12) NOT NULL DEFAULT 'REQUESTED'
            CHECK (status IN ('REQUESTED','CONFIRMED','CANCELLED','COMPLETED')),
        notes varchar(300),
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now()
    )""",
    "CREATE INDEX idx_appointments_consumer_when ON appointments (consumer_id, scheduled_at)",
    "CREATE INDEX idx_appointments_agent_when ON appointments (agent_id, scheduled_at)",
    "CREATE INDEX idx_appointments_enquiry ON appointments (enquiry_id)",
    """CREATE TABLE enquiry_outbox (
        id uuid PRIMARY KEY,
        event_type varchar NOT NULL,
        payload jsonb NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now(),
        published_at timestamptz,
        attempts integer NOT NULL DEFAULT 0,
        last_error text
    )""",
    "CREATE INDEX idx_enquiry_outbox_pending ON enquiry_outbox (created_at) WHERE published_at IS NULL",
]


def upgrade() -> None:
    for statement in SCHEMA:
        op.execute(statement)


def downgrade() -> None:
    for table in ("enquiry_outbox", "appointments", "enquiry_status_history", "enquiries"):
        op.execute(f"DROP TABLE IF EXISTS {table} CASCADE")
