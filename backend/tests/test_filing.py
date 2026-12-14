import json
import sqlite3

from backend import db
from backend.tests.portal_helpers import (
    EMAIL,
    PDF,
    PNG,
    client,
    emails,
    file_claim,
    pdf,
)

NO_MATCH = "We couldn't match that policy number and email."


def test_a_filed_claim_joins_the_end_of_the_queue():
    response = file_claim(files=[pdf(), ("files", ("bag.png", PNG, "image/png"))])
    assert response.status_code == 201
    assert response.json() == {"claim_id": "CLM-1026"}

    claim = client.get("/api/claims/CLM-1026").json()
    assert claim["state"] == "waiting"
    assert claim["customer_id"] == "CUS-3001"
    assert claim["amount_claimed"] == 420.0
    assert [i["category"] for i in claim["items"]] == ["accommodation", "meals"]
    assert [(d["name"], d["type"]) for d in claim["documents"]] == [
        ("receipt.pdf", "customer_upload"),
        ("bag.png", "customer_upload"),
    ]
    assert client.get("/api/claims").json()[-1]["claim_id"] == "CLM-1026"

    [email] = emails()
    assert email["to_address"] == EMAIL
    assert "Your claim code is CLM-1026" in email["body"]
    assert "#/my-claim/CLM-1026" in email["body"]

    history = client.get("/api/claims/CLM-1026/history").json()
    assert [(h["actor_name"], h["text"]) for h in history] == [
        ("Customer", "Filed the claim online")
    ]


def test_the_team_can_open_the_files():
    file_claim(form={"email": EMAIL.upper()})
    [info] = client.get("/api/claims/CLM-1026/files").json()
    assert (info["name"], info["content_type"], info["size"]) == (
        "receipt.pdf",
        "application/pdf",
        len(PDF),
    )
    response = client.get(f"/api/claims/CLM-1026/files/{info['file_id']}")
    assert response.content == PDF
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert client.get("/api/claims/CLM-1026/files/nope").status_code == 404


def test_claim_codes_follow_on():
    file_claim()
    assert file_claim().json() == {"claim_id": "CLM-1027"}


def test_a_wrong_email_or_policy_gets_one_message():
    for form in ({"email": "someone@example.com"}, {"policy_id": "POL-9999"}):
        response = file_claim(form=form)
        assert response.status_code == 422
        assert response.json()["detail"] == NO_MATCH
    assert len(client.get("/api/claims").json()) == 25
    assert emails() == []


def test_files_must_be_receipts_of_a_sensible_size():
    text = pdf("notes.pdf", b"just some text")
    big = pdf("big.pdf", PDF + b"0" * (5 * 1024 * 1024))
    assert file_claim(files=[text]).json()["detail"] == (
        "notes.pdf isn't a PDF, JPG or PNG."
    )
    assert file_claim(files=[big]).status_code == 413
    assert file_claim(files=[pdf()] * 6).status_code == 422
    assert file_claim(files=[]).status_code == 422
    assert emails() == []


def test_the_form_is_checked():
    assert file_claim(form={"incident_date": "2999-01-01"}).status_code == 422
    assert file_claim(form={"items": "[]"}).status_code == 422
    assert file_claim(form={"items": "not json"}).status_code == 422
    bad_category = json.dumps([{"description": "x", "category": "y", "amount": 1}])
    assert file_claim(form={"items": bad_category}).status_code == 422
    assert file_claim(form={"claim_type": "lottery"}).status_code == 422
    assert file_claim(form={"story": "   "}).status_code == 422


def test_an_existing_database_gains_the_new_tables(tmp_path, monkeypatch):
    path = tmp_path / "pilot.db"
    db.seed(path)
    with sqlite3.connect(path) as conn:
        for table in ("files", "notes", "assignments", "turn", "history"):
            conn.execute(f"DROP TABLE {table}")
        for table in ("codes", "customer_sessions", "outbox"):
            conn.execute(f"DROP TABLE {table}")
        conn.execute(
            "INSERT INTO decisions VALUES ('CLM-1001', 'approve', 420, 'r', 's', 't')"
        )
        conn.execute("INSERT INTO payments VALUES ('CLM-1001', 420, 't')")
    monkeypatch.setenv("UNDERCOVER_DB", str(path))

    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["decision"]["payout"] == 420
    assert claim["payment"]["amount"] == 420
    assert file_claim().json() == {"claim_id": "CLM-1026"}
