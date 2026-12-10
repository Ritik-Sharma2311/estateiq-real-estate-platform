# Events

Transport: **NATS JetStream**. Stream `EVENTS` captures `property.*`, `user.*`, `enquiry.*`, `notification.*`.
Dead letters go to stream `DLQ` on subject `dlq.<original subject>`.

## Envelope

```json
{
  "event_id": "uuid",
  "event_type": "enquiry.created",
  "event_version": 1,
  "occurred_at": "2026-12-10T09:30:00Z",
  "correlation_id": "request correlation id",
  "producer": "enquiry-service",
  "payload": { "...": "type specific" }
}
```

## Catalogue

| Event | Producer | Consumers |
|---|---|---|
| `property.created` / `property.updated` / `property.deleted` | property | none yet (available for search/analytics consumers) |
| `user.registered` | user | notification (welcome message) |
| `user.favorited_property` (favourite added/removed, carries the action) | user | property (updates `favorite_count`) |
| `enquiry.created` | enquiry | none yet |
| `enquiry.status_updated` | enquiry | none yet |
| `notification.requested` | enquiry | notification (creates the in-app notification and sends email) |

A core-NATS (non-durable) subject `analytics.property.viewed` carries property page views; the property worker
batches them into `view_count`. It is deliberately fire-and-forget: losing a view is acceptable, slowing a page load
is not.

## Delivery guarantees

* **Producer — transactional outbox.** The event row is inserted in the same database transaction as the change. A
  relay (`OutboxPublisher`) claims unpublished rows with `FOR UPDATE SKIP LOCKED`, publishes with a
  `Nats-Msg-Id` header (JetStream de-duplicates within its window) and marks them published. If the process dies
  after publishing but before marking, the event is published again — hence **at-least-once**.
* **Consumer — durable pull consumers** with explicit ack. A handler error causes a negative-ack with backoff
  (1 s, 5 s, 15 s, 30 s); after `max_deliver` attempts (5) the message is copied to the DLQ and acked. A
  `PermanentEventError` (e.g. malformed payload) skips retries and dead-letters immediately.
* **Idempotency.** Handlers check/insert the event id in `processed_events` within the transaction that applies the
  effect, so redelivery is a no-op. Exactly-once delivery is **not** claimed.
* **Graceful shutdown.** Workers handle SIGTERM: stop fetching, finish in-flight messages, unsubscribe, drain.

## Adding an event

1. Create it in the service layer with `enqueue_event(session, Outbox, new_event("domain.verb", payload, producer=...))`
   inside the same transaction as the state change.
2. Add a `DurableConsumer` in the consuming service's worker with a unique durable name and an idempotent handler.
3. Document it in the table above and add a test (see `services/property/tests/test_events.py`).
