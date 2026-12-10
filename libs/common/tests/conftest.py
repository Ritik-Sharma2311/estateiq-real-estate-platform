import pytest
from estateiq_common.messaging import EventBus
from estateiq_common.testing import start_nats


@pytest.fixture(scope="session")
def nats_url():
    url, proc = start_nats()
    yield url
    if proc:
        proc.terminate()


@pytest.fixture
async def bus(nats_url):
    if not nats_url:
        pytest.skip("nats-server not available")
    bus = EventBus(nats_url, "common-tests")
    await bus.connect()
    for stream in ("EVENTS", "DLQ"):
        await bus.js.purge_stream(stream)
    yield bus
    await bus.close()
