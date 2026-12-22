"""The UnderCover backend."""

import json
import uuid

from fastapi import FastAPI, HTTPException, status

from backend import db, portal, team
from backend.claims import (
    AGENT,
    approval_limit,
    assign_next,
    claim_row,
    conflict,
    declined,
    handler_record,
    load_claim,
    log,
    pay,
    reference,
    set_state,
    verdict_line,
)
from backend.models import (
    AddOn,
    Claim,
    ClaimSummary,
    Customer,
    DecisionIn,
    Handler,
    ManualIndex,
    ManualSection,
    PaymentIn,
    Plan,
    Policy,
    Run,
    RunIn,
    RunItem,
    RunItemsIn,
    RunItemUpdate,
    SignOffIn,
    Step,
    StepIn,
    Text,
)

app = FastAPI(title="UnderCover")
app.include_router(portal.router)
app.include_router(team.router)


def _parse_manual() -> list[dict]:
    """Parse data/claims_manual.md into sections by ## heading."""
    text = db.CLAIMS_MANUAL.read_text(encoding="utf-8")
    sections = []
    for chunk in text.split("\n## ")[1:]:
        first_line, _, body = chunk.partition("\n")
        heading = first_line.strip()
        num, _, rest = heading.partition(".")
        sections.append(
            {"id": num.strip(), "title": rest.strip(), "text": body.strip()}
        )
    return sections


MANUAL_SECTIONS = _parse_manual()


@app.get("/api/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}


@app.get("/api/claims", operation_id="list_claims")
def list_claims() -> list[ClaimSummary]:
    """List the claims in queue order, with where each one stands."""
    with db.transaction() as conn:
        rows = conn.execute(
            "SELECT c.record, c.state, d.decision, d.payout, a.handler_id"
            " FROM claims c LEFT JOIN decisions d USING (claim_id)"
            " LEFT JOIN assignments a USING (claim_id) ORDER BY c.position"
        ).fetchall()
    return [
        ClaimSummary.model_validate(
            json.loads(r["record"])
            | {
                "state": r["state"],
                "decision": r["decision"],
                "payout": r["payout"],
                "assigned_to": r["handler_id"],
            }
        )
        for r in rows
    ]


@app.get("/api/claims/{claim_id}", operation_id="get_claim")
def get_claim(claim_id: str) -> Claim:
    """Get a claim in full, with its decision, sign-off and payment."""
    with db.transaction() as conn:
        return load_claim(conn, claim_id)


@app.get("/api/claims/{claim_id}/policy", operation_id="get_policy")
def get_policy(claim_id: str) -> Policy:
    """Get the policy for a claim, with its plan's limits and its add-ons."""
    with db.transaction() as conn:
        claim = claim_row(conn, claim_id)
        policy = json.loads(
            conn.execute(
                "SELECT record FROM policies WHERE policy_id = ?",
                (claim["policy_id"],),
            ).fetchone()["record"]
        )
        plans = reference(conn, "plans")
    return Policy.model_validate(
        policy
        | {
            "cover_starts_on": policy["purchased_on"],
            "cover_ends_on": policy["trip"]["returns_on"],
            "plan": next(
                Plan.model_validate(p)
                for p in plans["plans"]
                if p["plan"] == policy["plan"]
            ),
            "add_ons": [
                AddOn.model_validate(a)
                for a in plans["add_ons"]
                if a["add_on"] in policy["add_ons"]
            ],
            "deductible_applies_to": plans["deductible_applies_to"],
        }
    )


@app.get("/api/claims/{claim_id}/customer", operation_id="get_customer")
def get_customer(claim_id: str) -> Customer:
    """Get the customer for a claim, with their earlier claims."""
    with db.transaction() as conn:
        claim = claim_row(conn, claim_id)
        row = conn.execute(
            "SELECT record FROM customers WHERE customer_id = ?",
            (claim["customer_id"],),
        ).fetchone()
    return Customer.model_validate_json(row["record"])


@app.get("/api/policy-wording", operation_id="get_policy_wording")
def get_policy_wording() -> Text:
    """Get the policy wording, the contract that decisions follow."""
    return Text(text=db.POLICY_WORDING.read_text(encoding="utf-8"))


@app.get("/api/instructions", operation_id="get_instructions")
def get_instructions() -> Text:
    """Get the UnderCover Agent's instructions."""
    return Text(text=db.INSTRUCTIONS.read_text(encoding="utf-8"))


@app.get("/api/handlers", operation_id="list_handlers")
def list_handlers() -> list[Handler]:
    """List the claims handlers."""
    with db.transaction() as conn:
        rows = conn.execute(
            "SELECT record FROM handlers ORDER BY handler_id"
        ).fetchall()
    return [Handler.model_validate_json(r["record"]) for r in rows]


@app.post("/api/claims/{claim_id}/start", operation_id="start_claim")
def start_claim(claim_id: str) -> Claim:
    """Mark a waiting claim, or one whose last run stopped early, as in progress."""
    with db.transaction() as conn:
        state = claim_row(conn, claim_id)["state"]
        if state not in ("waiting", "in_progress"):
            raise conflict(f"Claim {claim_id} is {state} and cannot be started")
        set_state(conn, claim_id, "in_progress")
        log(conn, claim_id, AGENT, "Started work on the claim")
        return load_claim(conn, claim_id)


@app.post("/api/claims/{claim_id}/steps", operation_id="record_step")
def record_step(claim_id: str, step: StepIn) -> Step:
    """Record one step the agent took on a claim."""
    with db.transaction() as conn:
        claim_row(conn, claim_id)
        row = conn.execute(
            "INSERT INTO steps (claim_id, thread_id, kind, text, created_at)"
            " VALUES (?, ?, ?, ?, ?) RETURNING *",
            (claim_id, step.thread_id, step.kind, step.text, db.now()),
        ).fetchone()
        return Step.model_validate(dict(row))


@app.get("/api/claims/{claim_id}/steps", operation_id="list_steps")
def list_steps(claim_id: str) -> list[Step]:
    """List the steps the agent has taken on a claim, oldest first."""
    with db.transaction() as conn:
        claim_row(conn, claim_id)
        rows = conn.execute(
            "SELECT * FROM steps WHERE claim_id = ? ORDER BY step_id", (claim_id,)
        ).fetchall()
    return [Step.model_validate(dict(r)) for r in rows]


@app.post("/api/claims/{claim_id}/decision", operation_id="record_decision")
def record_decision(claim_id: str, decision: DecisionIn) -> Claim:
    """Record the decision on a claim in progress: approve, decline or refer."""
    payout = round(decision.payout, 2)
    approve = decision.decision == "approve"
    if approve and payout == 0:
        raise HTTPException(422, "An approval needs a payout above 0")
    if not approve and payout != 0:
        raise HTTPException(422, "A decline or a referral has a payout of 0")
    with db.transaction() as conn:
        state = claim_row(conn, claim_id)["state"]
        if state != "in_progress":
            raise conflict(
                f"Claim {claim_id} is {state}; a decision is recorded only while"
                " the claim is in progress"
            )
        conn.execute(
            "INSERT OR REPLACE INTO decisions VALUES (?, ?, ?, ?, ?, ?)",
            (
                claim_id,
                decision.decision,
                payout,
                decision.reasons,
                decision.policy_section,
                db.now(),
            ),
        )
        log(conn, claim_id, AGENT, verdict_line(decision.decision, payout))
        if not approve:
            set_state(conn, claim_id, "decided")
        elif payout > approval_limit(conn):
            set_state(conn, claim_id, "waiting_for_sign_off")
        if decision.decision == "refer":
            assign_next(conn, claim_id)
        elif decision.decision == "decline":
            declined(conn, claim_id)
        return load_claim(conn, claim_id)


@app.post("/api/claims/{claim_id}/payment", operation_id="pay_claim")
def pay_claim(claim_id: str, payment: PaymentIn) -> Claim:
    """Pay an approved claim; a payout over the limit waits for a handler."""
    amount = round(payment.amount, 2)
    with db.transaction() as conn:
        claim = load_claim(conn, claim_id)
        decision = claim.decision
        if (
            claim.payment
            or decision is None
            or decision.decision != "approve"
            or decision.payout != amount
        ):
            raise conflict(f"Claim {claim_id} has no unpaid approval of ${amount:,.2f}")
        limit = approval_limit(conn)
        if amount > limit and claim.sign_off is None:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                f"A payout over ${limit:,.2f} needs a handler's sign-off. The claim"
                " is waiting for sign-off, and the payment will be made then.",
            )
        pay(conn, claim_id, amount, AGENT)
        return load_claim(conn, claim_id)


@app.get("/api/claims-manual", operation_id="list_manual")
def list_manual() -> list[ManualIndex]:
    """List the claims manual's sections by number and title."""
    return [ManualIndex(id=s["id"], title=s["title"]) for s in MANUAL_SECTIONS]


@app.get("/api/claims-manual/{section_id}", operation_id="get_manual_section")
def get_manual_section_endpoint(section_id: str) -> ManualSection:
    """Get one section of the claims manual by its number."""
    norm = section_id.split(".", maxsplit=1)[0].strip()
    for s in MANUAL_SECTIONS:
        if s["id"] == norm:
            return ManualSection(**s)
    raise HTTPException(404, f"Section {section_id!r} not found")


@app.post("/api/runs", operation_id="create_run")
def create_run(body: RunIn) -> Run:
    """Create a new run with an optional cap."""
    run_id = str(uuid.uuid4())
    created_at = db.now()
    with db.transaction() as conn:
        conn.execute(
            "INSERT INTO runs VALUES (?, ?, ?)", (run_id, created_at, body.cap)
        )
    return Run(run_id=run_id, created_at=created_at, cap=body.cap, items=[])


@app.get("/api/runs/current", operation_id="get_current_run")
def get_current_run() -> Run:
    """Get the most recently created run with its items."""
    with db.transaction() as conn:
        row = conn.execute("SELECT * FROM runs ORDER BY rowid DESC LIMIT 1").fetchone()
        if not row:
            raise HTTPException(404, "No runs exist")
        items = conn.execute(
            "SELECT * FROM run_items WHERE run_id = ?", (row["run_id"],)
        ).fetchall()
        return Run(
            run_id=row["run_id"],
            created_at=row["created_at"],
            cap=row["cap"],
            items=[RunItem(**dict(r)) for r in items],
        )


@app.get("/api/runs/{run_id}/items", operation_id="list_run_items")
def list_run_items(run_id: str) -> list[RunItem]:
    """List the items for a run."""
    with db.transaction() as conn:
        rows = conn.execute(
            "SELECT * FROM run_items WHERE run_id = ?", (run_id,)
        ).fetchall()
    return [RunItem(**dict(r)) for r in rows]


@app.post("/api/runs/{run_id}/items", operation_id="add_run_items")
def add_run_items(run_id: str, body: RunItemsIn) -> list[RunItem]:
    """Add claim ids to a run as todo items; existing items are skipped."""
    with db.transaction() as conn:
        for claim_id in body.claim_ids:
            conn.execute(
                "INSERT OR IGNORE INTO run_items (run_id, claim_id, status, attempts)"
                " VALUES (?, ?, 'todo', 0)",
                (run_id, claim_id),
            )
        rows = conn.execute(
            "SELECT * FROM run_items WHERE run_id = ?", (run_id,)
        ).fetchall()
    return [RunItem(**dict(r)) for r in rows]


@app.put("/api/runs/{run_id}/items/{claim_id}", operation_id="update_run_item")
def update_run_item(run_id: str, claim_id: str, body: RunItemUpdate) -> RunItem:
    """Update a run item's status, result and attempts."""
    with db.transaction() as conn:
        if not conn.execute(
            "SELECT 1 FROM run_items WHERE run_id = ? AND claim_id = ?",
            (run_id, claim_id),
        ).fetchone():
            raise HTTPException(404, f"Run item {run_id}/{claim_id} not found")
        conn.execute(
            "UPDATE run_items SET status = ?, result = ?, attempts = ?"
            " WHERE run_id = ? AND claim_id = ?",
            (body.status, body.result, body.attempts, run_id, claim_id),
        )
        row = conn.execute(
            "SELECT * FROM run_items WHERE run_id = ? AND claim_id = ?",
            (run_id, claim_id),
        ).fetchone()
    return RunItem(**dict(row))


@app.post("/api/claims/{claim_id}/reset", operation_id="reset_claim")
def reset_claim(claim_id: str) -> Claim:
    """Reset an in-progress claim back to waiting for a retry."""
    with db.transaction() as conn:
        state = claim_row(conn, claim_id)["state"]
        if state != "in_progress":
            raise conflict(f"Claim {claim_id} is {state}, not in_progress")
        set_state(conn, claim_id, "waiting")
        log(conn, claim_id, AGENT, "Claim reset to waiting for retry")
        return load_claim(conn, claim_id)


@app.get("/api/queue-instructions", operation_id="get_queue_instructions")
def get_queue_instructions() -> Text:
    """Get the queue runner's instructions."""
    return Text(text=db.QUEUE_INSTRUCTIONS.read_text(encoding="utf-8"))


@app.post("/api/claims/{claim_id}/sign-off", operation_id="sign_off")
def sign_off(claim_id: str, body: SignOffIn) -> Claim:
    """Sign off a payout over the limit as a handler, which releases the payment."""
    with db.transaction() as conn:
        state = claim_row(conn, claim_id)["state"]
        if state != "waiting_for_sign_off":
            raise conflict(f"Claim {claim_id} is {state}, not waiting for sign-off")
        handler = handler_record(conn, body.handler_id)
        if not handler.can_approve_over_limit:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                f"{handler.name} cannot sign off payouts over the limit",
            )
        conn.execute(
            "INSERT INTO sign_offs VALUES (?, ?, ?)",
            (claim_id, handler.handler_id, db.now()),
        )
        log(conn, claim_id, handler.handler_id, "Signed off the payout")
        payout = conn.execute(
            "SELECT payout FROM decisions WHERE claim_id = ?", (claim_id,)
        ).fetchone()["payout"]
        pay(conn, claim_id, payout, handler.handler_id)
        return load_claim(conn, claim_id)
