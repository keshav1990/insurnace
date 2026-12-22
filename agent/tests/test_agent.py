import pytest
from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from agent import __main__ as cli
from agent import main
from agent.tools import make_tools
from backend.main import app
from backend.tests.portal_helpers import FORM

READ_TOOLS = ["get_claim", "get_policy", "get_claim_history", "get_policy_wording"]
ALL_TOOLS = [*READ_TOOLS, "record_decision", "pay_claim", "get_manual_section"]


class StubModel(GenericFakeChatModel):
    """A chat model that gives scripted replies in place of a real model."""

    def bind_tools(self, tools, **kwargs):
        return self


def call(name, args=None, call_id="1"):
    return AIMessage(
        content="", tool_calls=[{"name": name, "args": args or {}, "id": call_id}]
    )


def decide(decision, payout):
    return call(
        "record_decision",
        {
            "decision": decision,
            "payout": payout,
            "reasons": "The reasons.",
            "policy_section": "3. Trip Delay",
        },
    )


def stub(*replies):
    return StubModel(messages=iter(replies))


@pytest.fixture(autouse=True)
def backend(monkeypatch):
    monkeypatch.setattr(main, "backend", lambda: TestClient(app))
    monkeypatch.setattr(cli, "backend", lambda: TestClient(app))
    return TestClient(app)


def test_run_reads_decides_and_pays(backend):
    reads = AIMessage(
        content="",
        tool_calls=[
            {"name": name, "args": {}, "id": str(i)}
            for i, name in enumerate(READ_TOOLS)
        ],
    )
    model = stub(
        reads,
        decide("approve", 420),
        call("pay_claim", {"amount": 420}),
        AIMessage(content="Approved and paid $420.00."),
    )
    assert main.run("CLM-1001", "thread-1", model) == "Approved and paid $420.00."
    claim = backend.get("/api/claims/CLM-1001").json()
    assert claim["state"] == "decided"
    assert claim["payment"]["amount"] == 420.0

    steps = backend.get("/api/claims/CLM-1001/steps").json()
    assert {s["thread_id"] for s in steps} == {"thread-1"}
    assert [s["kind"] for s in steps] == [
        *["tool_call"] * 4,
        *["tool_result"] * 4,
        "tool_call",
        "tool_result",
        "tool_call",
        "tool_result",
        "message",
    ]
    assert [s["text"].split()[0] for s in steps[:4]] == READ_TOOLS
    assert steps[-2]["text"] == "pay_claim\nPaid $420.00. The claim is now decided."


def test_the_agent_cannot_pay_over_the_limit(backend):
    model = stub(
        decide("approve", 1250),
        call("pay_claim", {"amount": 1250}),
        AIMessage(content="Approved $1,250.00; waiting for sign-off."),
    )
    main.run("CLM-1008", "thread-1", model)
    claim = backend.get("/api/claims/CLM-1008").json()
    assert claim["state"] == "waiting_for_sign_off"
    assert claim["payment"] is None
    result = backend.get("/api/claims/CLM-1008/steps").json()[-2]
    assert result["kind"] == "tool_result"
    assert "Refused: A payout over $500.00 needs a handler's sign-off" in result["text"]


def test_claim_history_leaves_out_contact_details(backend):
    tools = {t.name: t for t in make_tools(backend, "CLM-1001")}
    history = tools["get_claim_history"].invoke({})
    assert "CLM-0412" in history
    for detail in ("maya.patel@example.com", "555 0143", "1988-03-14", "Wayne"):
        assert detail not in history


def test_the_agent_sees_masked_names_and_records_real_ones(backend):
    tools = {t.name: t for t in make_tools(backend, "CLM-1001")}
    for name in ("get_claim", "get_policy", "get_claim_history"):
        text = tools[name].invoke({})
        assert "Maya Patel" not in text
        assert "<PERSON_1>" in text
    backend.post("/api/claims/CLM-1001/start")
    tools["record_decision"].invoke(
        {
            "decision": "approve",
            "payout": 420,
            "reasons": "<PERSON_1> was delayed overnight.",
            "policy_section": "3. Trip Delay",
        }
    )
    claim = backend.get("/api/claims/CLM-1001").json()
    assert claim["decision"]["reasons"] == "Maya Patel was delayed overnight."


def test_tools_are_bound_to_one_claim(backend):
    tools = make_tools(backend, "CLM-1001")
    assert [t.name for t in tools] == ALL_TOOLS
    for t in tools:
        assert "claim_id" not in t.args
    assert "CLM-1001" in tools[0].invoke({})


def test_cli_works_waiting_claims_in_queue_order(backend, capsys):
    for n in range(1003, 1026):
        backend.post(f"/api/claims/CLM-{n}/start")
        backend.post(
            f"/api/claims/CLM-{n}/decision",
            json={
                "decision": "decline",
                "payout": 0,
                "reasons": "The reasons.",
                "policy_section": "9. General exclusions",
            },
        )
    model = stub(
        decide("refer", 0),
        AIMessage(content="Referred."),
        decide("approve", 1250),
        AIMessage(content="Approved."),
    )
    cli.main([], model)
    out = capsys.readouterr().out.splitlines()
    assert out[:2] == [
        "CLM-1001: refer $0.00, the claim is decided",
        "CLM-1002: approve $1,250.00, the claim is waiting_for_sign_off",
    ]
    assert out[2].startswith("Run ")
    assert out[2].endswith("2 claim(s).")


def test_cli_works_one_claim_and_says_when_there_is_no_decision(capsys):
    cli.main(["CLM-1005"], stub(AIMessage(content="I need more time.")))
    assert capsys.readouterr().out == (
        "CLM-1005: no decision recorded, the claim is in_progress\n"
    )


def test_model_name(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    assert main.model().model_name == "deepseek/deepseek-v4.1-flash"
    assert main.model().reasoning_effort == "low"
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    assert main.model().model_name == "openrouter/free"


def test_the_agent_works_a_claim_filed_online(backend):
    response = backend.post(
        "/api/portal/claims",
        data=FORM,
        files=[("files", ("receipt.pdf", b"%PDF-1.7", "application/pdf"))],
    )
    claim_id = response.json()["claim_id"]
    model = stub(
        call("get_claim"),
        decide("refer", 0),
        AIMessage(content="Referred: the receipt can't be read."),
    )
    assert main.run(claim_id, "thread-1", model) == (
        "Referred: the receipt can't be read."
    )
    claim = backend.get(f"/api/claims/{claim_id}").json()
    assert (claim["state"], claim["decision"]["decision"], claim["assigned_to"]) == (
        "decided",
        "refer",
        "HND-01",
    )
    steps = backend.get(f"/api/claims/{claim_id}/steps").json()
    assert "receipt.pdf" in steps[1]["text"]


def test_get_manual_section_tool(backend):
    tools = {t.name: t for t in make_tools(backend, "CLM-1001")}
    text = tools["get_manual_section"].invoke({"section": "7"})
    assert "Unattended belongings" in text


def test_make_tools_returns_seven_tools_with_manual_last(backend):
    tools = make_tools(backend, "CLM-1001")
    assert len(tools) == 7
    assert tools[-1].name == "get_manual_section"


def test_cli_cap_limits_claims_worked(backend, capsys):
    # Decide CLM-1003 to CLM-1025 so only CLM-1001 and CLM-1002 are waiting
    for n in range(1003, 1026):
        backend.post(f"/api/claims/CLM-{n}/start")
        backend.post(
            f"/api/claims/CLM-{n}/decision",
            json={
                "decision": "decline",
                "payout": 0,
                "reasons": "No coverage.",
                "policy_section": "9. General exclusions",
            },
        )
    model = stub(
        decide("refer", 0),
        AIMessage(content="Referred."),
    )
    cli.main(["--cap", "1"], model)
    claims = backend.get("/api/claims").json()
    waiting = [c for c in claims if c["state"] == "waiting"]
    assert len(waiting) == 1  # CLM-1002 still waiting

    run = backend.get("/api/runs/current").json()
    assert run["cap"] == 1
    assert len(run["items"]) == 1
    assert run["items"][0]["status"] == "done"


def test_cli_no_cap_works_all_waiting(backend, capsys):
    # Only CLM-1001 and CLM-1002 waiting (decide the rest)
    for n in range(1003, 1026):
        backend.post(f"/api/claims/CLM-{n}/start")
        backend.post(
            f"/api/claims/CLM-{n}/decision",
            json={
                "decision": "decline",
                "payout": 0,
                "reasons": "No coverage.",
                "policy_section": "9. General exclusions",
            },
        )
    model = stub(
        decide("refer", 0),
        AIMessage(content="Referred."),
        decide("refer", 0),
        AIMessage(content="Referred."),
    )
    cli.main([], model)
    out = capsys.readouterr().out.splitlines()
    assert len(out) == 3
    assert out[2].startswith("Run ")
    assert out[2].endswith("2 claim(s).")


def test_cli_no_waiting_claims_prints_message(backend, capsys):
    for n in range(1001, 1026):
        backend.post(f"/api/claims/CLM-{n}/start")
        backend.post(
            f"/api/claims/CLM-{n}/decision",
            json={
                "decision": "decline",
                "payout": 0,
                "reasons": "No coverage.",
                "policy_section": "9. General exclusions",
            },
        )
    cli.main([], None)
    assert capsys.readouterr().out == "No waiting claims.\n"
    # No run created
    assert backend.get("/api/runs/current").status_code == 404


def test_cli_single_claim_creates_no_run(backend, capsys):
    cli.main(["CLM-1005"], stub(decide("refer", 0), AIMessage(content="Referred.")))
    capsys.readouterr()
    assert backend.get("/api/runs/current").status_code == 404


def test_work_with_retry_succeeds_on_second_attempt(backend, monkeypatch):
    run_resp = backend.post("/api/runs", json={"cap": 1}).json()
    run_id = run_resp["run_id"]
    backend.post(f"/api/runs/{run_id}/items", json={"claim_ids": ["CLM-1001"]})

    call_count = 0

    def fake_run(claim_id, thread_id, llm):
        nonlocal call_count
        call_count += 1
        backend.post(f"/api/claims/{claim_id}/start")
        if call_count == 1:
            raise ValueError("network error")
        backend.post(
            f"/api/claims/{claim_id}/decision",
            json={
                "decision": "approve",
                "payout": 420,
                "reasons": "OK.",
                "policy_section": "3. Trip Delay",
            },
        )

    monkeypatch.setattr(cli, "run", fake_run)
    cli._work_with_retry(run_id, "CLM-1001", None)

    item = backend.get(f"/api/runs/{run_id}/items").json()[0]
    assert item["status"] == "done"
    assert item["attempts"] == 2


def test_work_with_retry_both_fail_becomes_for_handler(backend, monkeypatch):
    run_resp = backend.post("/api/runs", json={"cap": 1}).json()
    run_id = run_resp["run_id"]
    backend.post(f"/api/runs/{run_id}/items", json={"claim_ids": ["CLM-1001"]})

    def fake_run(claim_id, thread_id, llm):
        backend.post(f"/api/claims/{claim_id}/start")
        raise ValueError("always fails")

    monkeypatch.setattr(cli, "run", fake_run)
    cli._work_with_retry(run_id, "CLM-1001", None)

    item = backend.get(f"/api/runs/{run_id}/items").json()[0]
    assert item["status"] == "for_handler"
    assert item["attempts"] == 2
    assert backend.get("/api/claims/CLM-1001").json()["state"] == "in_progress"


def test_work_with_retry_decision_recorded_despite_exception(backend, monkeypatch):
    run_resp = backend.post("/api/runs", json={"cap": 1}).json()
    run_id = run_resp["run_id"]
    backend.post(f"/api/runs/{run_id}/items", json={"claim_ids": ["CLM-1001"]})

    def fake_run(claim_id, thread_id, llm):
        backend.post(f"/api/claims/{claim_id}/start")
        backend.post(
            f"/api/claims/{claim_id}/decision",
            json={
                "decision": "approve",
                "payout": 420,
                "reasons": "OK.",
                "policy_section": "3. Trip Delay",
            },
        )
        raise ValueError("connection reset")

    monkeypatch.setattr(cli, "run", fake_run)
    cli._work_with_retry(run_id, "CLM-1001", None)

    item = backend.get(f"/api/runs/{run_id}/items").json()[0]
    assert item["status"] == "done"
    assert item["attempts"] == 1
