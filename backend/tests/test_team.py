from backend.tests.portal_helpers import (
    client,
    decide,
    emails,
    file_claim,
    handler_decision,
    open_session,
)


def assigned(claim_id):
    return client.get(f"/api/claims/{claim_id}").json()["assigned_to"]


def note(text, for_customer, claim_id="CLM-1026"):
    return client.post(
        f"/api/claims/{claim_id}/notes",
        json={"handler_id": "HND-01", "for_customer": for_customer, "text": text},
    )


def test_referrals_go_to_each_handler_in_turn():
    for claim_id in ("CLM-1001", "CLM-1002", "CLM-1003", "CLM-1004"):
        decide(claim_id, "refer")
    assert [assigned(c) for c in ("CLM-1001", "CLM-1002", "CLM-1003", "CLM-1004")] == [
        "HND-01",
        "HND-02",
        "HND-03",
        "HND-01",
    ]
    decide("CLM-1005", "decline")
    assert assigned("CLM-1005") is None
    summaries = {c["claim_id"]: c for c in client.get("/api/claims").json()}
    assert summaries["CLM-1002"]["assigned_to"] == "HND-02"


def test_a_handler_can_reassign_a_claim():
    decide("CLM-1001", "refer")
    response = client.post(
        "/api/claims/CLM-1001/assignment",
        json={"handler_id": "HND-03", "by_handler_id": "HND-01"},
    )
    assert response.json()["assigned_to"] == "HND-03"
    last = client.get("/api/claims/CLM-1001/history").json()[-1]
    assert (last["actor_name"], last["text"]) == (
        "Dana Whitfield",
        "Assigned to Priya Raman",
    )
    unknown = {"handler_id": "HND-99", "by_handler_id": "HND-01"}
    assert (
        client.post("/api/claims/CLM-1001/assignment", json=unknown).status_code == 404
    )


def test_a_note_for_the_customer_is_emailed_and_an_internal_one_is_not():
    file_claim()
    assert note("Checking the hotel.", for_customer=False).status_code == 201
    assert len(emails()) == 1
    notes = note("Please send the hotel bill.", for_customer=True).json()
    assert [(n["author_name"], n["for_customer"]) for n in notes] == [
        ("Dana Whitfield", False),
        ("Dana Whitfield", True),
    ]
    email = emails()[0]
    assert email["subject"] == "A note about your claim CLM-1026"
    assert "Please send the hotel bill." in email["body"]
    assert note("Hi", for_customer=True, claim_id="CLM-9999").status_code == 404


def test_a_handler_approves_a_referred_claim_and_it_is_paid():
    decide("CLM-1001", "refer")
    claim = handler_decision("CLM-1001", "approve", 400).json()
    assert claim["state"] == "decided"
    assert claim["decision"]["decision"] == "approve"
    assert claim["payment"]["amount"] == 400
    assert emails()[0]["subject"] == "Your claim CLM-1001 has been paid"


def test_a_large_approval_by_a_handler_waits_for_a_sign_off():
    decide("CLM-1001", "refer")
    claim = handler_decision("CLM-1001", "approve", 1500).json()
    assert (claim["state"], claim["payment"]) == ("waiting_for_sign_off", None)
    signed = client.post("/api/claims/CLM-1001/sign-off", json={"handler_id": "HND-02"})
    assert signed.json()["payment"]["amount"] == 1500


def test_a_handler_declines_a_referred_claim():
    decide("CLM-1001", "refer")
    claim = handler_decision("CLM-1001", "decline", 0).json()
    assert (claim["state"], claim["decision"]["decision"]) == ("decided", "decline")
    assert emails()[0]["subject"] == "A decision on your claim CLM-1001"


def test_a_handler_decides_only_referred_claims():
    assert handler_decision("CLM-1001", "approve", 100).status_code == 409
    decide("CLM-1002", "approve", 100)
    assert handler_decision("CLM-1002", "approve", 100).status_code == 409
    decide("CLM-1003", "refer")
    assert handler_decision("CLM-1003", "approve", 0).status_code == 422
    assert handler_decision("CLM-1003", "decline", 50).status_code == 422
    assert handler_decision("CLM-1003", "decline", 0, "HND-99").status_code == 404


def test_the_history_tells_the_whole_story():
    file_claim()
    decide("CLM-1026", "refer")
    note("Please send the hotel bill.", for_customer=True)
    client.post(
        "/api/portal/replies", json={"text": "Attached."}, headers=open_session()
    )
    handler_decision("CLM-1026", "approve", 420)
    history = client.get("/api/claims/CLM-1026/history").json()
    assert [(h["actor_name"], h["text"]) for h in history] == [
        ("Customer", "Filed the claim online"),
        ("UnderCover Agent", "Started work on the claim"),
        ("UnderCover Agent", "Referred the claim to a handler"),
        ("UnderCover", "Assigned to Dana Whitfield"),
        ("Dana Whitfield", "Wrote a note to the customer"),
        ("Customer", "Opened the claim online"),
        ("Customer", "Replied to our notes"),
        ("Dana Whitfield", "Approved $420.00"),
        ("Dana Whitfield", "Paid $420.00"),
    ]
    assert client.get("/api/claims/CLM-9999/history").status_code == 404
    assert client.get("/api/claims/CLM-9999/notes").status_code == 404
    assert client.get("/api/claims/CLM-9999/files").status_code == 404
