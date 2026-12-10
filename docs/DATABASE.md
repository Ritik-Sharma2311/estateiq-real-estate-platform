# Database

PostgreSQL 16, one database per service. Schemas are created by Alembic migrations (`services/*/alembic`), applied
automatically when an API container starts (`RUN_MIGRATIONS=1`) or via `scripts/dev-local.sh migrate`.

## Property service (`estateiq_property`, requires PostGIS)

`localities`, `amenities`, `properties`, `property_images`, `property_amenities`, `property_price_history`,
`property_outbox`, `processed_events`, `llm_usage`.

`properties` carries two **generated columns**, so they can never drift from the source columns:

* `location geography(Point,4326)` built from `latitude` / `longitude`
* `search_vector tsvector` built from title + description + address

Constraints enforce the domain at the database level: positive price and area, bedroom/bathroom ranges, coordinate
ranges, and `CHECK`s on the enumerated text columns.

### Indexes on `properties`

Defined once in `services/property/app/db_indexes.py` and used by both the migration and the benchmark script.

| Index | Type | Serves |
|---|---|---|
| `(locality_id, price)` | B-tree, composite | locality filter + price sort |
| `(listing_type, status)` | B-tree, composite | sale/rent + status filters |
| `(bedrooms, price)` | B-tree, composite | bedroom filter + price sort |
| `location` | GiST | `ST_DWithin` nearby search |
| `search_vector` | GIN | full-text search (`websearch_to_tsquery`) |
| `(created_at DESC, id DESC) WHERE status='ACTIVE'` | partial B-tree | default "newest" feed and keyset paging |
| `(price, id) WHERE status='ACTIVE'` | partial B-tree | price-sorted feed and keyset paging |
| `(agent_id, status)` | B-tree, composite | agent console |
| `created_at` | B-tree | created in the initial migration |

Measured effect of these indexes: [PERFORMANCE.md](PERFORMANCE.md).

### Pagination

* `page` / `page_size` — offset pagination (total counts, numbered pages).
* `cursor` — keyset pagination. The cursor is an opaque, base64 value carrying the last sort value and id; the query
  uses a row comparison `(price, id) > (...)` so it can seek directly into the index. A cursor that cannot be
  decoded, or that was issued for a different sort order, is ignored and the first page is returned.

## User service

`users` (unique index on `lower(email)`), `user_profiles`, `favorites`, `refresh_tokens` (hashed with SHA-256, grouped
by `family_id` for reuse detection), `user_outbox`.

## Enquiry service

`enquiries`, `enquiry_status_history`, `appointments`, `enquiry_outbox`.
A **partial unique index** `(consumer_id, property_id) WHERE status IN (open states)` guarantees a consumer cannot
have two open enquiries for the same property, even under concurrent requests.

## Notification service

`notifications`, `notification_deliveries`, `notification_preferences`, `processed_events`.
Partial indexes cover "unread for user" and "deliveries that did not succeed".

## Outbox and idempotency tables

Each producing service has `<service>_outbox` (`id`, `event_type`, `payload`, `created_at`, `published_at`) with a
partial index on unpublished rows. Consumers record handled event ids in `processed_events` **in the same
transaction** as their side effect.

## Inspecting a plan

```sql
EXPLAIN (ANALYZE, BUFFERS)
SELECT id, title FROM properties
WHERE status = 'ACTIVE' ORDER BY created_at DESC, id DESC LIMIT 20;
```
