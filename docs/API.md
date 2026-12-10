# API

All traffic goes through the gateway (`http://localhost:8000`). Every service also serves interactive OpenAPI docs at
`/docs` when run directly. Authentication is `Authorization: Bearer <access token>`.

Errors always look like:

```json
{ "error": { "code": "validation_error", "message": "…", "details": [], "correlation_id": "…" } }
```

Common statuses: `400/422` validation, `401` missing/expired token, `403` role not allowed, `404` not found **or not
yours** (object-level checks do not reveal that a record exists), `409` conflict, `429` rate limited
(`Retry-After` header), `502/504` upstream failure from the gateway.

The table below is generated from each service's OpenAPI schema. "Auth" means a token is expected; the property
listing endpoints accept anonymous calls and return more (all statuses, `manage=true`) to agents and admins.

## Property

| Method | Path | Auth | Purpose |
|---|---|---|---|
| GET | `/api/v1/properties` | optional | List and filter (offset or `cursor` pagination; `manage=true` for agents/admins) |
| GET | `/api/v1/properties/search` | optional | Full-text and filtered search |
| GET | `/api/v1/properties/nearby` | public | Within a radius of a point (PostGIS) |
| GET | `/api/v1/properties/compare?ids=…` | public | Comparison data (2–4 homes) |
| POST | `/api/v1/properties/smart-search` | public | Natural-language request → structured filters |
| GET | `/api/v1/properties/{id}` | optional | Detail |
| POST | `/api/v1/properties` | agent/admin | Create |
| PATCH / DELETE | `/api/v1/properties/{id}` | owner agent/admin | Update / delete |
| POST | `/api/v1/properties/{id}/images` | owner agent/admin | Upload image (JPEG/PNG/WebP, ≤ 5 MB, validated) |
| DELETE | `/api/v1/properties/{id}/images/{image_id}` | owner agent/admin | Remove image |
| GET | `/api/v1/properties/admin/stats` | agent/admin | Listing statistics |
| GET | `/api/v1/properties/admin/smart-search-usage` | admin | LLM usage: requests, tokens, latency, fallbacks |
| GET | `/api/v1/localities`, `/api/v1/amenities` | public | Reference data |

Search parameters: `q` (≤ 100 chars), `listing_type`, `property_type` (repeatable), `bedrooms` (repeatable),
`locality` (slug, repeatable), `furnishing_status`, `min_price`, `max_price`, `min_area`, `max_area`, `ids`,
`sort` (`newest`, `price_asc`, `price_desc`, `area_desc`, `relevance`), `page`, `page_size` (≤ 60), `cursor`,
`manage` and `status` (agents/admins only; agents see only their own listings).

## User

| Method | Path | Auth | Purpose |
|---|---|---|---|
| POST | `/api/v1/auth/register` | public | Create a consumer account (returns tokens) |
| POST | `/api/v1/auth/login` | public | Login (5 failures → 15 min lock) |
| POST | `/api/v1/auth/refresh` | public | Rotate refresh token |
| POST | `/api/v1/auth/logout` | public | Revoke refresh token family |
| GET / PATCH | `/api/v1/users/me` | user | Own profile |
| GET | `/api/v1/favorites` | user | List favourites |
| PUT / DELETE | `/api/v1/favorites/{property_id}` | user | Add / remove favourite |
| GET / POST | `/api/v1/admin/users` | admin | List / create users |
| GET | `/api/v1/admin/users/stats` | admin | Totals by role |
| PATCH | `/api/v1/admin/users/{id}` | admin | Change role / activate / deactivate (not self) |

## Enquiry

| Method | Path | Auth | Purpose |
|---|---|---|---|
| POST | `/api/v1/enquiries` | consumer | Enquire about a property |
| GET | `/api/v1/enquiries` | user | Own enquiries (consumer), assigned enquiries (agent), all (admin) |
| POST | `/api/v1/enquiries/contact` | public | General contact form (stricter rate limit) |
| GET | `/api/v1/enquiries/stats` | agent/admin | Counts by status and per day |
| GET | `/api/v1/enquiries/{id}` | participant/admin | Detail with status history |
| PATCH | `/api/v1/enquiries/{id}/status` | agent/admin; consumer may only cancel | Validated transition |
| POST | `/api/v1/enquiries/{id}/appointments` | participant | Request a viewing |
| GET | `/api/v1/appointments` | user | List appointments |
| PATCH | `/api/v1/appointments/{id}` | participant | Confirm / cancel / complete |

Enquiry transitions: `PENDING → CONTACTED | SCHEDULED | CANCELLED`, `CONTACTED → SCHEDULED | COMPLETED | CANCELLED`,
`SCHEDULED → COMPLETED | CANCELLED`. Anything else returns `409`.

## Notification

| Method | Path | Auth | Purpose |
|---|---|---|---|
| GET | `/api/v1/notifications` | user | List (supports unread filter and count) |
| POST | `/api/v1/notifications/{id}/read`, `/read-all` | user | Mark read |
| GET / PUT | `/api/v1/notifications/preferences` | user | Email preferences |
| GET | `/api/v1/notifications/admin/deliveries` | admin | Recent delivery attempts |

## Operational endpoints (every service)

`GET /health/live`, `GET /health/ready` (checks database, and Redis/NATS where used), `GET /metrics` (Prometheus).

## Rate limits (gateway, per client IP / user)

Default 300 requests/minute; `POST /auth/login` 15, `POST /auth/register` 10, `POST /enquiries/contact` 5,
`POST /properties/smart-search` 20. Limits are fixed-window counters in Redis and skipped if Redis is unavailable.
