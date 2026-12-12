from tests.conftest import AGENT_ID, PROPERTY_ID

GUEST = {"name": "Ravi Kumar", "phone": "+91 98765 43210", "property_id": str(PROPERTY_ID), "source": "WHATSAPP"}


async def test_guest_can_enquire_without_an_account(client, agent):
    response = await client.post("/api/v1/enquiries/guest", json=GUEST)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["contact_name"] == "Ravi Kumar" and body["source"] == "WHATSAPP"
    assert body["contact_email"] is None and body["property_title"] == "Test 2 BHK Apartment"
    # the listing's agent sees it in their own list
    mine = await client.get("/api/v1/enquiries", headers=agent)
    assert [e["id"] for e in mine.json()["items"]] == [body["id"]]
    assert mine.json()["items"][0]["agent_id"] == str(AGENT_ID)


async def test_same_phone_and_listing_returns_the_open_enquiry(client):
    first = await client.post("/api/v1/enquiries/guest", json=GUEST)
    second = await client.post("/api/v1/enquiries/guest", json=GUEST)
    assert first.json()["id"] == second.json()["id"]


async def test_guest_enquiry_without_a_listing_is_a_general_lead(client, admin):
    response = await client.post(
        "/api/v1/enquiries/guest", json={"name": "Asha", "phone": "9000000001", "budget": "1.5 Cr", "source": "VOICE"}
    )
    assert response.status_code == 201
    assert response.json()["kind"] == "GENERAL" and response.json()["budget"] == "1.5 Cr"


async def test_guest_enquiry_validates_input(client):
    assert (await client.post("/api/v1/enquiries/guest", json={**GUEST, "phone": "abc"})).status_code == 422
    assert (await client.post("/api/v1/enquiries/guest", json={**GUEST, "name": "R"})).status_code == 422
    assert (await client.post("/api/v1/enquiries/guest", json={**GUEST, "source": "FAX"})).status_code == 422
