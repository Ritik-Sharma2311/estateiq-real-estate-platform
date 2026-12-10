import io

from PIL import Image

from tests.conftest import payload


def png_bytes(size=(40, 30)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, "#336699").save(buf, "PNG")
    return buf.getvalue()


async def upload(client, pid, headers, data=None, ctype="image/png", name="../../evil name.png"):
    return await client.post(
        f"/api/v1/properties/{pid}/images",
        headers=headers,
        files={"file": (name, data if data is not None else png_bytes(), ctype)},
        data={"alt_text": "Living room"},
    )


async def make(client, agent) -> str:
    return (await client.post("/api/v1/properties", json=payload(), headers=agent)).json()["id"]


async def test_upload_stores_file_with_safe_key_and_metadata(client, agent, settings):
    pid = await make(client, agent)
    response = await upload(client, pid, agent)
    assert response.status_code == 201, response.text
    image = response.json()
    assert image["is_primary"] is True and image["alt_text"] == "Living room"
    assert image["url"].startswith("/media/properties/") and "evil" not in image["url"]
    served = await client.get(image["url"])
    assert served.status_code == 200 and served.headers["content-type"] == "image/png"
    detail = (await client.get(f"/api/v1/properties/{pid}")).json()
    assert detail["primary_image_url"] == image["url"]


async def test_rejects_non_images_and_wrong_types(client, agent):
    pid = await make(client, agent)
    assert (await upload(client, pid, agent, data=b"<?php echo 1;", ctype="image/png")).json()["error"][
        "code"
    ] == "invalid_image"
    assert (await upload(client, pid, agent, data=png_bytes(), ctype="application/pdf")).json()["error"][
        "code"
    ] == "unsupported_media_type"
    gif = io.BytesIO()
    Image.new("RGB", (4, 4)).save(gif, "GIF")
    assert (await upload(client, pid, agent, data=gif.getvalue(), ctype="image/png")).status_code == 400


async def test_rejects_oversized_files(client, agent, app):
    pid = await make(client, agent)
    app.state.settings.max_upload_bytes = 1000
    big = png_bytes((400, 400))
    assert len(big) > 1000
    assert (await upload(client, pid, agent, data=big)).json()["error"]["code"] == "file_too_large"


async def test_only_owner_or_admin_can_upload_or_delete(client, agent, other_agent, consumer):
    pid = await make(client, agent)
    assert (await upload(client, pid, other_agent)).status_code == 403
    assert (await upload(client, pid, consumer)).status_code == 403
    image = (await upload(client, pid, agent)).json()
    assert (
        await client.delete(f"/api/v1/properties/{pid}/images/{image['id']}", headers=other_agent)
    ).status_code == 403
    assert (await client.delete(f"/api/v1/properties/{pid}/images/{image['id']}", headers=agent)).status_code == 204
    assert (await client.get(f"/api/v1/properties/{pid}")).json()["images"] == []


async def test_s3_storage_backend_roundtrip():
    import boto3
    from app.config import Settings
    from app.storage import S3Storage
    from moto import mock_aws

    with mock_aws():
        boto3.client("s3", region_name="us-east-1").create_bucket(Bucket="estateiq-media")
        storage = S3Storage(
            Settings(
                database_url="postgresql+asyncpg://x/x",
                jwt_secret="x" * 20,
                s3_endpoint_url="https://s3.amazonaws.com",
                s3_public_base_url="http://cdn.test/estateiq-media",
            )
        )
        url = await storage.save("properties/a/b.png", png_bytes(), "image/png")
        assert url == "http://cdn.test/estateiq-media/properties/a/b.png"
        body = storage.client.get_object(Bucket="estateiq-media", Key="properties/a/b.png")["Body"].read()
        assert body == png_bytes()
        await storage.delete("properties/a/b.png")
