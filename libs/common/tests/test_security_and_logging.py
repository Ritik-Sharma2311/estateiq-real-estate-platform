import json
import logging
import uuid

import pytest
from estateiq_common.errors import UnauthorizedError
from estateiq_common.logging import JsonFormatter, correlation_id_var
from estateiq_common.security import create_access_token, decode_access_token

SECRET = "x" * 32


def token(**kw):
    return create_access_token(
        uuid.uuid4(),
        kw.pop("role", "CONSUMER"),
        "a@b.com",
        "A B",
        secret=kw.pop("secret", SECRET),
        algorithm="HS256",
        ttl_minutes=kw.pop("ttl", 5),
    )


def test_token_roundtrip():
    user = decode_access_token(token(role="ADMIN"), secret=SECRET, algorithm="HS256")
    assert user.role == "ADMIN" and user.is_admin and user.name == "A B"


def test_rejects_expired_forged_and_unknown_role_tokens():
    with pytest.raises(UnauthorizedError) as expired:
        decode_access_token(token(ttl=-1), secret=SECRET, algorithm="HS256")
    assert expired.value.code == "token_expired"
    with pytest.raises(UnauthorizedError):
        decode_access_token(token(secret="y" * 32), secret=SECRET, algorithm="HS256")
    with pytest.raises(UnauthorizedError):
        decode_access_token(token(role="SUPERUSER"), secret=SECRET, algorithm="HS256")


def test_logs_are_json_with_correlation_id_and_redact_secrets():
    correlation_id_var.set("corr-1")
    record = logging.LogRecord("t", logging.INFO, __file__, 1, "login", None, None)
    record.password = "hunter2"
    record.payload = {"refresh_token": "abc", "ok": 1}
    entry = json.loads(JsonFormatter("svc").format(record))
    assert entry["correlation_id"] == "corr-1" and entry["service"] == "svc"
    assert entry["password"] == "[redacted]" and entry["payload"] == {"refresh_token": "[redacted]", "ok": 1}


def test_database_urls_are_normalised_for_each_driver():
    from estateiq_common.config import async_database_url, sync_database_url

    for raw in ("postgres://u:p@h:5432/d", "postgresql://u:p@h:5432/d", "postgresql+asyncpg://u:p@h:5432/d"):
        assert async_database_url(raw) == "postgresql+asyncpg://u:p@h:5432/d"
        assert sync_database_url(raw) == "postgresql+psycopg://u:p@h:5432/d"


def test_database_url_ssl_options_are_translated_for_asyncpg():
    from estateiq_common.config import async_database_url, sync_database_url

    url = "postgresql://u:p@h/db?sslmode=require&channel_binding=require"
    assert async_database_url(url) == "postgresql+asyncpg://u:p@h/db?ssl=require"
    assert sync_database_url(url) == "postgresql+psycopg://u:p@h/db?sslmode=require&channel_binding=require"


def test_database_url_tolerates_pasted_whitespace_and_quotes():
    from estateiq_common.config import async_database_url, sync_database_url

    messy = "'postgresql://u:p@h/db?sslmode=require&channel_binding=require\n\n'"
    assert async_database_url(messy) == "postgresql+asyncpg://u:p@h/db?ssl=require"
    assert sync_database_url(messy).endswith("channel_binding=require")
