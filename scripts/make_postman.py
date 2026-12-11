#!/usr/bin/env python3
"""Generate postman/EstateIQ.postman_collection.json from the services' OpenAPI schemas.

Every request goes through the gateway ({{base_url}}). Login/register requests store the tokens in collection
variables, so later requests are authenticated automatically.  Usage: python scripts/make_postman.py
"""

import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ.setdefault("JWT_SECRET", "postman-generator-secret")
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://x:x@localhost/x")

SERVICES = ["user", "property", "enquiry", "notification"]
SAVE_IDS = """const r = pm.response.json();
if (r.items && r.items.length > 1) {
  pm.collectionVariables.set('property_id', r.items[0].id);
  pm.collectionVariables.set('property_id_2', r.items[1].id);
}
pm.test('status is 2xx', () => pm.response.to.be.success);"""
SAVE_TOKENS = """const r = pm.response.json();
if (r.access_token) {
  pm.collectionVariables.set('access_token', r.access_token);
  pm.collectionVariables.set('refresh_token', r.refresh_token);
}
pm.test('status is 2xx', () => pm.response.to.be.success);"""

BODIES = {
    ("POST", "/api/v1/auth/login"): {"email": "{{demo_email}}", "password": "{{demo_password}}"},
    ("POST", "/api/v1/auth/register"): {
        "full_name": "Demo Visitor",
        "email": "visitor+{{$timestamp}}@estateiq.demo",
        "password": "Passw0rd!23",
    },
    ("POST", "/api/v1/auth/refresh"): {"refresh_token": "{{refresh_token}}"},
    ("POST", "/api/v1/auth/logout"): {"refresh_token": "{{refresh_token}}"},
    ("POST", "/api/v1/properties/smart-search"): {"query": "3 BHK apartment in Gurugram under 2 crore"},
    ("POST", "/api/v1/enquiries"): {
        "property_id": "{{property_id}}",
        "message": "Is this home still available for a viewing?",
        "preferred_contact": "EMAIL",
    },
    ("POST", "/api/v1/enquiries/contact"): {
        "name": "Demo Visitor",
        "email": "visitor@estateiq.demo",
        "message": "I have a question about listing homes.",
    },
    ("PATCH", "/api/v1/enquiries/{enquiry_id}/status"): {"status": "CONTACTED"},
    ("PATCH", "/api/v1/users/me"): {"full_name": "Demo Consumer"},
    ("PATCH", "/api/v1/properties/{property_id}"): {"price": 9500000},
}
QUERIES = {
    ("GET", "/api/v1/properties/nearby"): {"lat": "28.4595", "lon": "77.0266", "radius_m": "3000"},
    ("GET", "/api/v1/properties/compare"): {"ids": "{{property_id}},{{property_id_2}}"},
    ("GET", "/api/v1/properties"): {"listing_type": "SALE", "bedrooms": "3", "sort": "price_asc", "page_size": "12"},
}


def load(service: str) -> dict:
    sys.path.insert(0, str(ROOT / "services" / service))
    for name in [m for m in sys.modules if m == "app" or m.startswith("app.")]:
        del sys.modules[name]
    import app.main as main

    schema = main.create_app().openapi()
    sys.path.pop(0)
    return schema


def build_item(service: str, method: str, path: str, op: dict) -> dict:
    postman_path = re.sub(r"\{(\w+)\}", r":\1", path)
    url = {"raw": "{{base_url}}" + postman_path, "host": ["{{base_url}}"], "path": postman_path.strip("/").split("/")}
    var_defaults = {"property_id": "{{property_id}}", "enquiry_id": "{{enquiry_id}}"}
    variables = [{"key": k, "value": var_defaults.get(k, "")} for k in re.findall(r"\{(\w+)\}", path)]
    if variables:
        url["variable"] = variables
    query = QUERIES.get((method, path))
    if query:
        url["query"] = [{"key": k, "value": v} for k, v in query.items()]
        url["raw"] += "?" + "&".join(f"{k}={v}" for k, v in query.items())
    headers: list[dict] = []
    request = {"method": method, "header": headers, "url": url, "description": op.get("summary", "")}
    if op.get("security"):
        request["auth"] = {
            "type": "bearer",
            "bearer": [{"key": "token", "value": "{{access_token}}", "type": "string"}],
        }
    body = BODIES.get((method, path))
    if body is not None:
        headers.append({"key": "Content-Type", "value": "application/json"})
        request["body"] = {"mode": "raw", "raw": json.dumps(body, indent=2), "options": {"raw": {"language": "json"}}}
    elif "requestBody" in op and "multipart/form-data" in op["requestBody"].get("content", {}):
        request["body"] = {"mode": "formdata", "formdata": [{"key": "file", "type": "file", "src": []}]}
    item = {"name": f"{method} {path}" + (f" — {op['summary']}" if op.get("summary") else ""), "request": request}
    if path in ("/api/v1/auth/login", "/api/v1/auth/register", "/api/v1/auth/refresh"):
        item["event"] = [{"listen": "test", "script": {"type": "text/javascript", "exec": SAVE_TOKENS.splitlines()}}]
    if (method, path) == ("GET", "/api/v1/properties"):
        item["event"] = [{"listen": "test", "script": {"type": "text/javascript", "exec": SAVE_IDS.splitlines()}}]
    return item


def main() -> None:
    folders = []
    for service in SERVICES:
        items = []
        for path, ops in load(service).get("paths", {}).items():
            if path.startswith("/health"):
                continue
            for method, op in ops.items():
                items.append(build_item(service, method.upper(), path, op))
        folders.append({"name": f"{service.capitalize()} service", "item": items})
    folders.append(
        {
            "name": "Gateway",
            "item": [
                {
                    "name": "GET /health/ready — gateway readiness",
                    "request": {
                        "method": "GET",
                        "header": [],
                        "url": {
                            "raw": "{{base_url}}/health/ready",
                            "host": ["{{base_url}}"],
                            "path": ["health", "ready"],
                        },
                    },
                    "event": [
                        {
                            "listen": "test",
                            "script": {
                                "type": "text/javascript",
                                "exec": ["pm.test('gateway is ready', () => pm.response.to.have.status(200));"],
                            },
                        }
                    ],
                }
            ],
        }
    )
    collection = {
        "info": {
            "name": "EstateIQ API",
            "description": "All requests go through the API gateway. Run 'Login' first; the token is stored automatically. "
            "Set base_url to your deployment (default http://localhost:8000).",
            "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
        },
        "variable": [
            {"key": "base_url", "value": "http://localhost:8000"},
            {"key": "demo_email", "value": "admin@estateiq.demo"},
            {"key": "demo_password", "value": "Demo@12345"},
            {"key": "access_token", "value": ""},
            {"key": "refresh_token", "value": ""},
            {"key": "property_id", "value": ""},
            {"key": "property_id_2", "value": ""},
            {"key": "enquiry_id", "value": ""},
        ],
        "item": folders,
    }
    out = ROOT / "postman" / "EstateIQ.postman_collection.json"
    out.write_text(json.dumps(collection, indent=2))
    env = {
        "name": "EstateIQ local",
        "values": [{"key": "base_url", "value": "http://localhost:8000", "enabled": True}],
        "_postman_variable_scope": "environment",
    }
    (ROOT / "postman" / "EstateIQ.local.postman_environment.json").write_text(json.dumps(env, indent=2))
    print(f"wrote {out} with {sum(len(f['item']) for f in folders)} requests")


if __name__ == "__main__":
    main()
