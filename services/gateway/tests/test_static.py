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
        assert "home" in (await c.get("/../../etc/passwd")).text  # never leaves the static root
        assert (await c.get("/health/live")).json()["status"] == "alive"
        assert (await c.get("/api/v1/nope")).status_code == 404
