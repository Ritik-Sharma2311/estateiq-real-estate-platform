import asyncio
import json

import pytest
from estateiq_common.events import new_event
from estateiq_common.messaging import DurableConsumer, PermanentEventError


async def run_until(consumer, predicate, timeout=10):
    stop = asyncio.Event()
    task = asyncio.create_task(consumer.run(stop))
    for _ in range(int(timeout / 0.1)):
        await asyncio.sleep(0.1)
        if predicate():
            break
    stop.set()
    await asyncio.wait_for(task, 5)


async def dlq_messages(bus, subject):
    sub = await bus.js.pull_subscribe(f"dlq.{subject}", durable=f"dlq-reader-{subject.replace('.', '-')}", stream="DLQ")
    try:
        return await sub.fetch(5, timeout=2)
    except Exception:  # noqa: BLE001
        return []


async def publish(bus, event_type="enquiry.created", **payload):
    event = new_event(event_type, payload or {"k": 1}, producer="tests")
    await bus.publish(event.event_type, json.loads(event.model_dump_json()), msg_id=str(event.event_id))
    return event


async def test_failed_handler_is_retried_then_succeeds(bus):
    attempts = []

    async def handler(event):
        attempts.append(event.event_id)
        if len(attempts) < 3:
            raise RuntimeError("transient failure")

    consumer = DurableConsumer(bus, "retry-test", ["enquiry.created"], handler, max_deliver=5, backoff=(0.1,))
    await publish(bus)
    await run_until(consumer, lambda: len(attempts) >= 3)
    assert len(attempts) == 3 and len(set(attempts)) == 1  # same event redelivered, explicit ack only after success


async def test_poison_message_goes_to_dead_letter_stream(bus):
    calls = []

    async def handler(event):
        calls.append(1)
        raise RuntimeError("always broken")

    consumer = DurableConsumer(bus, "dlq-test", ["enquiry.created"], handler, max_deliver=3, backoff=(0.1,))
    event = await publish(bus)
    await run_until(consumer, lambda: len(calls) >= 3)
    await asyncio.sleep(0.5)
    messages = await dlq_messages(bus, "enquiry.created")
    assert len(calls) == 3
    assert messages, "message should have been dead-lettered after max deliveries"
    body = json.loads(messages[0].data)
    assert body["consumer"] == "dlq-test" and "always broken" in body["reason"] and str(event.event_id) in body["data"]


async def test_permanent_error_skips_retries(bus):
    calls = []

    async def handler(event):
        calls.append(1)
        raise PermanentEventError("bad payload")

    consumer = DurableConsumer(bus, "perm-test", ["enquiry.status_updated"], handler, backoff=(0.1,))
    await publish(bus, "enquiry.status_updated")
    await run_until(consumer, lambda: len(calls) >= 1)
    await asyncio.sleep(0.5)
    assert len(calls) == 1
    assert await dlq_messages(bus, "enquiry.status_updated")


async def test_malformed_event_is_dead_lettered(bus):
    consumer_calls = []

    async def handler(event):
        consumer_calls.append(event)

    await bus.js.publish("user.registered", b"{not json")
    consumer = DurableConsumer(bus, "malformed-test", ["user.registered"], handler)
    await run_until(consumer, lambda: False, timeout=2.5)
    assert consumer_calls == []
    assert await dlq_messages(bus, "user.registered")


async def test_duplicate_publish_with_same_msg_id_is_deduplicated(bus):
    event = new_event("enquiry.created", {"a": 1}, producer="tests")
    body = json.loads(event.model_dump_json())
    await bus.publish("enquiry.created", body, msg_id=str(event.event_id))
    await bus.publish("enquiry.created", body, msg_id=str(event.event_id))
    info = await bus.js.stream_info("EVENTS")
    assert info.state.messages == 1


@pytest.mark.parametrize(
    "subject", ["property.created", "user.registered", "enquiry.created", "notification.requested"]
)
async def test_event_envelope_contract(subject):
    event = new_event(subject, {"x": 1}, producer="svc")
    assert event.event_version == 1 and event.producer == "svc" and event.correlation_id
    assert {"event_id", "event_type", "event_version", "occurred_at", "correlation_id", "producer", "payload"} <= set(
        event.model_dump()
    )
