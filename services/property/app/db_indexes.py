"""Secondary indexes on `properties`. Shared by the Alembic migration and the benchmark script
so the performance report measures exactly the DDL that ships."""

PROPERTY_INDEXES: list[tuple[str, str]] = [
    ("idx_properties_locality_price", "CREATE INDEX idx_properties_locality_price ON properties (locality_id, price)"),
    (
        "idx_properties_listing_status",
        "CREATE INDEX idx_properties_listing_status ON properties (listing_type, status)",
    ),
    ("idx_properties_bedrooms_price", "CREATE INDEX idx_properties_bedrooms_price ON properties (bedrooms, price)"),
    ("idx_properties_location", "CREATE INDEX idx_properties_location ON properties USING GIST (location)"),
    (
        "idx_properties_search_vector",
        "CREATE INDEX idx_properties_search_vector ON properties USING GIN (search_vector)",
    ),
    (
        "idx_properties_active_newest",
        "CREATE INDEX idx_properties_active_newest ON properties (created_at DESC, id DESC) WHERE status = 'ACTIVE'",
    ),
    (
        "idx_properties_active_price",
        "CREATE INDEX idx_properties_active_price ON properties (price, id) WHERE status = 'ACTIVE'",
    ),
    ("idx_properties_agent", "CREATE INDEX idx_properties_agent ON properties (agent_id, status)"),
]
