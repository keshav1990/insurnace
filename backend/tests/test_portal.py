import sqlite3

from backend import db
from backend.tests.portal_helpers import (
    EMAIL,
    client,
    decide,
    emails,
    file_claim,
    handler_decision,
    latest_code,
    open_session,
    pdf,
)

SENT = (
    "If those details match a claim, we've emailed a code to the address on the policy."
)


def ask_for_code(claim_id="CLM-1026", email=EMAIL):
    return client.post("/api/portal/codes", json={"email": email, "claim_id": claim_id})


def try_code(code, claim_id="CLM-1026"):
    return client.post(
        "/api/portal/sessions", json={"claim_id": claim_id, "code": code}
    )


def my_claim(headers):
    return client.get("/api/portal/claim", headers=headers)


def run_sql(sql):
    with sqlite3.connect(db.path()) as conn:
        conn.execute(sql)


def test_the_right_details_get_a_code_by_email():
    file_claim()
    response = ask_for_code(email=EMAIL.upper(), claim_id="clm-1026")
    assert response.status_code == 202
    assert response.json() == {"message": SENT}
    assert emails()[0]["subject"] == "Your code for claim CLM-1026"
    assert len(latest_code()) == 6


def test_wrong_details_get_the_same_answer_and_no_email():
    file_claim()
    for claim_id, email in [("CLM-1026", "x@example.com"), ("CLM-9999", EMAIL)]:
        response = ask_for_code(claim_id, email)
        assert (response.status_code, response.json()) == (202, {"message": SENT})
    assert len(emails()) == 1


def test_a_code_works_once():
    file_claim()
    ask_for_code()
    code = latest_code()
    wrong = "000000" if code != "000000" else "111111"
    assert try_code(wrong).status_code == 401
    assert try_code(code, "CLM-1001").status_code == 401
    session = try_code(code)
    assert session.status_code == 201
    token = session.json()["token"]
    assert my_claim({"Authorization": f"Bearer {token}"}).status_code == 200
    assert try_code(code).status_code == 401


def test_an_expired_code_is_refused():
    file_claim()
    ask_for_code()
    run_sql("UPDATE codes SET expires_at = '2000-01-01T00:00:00+00:00'")
    assert try_code(latest_code()).status_code == 401


def test_five_wrong_tries_end_a_code_and_a_new_one_works():
    file_claim()
    ask_for_code()
    code = latest_code()
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(5):
        assert try_code(wrong).status_code == 401
    assert try_code(code).status_code == 401
    ask_for_code()
    assert try_code(latest_code()).status_code == 201


def test_a_new_code_replaces_the_old_one():
    file_claim()
    ask_for_code()
    first = latest_code()
    ask_for_code()
    assert try_code(latest_code()).status_code == 201
    assert try_code(first).status_code == 401


def test_a_claim_gets_five_codes_an_hour():
    file_claim()
    for _ in range(5):
        assert ask_for_code().status_code == 202
    assert ask_for_code().status_code == 429


def test_a_session_is_for_one_claim_and_runs_out():
    file_claim()
    mine = open_session()
    theirs = open_session("CLM-1001")
    assert my_claim(mine).json()["claim_id"] == "CLM-1026"
    assert my_claim(theirs).json()["claim_id"] == "CLM-1001"
    run_sql("UPDATE customer_sessions SET expires_at = '2000-01-01T00:00:00+00:00'")
    assert my_claim(mine).status_code == 401
    assert my_claim({"Authorization": "Bearer made-up"}).status_code == 401
    assert client.get("/api/portal/claim").status_code == 401


def status_of(headers):
    return my_claim(headers).json()["status"]


def test_the_customer_sees_where_the_claim_stands():
    file_claim()
    file_claim()
    file_claim()
    sessions = {c: open_session(c) for c in ("CLM-1026", "CLM-1027", "CLM-1028")}
    assert status_of(sessions["CLM-1026"]) == "Received"
    client.post("/api/claims/CLM-1026/start")
    assert status_of(sessions["CLM-1026"]) == "Being reviewed"

    decide("CLM-1026", "refer")
    claim = my_claim(sessions["CLM-1026"]).json()
    assert (claim["status"], claim["reasons"], claim["can_reply"]) == (
        "With our claims team",
        None,
        True,
    )

    decide("CLM-1027", "approve", 1500)
    claim = my_claim(sessions["CLM-1027"]).json()
    assert claim["status"] == "Approved, waiting for a final check"
    assert claim["can_reply"] is False
    client.post("/api/claims/CLM-1027/sign-off", json={"handler_id": "HND-01"})
    claim = my_claim(sessions["CLM-1027"]).json()
    assert (claim["status"], claim["payout"]) == ("Paid", 1500)

    decide("CLM-1028", "decline")
    claim = my_claim(sessions["CLM-1028"]).json()
    assert (claim["status"], claim["reasons"]) == ("Declined", "The reasons.")


def test_the_customer_never_sees_internal_notes_or_names():
    file_claim()
    for for_customer, text in [(False, "Looks odd."), (True, "Please send the bill.")]:
        client.post(
            "/api/claims/CLM-1026/notes",
            json={"handler_id": "HND-01", "for_customer": for_customer, "text": text},
        )
    claim = my_claim(open_session()).json()
    assert claim["notes"] == [
        {
            "author": "UnderCover claims",
            "text": "Please send the bill.",
            "created_at": claim["notes"][0]["created_at"],
        }
    ]
    assert claim["files"] == ["receipt.pdf"]
    assert "Looks odd" not in str(claim)
    assert "Dana" not in str(claim)


def test_a_reply_and_an_upload_reach_the_team():
    file_claim()
    session = open_session()
    reply = client.post(
        "/api/portal/replies", json={"text": "Here it is."}, headers=session
    )
    assert reply.status_code == 201
    assert reply.json()["notes"][0]["author"] == "You"
    upload = client.post(
        "/api/portal/files", files=[pdf("bill.pdf"), pdf()], headers=session
    )
    assert upload.json()["files"] == ["receipt.pdf", "bill.pdf", "receipt (2).pdf"]

    notes = client.get("/api/claims/CLM-1026/notes").json()
    assert [(n["author"], n["author_name"], n["text"]) for n in notes] == [
        ("customer", "Customer", "Here it is.")
    ]
    documents = client.get("/api/claims/CLM-1026").json()["documents"]
    assert [d["name"] for d in documents] == [
        "receipt.pdf",
        "bill.pdf",
        "receipt (2).pdf",
    ]
    history = [h["text"] for h in client.get("/api/claims/CLM-1026/history").json()]
    assert history[-2:] == ["Replied to our notes", "Uploaded 2 files"]


def test_a_decided_claim_takes_no_more_replies_or_files():
    file_claim()
    session = open_session()
    decide("CLM-1026", "refer")
    handler_decision("CLM-1026", "decline", 0)
    reply = client.post("/api/portal/replies", json={"text": "But"}, headers=session)
    assert reply.status_code == 409
    upload = client.post("/api/portal/files", files=[pdf()], headers=session)
    assert upload.status_code == 409
