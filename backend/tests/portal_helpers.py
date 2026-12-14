"""Shared steps for the portal's and the team's tests."""

import json
import re

from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app)

EMAIL = "maya.patel@example.com"
PDF = b"%PDF-1.7 hotel receipt"
PNG = b"\x89PNG\r\n\x1a\n a photo"
FORM = {
    "policy_id": "POL-2001",
    "email": EMAIL,
    "claim_type": "trip_delay",
    "incident_date": "2026-06-18",
    "incident_location": "Rome, Italy",
    "summary": "Flight home canceled",
    "story": "My flight home from Rome was canceled by the airline.",
    "items": json.dumps(
        [
            {
                "description": "Airport hotel",
                "category": "accommodation",
                "amount": 245,
            },
            {"description": "Dinner and breakfast", "category": "meals", "amount": 175},
        ]
    ),
}


def pdf(name="receipt.pdf", data=PDF):
    return ("files", (name, data, "application/pdf"))


def file_claim(form=None, files=None):
    return client.post(
        "/api/portal/claims",
        data=FORM | (form or {}),
        files=[pdf()] if files is None else files,
    )


def emails():
    return client.get("/api/outbox").json()


def latest_code():
    match = re.search(r"Your code is (\d{6})", emails()[0]["body"])
    assert match
    return match[1]


def open_session(claim_id="CLM-1026", email=EMAIL):
    client.post("/api/portal/codes", json={"email": email, "claim_id": claim_id})
    response = client.post(
        "/api/portal/sessions", json={"claim_id": claim_id, "code": latest_code()}
    )
    return {"Authorization": f"Bearer {response.json()['token']}"}


def decide(claim_id, decision, payout=0):
    client.post(f"/api/claims/{claim_id}/start")
    return client.post(
        f"/api/claims/{claim_id}/decision",
        json={
            "decision": decision,
            "payout": payout,
            "reasons": "The reasons.",
            "policy_section": "3. Trip Delay",
        },
    )


def handler_decision(claim_id, decision, payout, handler_id="HND-01"):
    return client.post(
        f"/api/claims/{claim_id}/handler-decision",
        json={
            "handler_id": handler_id,
            "decision": decision,
            "payout": payout,
            "reasons": "The receipts check out.",
            "policy_section": "3. Trip Delay",
        },
    )
