"""initial property schema

Revision ID: 0001
Revises:
"""

from alembic import op

from app.db_indexes import PROPERTY_INDEXES

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

SCHEMA = [
    "CREATE EXTENSION IF NOT EXISTS postgis",
    """CREATE TABLE localities (
        id uuid PRIMARY KEY,
        name varchar(80) NOT NULL,
        slug varchar(80) NOT NULL UNIQUE,
        city varchar(80) NOT NULL,
        state varchar(80) NOT NULL,
        latitude double precision NOT NULL,
        longitude double precision NOT NULL
    )""",
    """CREATE TABLE amenities (
        id uuid PRIMARY KEY,
        name varchar(80) NOT NULL UNIQUE,
        slug varchar(80) NOT NULL UNIQUE,
        icon varchar(40)
    )""",
    """CREATE TABLE properties (
        id uuid PRIMARY KEY,
        title varchar(200) NOT NULL,
        description text NOT NULL,
        property_type varchar(30) NOT NULL
            CHECK (property_type IN ('APARTMENT','VILLA','INDEPENDENT_HOUSE','BUILDER_FLOOR','PLOT','STUDIO')),
        listing_type varchar(10) NOT NULL CHECK (listing_type IN ('SALE','RENT')),
        price numeric(14,2) NOT NULL CHECK (price > 0),
        area_sqft integer NOT NULL CHECK (area_sqft > 0),
        bedrooms integer NOT NULL CHECK (bedrooms BETWEEN 0 AND 10),
        bathrooms integer NOT NULL CHECK (bathrooms BETWEEN 0 AND 10),
        furnishing_status varchar(20) NOT NULL DEFAULT 'UNFURNISHED'
            CHECK (furnishing_status IN ('UNFURNISHED','SEMI_FURNISHED','FURNISHED')),
        locality_id uuid NOT NULL REFERENCES localities(id),
        address varchar(300) NOT NULL,
        latitude double precision NOT NULL CHECK (latitude BETWEEN -90 AND 90),
        longitude double precision NOT NULL CHECK (longitude BETWEEN -180 AND 180),
        location geography(Point,4326) GENERATED ALWAYS AS
            (ST_SetSRID(ST_MakePoint(longitude, latitude), 4326)::geography) STORED,
        search_vector tsvector GENERATED ALWAYS AS (
            to_tsvector('english', coalesce(title,'') || ' ' || coalesce(description,'') || ' ' || coalesce(address,''))
        ) STORED,
        status varchar(20) NOT NULL DEFAULT 'DRAFT'
            CHECK (status IN ('DRAFT','ACTIVE','UNDER_OFFER','SOLD','RENTED','ARCHIVED')),
        agent_id uuid NOT NULL,
        agent_name varchar(120) NOT NULL,
        is_demo boolean NOT NULL DEFAULT false,
        favorite_count integer NOT NULL DEFAULT 0,
        view_count integer NOT NULL DEFAULT 0,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now()
    )""",
    """CREATE TABLE property_images (
        id uuid PRIMARY KEY,
        property_id uuid NOT NULL REFERENCES properties(id) ON DELETE CASCADE,
        url varchar(500) NOT NULL,
        storage_key varchar(300),
        alt_text varchar(200) NOT NULL DEFAULT '',
        position integer NOT NULL DEFAULT 0,
        is_primary boolean NOT NULL DEFAULT false,
        content_type varchar(50),
        size_bytes integer,
        created_at timestamptz NOT NULL DEFAULT now()
    )""",
    "CREATE INDEX idx_property_images_property ON property_images (property_id, position)",
    """CREATE TABLE property_amenities (
        property_id uuid NOT NULL REFERENCES properties(id) ON DELETE CASCADE,
        amenity_id uuid NOT NULL REFERENCES amenities(id) ON DELETE CASCADE,
        PRIMARY KEY (property_id, amenity_id)
    )""",
    "CREATE INDEX idx_property_amenities_amenity ON property_amenities (amenity_id)",
    """CREATE TABLE property_price_history (
        id uuid PRIMARY KEY,
        property_id uuid NOT NULL REFERENCES properties(id) ON DELETE CASCADE,
        price numeric(14,2) NOT NULL CHECK (price > 0),
        changed_by uuid,
        changed_at timestamptz NOT NULL DEFAULT now()
    )""",
    "CREATE INDEX idx_price_history_property ON property_price_history (property_id, changed_at DESC)",
    """CREATE TABLE property_outbox (
        id uuid PRIMARY KEY,
        event_type varchar NOT NULL,
        payload jsonb NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now(),
        published_at timestamptz,
        attempts integer NOT NULL DEFAULT 0,
        last_error text
    )""",
    "CREATE INDEX idx_property_outbox_pending ON property_outbox (created_at) WHERE published_at IS NULL",
    """CREATE TABLE processed_events (
        consumer varchar NOT NULL,
        event_id uuid NOT NULL,
        processed_at timestamptz NOT NULL DEFAULT now(),
        PRIMARY KEY (consumer, event_id)
    )""",
    """CREATE TABLE llm_usage (
        id uuid PRIMARY KEY,
        feature varchar(40) NOT NULL,
        model varchar(60) NOT NULL,
        outcome varchar(20) NOT NULL,
        prompt_tokens integer NOT NULL DEFAULT 0,
        completion_tokens integer NOT NULL DEFAULT 0,
        total_tokens integer NOT NULL DEFAULT 0,
        latency_ms integer NOT NULL DEFAULT 0,
        error varchar(300),
        created_at timestamptz NOT NULL DEFAULT now()
    )""",
    "CREATE INDEX idx_llm_usage_created ON llm_usage (created_at DESC)",
]


def upgrade() -> None:
    for statement in SCHEMA:
        op.execute(statement)
    op.execute("CREATE INDEX ix_properties_created ON properties (created_at)")
    for _, ddl in PROPERTY_INDEXES:
        op.execute(ddl)


def downgrade() -> None:
    for table in (
        "llm_usage",
        "processed_events",
        "property_outbox",
        "property_price_history",
        "property_amenities",
        "property_images",
        "properties",
        "amenities",
        "localities",
    ):
        op.execute(f"DROP TABLE IF EXISTS {table} CASCADE")
