from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app)


# --- Phase 1: Claims manual ---


def test_list_manual_includes_section_7():
    resp = client.get("/api/claims-manual")
    assert resp.status_code == 200
    assert {"id": "7", "title": "Interpretation notes"} in resp.json()


def test_get_manual_section_7():
    resp = client.get("/api/claims-manual/7")
    assert resp.status_code == 200
    assert "Unattended belongings" in resp.json()["text"]


def test_get_manual_section_9():
    resp = client.get("/api/claims-manual/9")
    assert resp.status_code == 200
    assert "third claim" in resp.json()["text"]


def test_get_manual_section_not_found():
    assert client.get("/api/claims-manual/99").status_code == 404


def test_get_manual_section_with_trailing_dot():
    r1 = client.get("/api/claims-manual/7")
    r2 = client.get("/api/claims-manual/7.")
    assert r1.json() == r2.json()


def test_get_manual_section_with_full_title():
    r1 = client.get("/api/claims-manual/7")
    r2 = client.get("/api/claims-manual/7.%20Interpretation%20notes")
    assert r1.json() == r2.json()


# --- Phase 2: Run tracking ---


def test_create_run():
    resp = client.post("/api/runs", json={"cap": 5})
    assert resp.status_code == 200
    data = resp.json()
    assert data["cap"] == 5
    assert "run_id" in data
    assert data["items"] == []


def test_no_current_run_returns_404():
    assert client.get("/api/runs/current").status_code == 404


def test_current_run_is_most_recent():
    client.post("/api/runs", json={"cap": 1})
    run2 = client.post("/api/runs", json={"cap": 2}).json()
    current = client.get("/api/runs/current").json()
    assert current["run_id"] == run2["run_id"]
    assert current["cap"] == 2


def test_add_run_items_returns_todo_items():
    run = client.post("/api/runs", json={"cap": 5}).json()
    run_id = run["run_id"]
    items = client.post(
        f"/api/runs/{run_id}/items",
        json={"claim_ids": ["CLM-1001", "CLM-1002"]},
    ).json()
    assert len(items) == 2
    assert all(i["status"] == "todo" for i in items)
    assert all(i["attempts"] == 0 for i in items)


def test_add_run_items_is_idempotent():
    run = client.post("/api/runs", json={"cap": 5}).json()
    run_id = run["run_id"]
    client.post(
        f"/api/runs/{run_id}/items", json={"claim_ids": ["CLM-1001", "CLM-1002"]}
    )
    items = client.post(
        f"/api/runs/{run_id}/items", json={"claim_ids": ["CLM-1001", "CLM-1002"]}
    ).json()
    assert len(items) == 2


def test_update_run_item():
    run = client.post("/api/runs", json={"cap": 5}).json()
    run_id = run["run_id"]
    client.post(f"/api/runs/{run_id}/items", json={"claim_ids": ["CLM-1001"]})
    updated = client.put(
        f"/api/runs/{run_id}/items/CLM-1001",
        json={"status": "done", "result": "approve $420.00", "attempts": 1},
    ).json()
    assert updated["status"] == "done"
    assert updated["result"] == "approve $420.00"
    assert updated["attempts"] == 1


def test_current_run_reflects_updated_item():
    run = client.post("/api/runs", json={"cap": 5}).json()
    run_id = run["run_id"]
    client.post(f"/api/runs/{run_id}/items", json={"claim_ids": ["CLM-1001"]})
    client.put(
        f"/api/runs/{run_id}/items/CLM-1001",
        json={"status": "done", "result": "approve $420.00", "attempts": 1},
    )
    current = client.get("/api/runs/current").json()
    item = next(i for i in current["items"] if i["claim_id"] == "CLM-1001")
    assert item["status"] == "done"


def test_reset_in_progress_claim():
    client.post("/api/claims/CLM-1001/start")
    resp = client.post("/api/claims/CLM-1001/reset")
    assert resp.status_code == 200
    assert resp.json()["state"] == "waiting"


def test_reset_waiting_claim_returns_409():
    resp = client.post("/api/claims/CLM-1001/reset")
    assert resp.status_code == 409


def test_reset_decided_claim_returns_409():
    client.post("/api/claims/CLM-1001/start")
    client.post(
        "/api/claims/CLM-1001/decision",
        json={
            "decision": "decline",
            "payout": 0,
            "reasons": "No coverage.",
            "policy_section": "9. General exclusions",
        },
    )
    assert client.post("/api/claims/CLM-1001/reset").status_code == 409


# --- Phase 5: Queue instructions ---


def test_queue_instructions_contain_cap():
    resp = client.get("/api/queue-instructions")
    assert resp.status_code == 200
    assert "cap" in resp.json()["text"]
