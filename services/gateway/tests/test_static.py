import httpx
import pytest
from app.config import Settings
from app.main import create_app


@pytest.mark.asyncio
async def test_serves_frontend_and_keeps_api_routes(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<html>home</html>")
    (tmp_path / "assets" / "a.js").write_text("console.log(1)")
    app = create_app(Settings(static_dir=str(tmp_path)))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        assert "home" in (await c.get("/")).text
        assert "home" in (await c.get("/properties/some-id")).text  # SPA fallback
        js = await c.get("/assets/a.js")
        assert js.text == "console.log(1)" and "immutable" in js.headers["cache-control"]
        (tmp_path / "photos").mkdir()
        (tmp_path / "photos" / "x.jpg").write_bytes(b"jpg")
        assert "max-age=604800" in (await c.get("/photos/x.jpg")).headers["cache-control"]
        assert (await c.get("/")).headers["cache-control"] == "no-cache"
        assert "home" in (await c.get("/../../etc/passwd")).text  # never leaves the static root
        assert (await c.get("/health/live")).json()["status"] == "alive"
        assert (await c.get("/api/v1/nope")).status_code == 404


def test_ai_endpoints_get_their_own_tighter_rate_limit_bucket():
    from app.routing import limit_for

    assert limit_for("/api/v1/properties/abc/ask", "POST", 300) == ("ai/ask", 20)
    assert limit_for("/api/v1/properties/abc/price-check", "GET", 300) == ("ai/price-check", 30)
    assert limit_for("/api/v1/enquiries/abc/copilot", "POST", 300) == ("ai/copilot", 20)
    assert limit_for("/api/v1/properties/abc", "GET", 300) == ("default", 300)
