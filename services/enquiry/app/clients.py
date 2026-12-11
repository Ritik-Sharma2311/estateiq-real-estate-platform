import logging
import uuid
from dataclasses import dataclass

import httpx
from estateiq_common.errors import AppError, NotFoundError, UpstreamError
from estateiq_common.logging import correlation_id_var

log = logging.getLogger("property-client")


@dataclass(frozen=True)
class PropertySnapshot:
    id: uuid.UUID
    title: str
    locality: str
    image_url: str | None
    agent_id: uuid.UUID
    status: str


class PropertyClient:
    """Reads listing facts from the Property service over its public API (no shared database)."""

    def __init__(self, base_url: str, timeout: float, http: httpx.AsyncClient | None = None) -> None:
        self.base_url = base_url.rstrip("/")
        self.http = http or httpx.AsyncClient(timeout=timeout)

    async def snapshot(self, property_id: uuid.UUID) -> PropertySnapshot:
        try:
            response = await self.http.get(
                f"{self.base_url}/api/v1/properties/{property_id}",
                headers={"x-correlation-id": correlation_id_var.get()},
            )
        except httpx.TimeoutException as exc:
            log.error("property service timeout", extra={"property_id": str(property_id)})
            raise UpstreamError("Property service timed out", code="property_service_timeout") from exc
        except httpx.HTTPError as exc:
            log.error("property service unreachable", extra={"error": str(exc)})
            raise UpstreamError("Property service is unavailable", code="property_service_unavailable") from exc
        if response.status_code == 404:
            raise NotFoundError("Property not found")
        if response.status_code >= 400:
            raise UpstreamError("Property service error", code="property_service_error")
        body = response.json()
        if body["status"] not in ("ACTIVE", "UNDER_OFFER"):
            raise AppError("This listing is no longer accepting enquiries", code="listing_unavailable")
        return PropertySnapshot(
            id=uuid.UUID(body["id"]),
            title=body["title"],
            locality=body["locality"]["name"],
            image_url=body.get("primary_image_url"),
            agent_id=uuid.UUID(body["agent_id"]),
            status=body["status"],
        )

    async def assist(self, payload: dict, authorization: str | None) -> dict | None:
        """Ask the Property service (which hosts the AI features) for a summary and reply draft.

        Returns None when it is unavailable: the copilot then still shows the lead score.
        """
        headers = {"x-correlation-id": correlation_id_var.get()}
        if authorization:
            headers["authorization"] = authorization
        try:
            response = await self.http.post(
                f"{self.base_url}/api/v1/properties/ai/enquiry-assist", json=payload, headers=headers, timeout=15
            )
        except httpx.HTTPError as exc:
            log.warning("assist call failed", extra={"error": str(exc)})
            return None
        if response.status_code != 200:
            log.warning("assist call rejected", extra={"status": response.status_code})
            return None
        return response.json()

    async def aclose(self) -> None:
        await self.http.aclose()
