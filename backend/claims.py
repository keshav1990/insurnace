"""Reading and changing claims, for the team's, the agent's and customers' routes."""

import json
import os
import sqlite3
from typing import Any

from fastapi import HTTPException, status

from backend import db
from backend.models import (
    Claim,
    Decision,
    Handler,
    Payment,
    SignOff,
    State,
    Verdict,
)

AGENT = "agent"
CUSTOMER = "customer"
SYSTEM = "system"


def reference(conn: sqlite3.Connection, name: str) -> Any:
    """Return a reference record: the plans or the company settings."""
    row = conn.execute(
        "SELECT record FROM reference WHERE name = ?", (name,)
    ).fetchone()
    return json.loads(row["record"])


def claim_row(conn: sqlite3.Connection, claim_id: str) -> sqlite3.Row:
    """Return a claim's row, or raise 404."""
    row = conn.execute(
        "SELECT * FROM claims WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"No claim {claim_id}")
    return row


def handler_record(conn: sqlite3.Connection, handler_id: str) -> Handler:
    """Return a handler, or raise 404."""
    row = conn.execute(
        "SELECT record FROM handlers WHERE handler_id = ?", (handler_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"No handler {handler_id}")
    return Handler.model_validate_json(row["record"])


def load_claim(conn: sqlite3.Connection, claim_id: str) -> Claim:
    """Assemble a claim with its state, decision, sign-off, payment and handler."""
    row = claim_row(conn, claim_id)
    decision = conn.execute(
        "SELECT * FROM decisions WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    sign_off = conn.execute(
        "SELECT * FROM sign_offs WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    payment = conn.execute(
        "SELECT * FROM payments WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    assignment = conn.execute(
        "SELECT handler_id FROM assignments WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    return Claim.model_validate(
        json.loads(row["record"])
        | {
            "state": row["state"],
            "decision": Decision.model_validate(dict(decision)) if decision else None,
            "sign_off": SignOff(
                handler_id=sign_off["handler_id"],
                handler_name=handler_record(conn, sign_off["handler_id"]).name,
                signed_off_at=sign_off["signed_off_at"],
            )
            if sign_off
            else None,
            "payment": Payment.model_validate(dict(payment)) if payment else None,
            "assigned_to": assignment["handler_id"] if assignment else None,
        }
    )


def conflict(message: str) -> HTTPException:
    """Return a 409 for a request the claim's state does not allow."""
    return HTTPException(status.HTTP_409_CONFLICT, message)


def set_state(conn: sqlite3.Connection, claim_id: str, state: State) -> None:
    """Move a claim to a new state."""
    conn.execute("UPDATE claims SET state = ? WHERE claim_id = ?", (state, claim_id))


def approval_limit(conn: sqlite3.Connection) -> float:
    """Return the payout above which a handler must sign off."""
    return reference(conn, "company")["payout_approval_limit"]


def log(conn: sqlite3.Connection, claim_id: str, actor: str, text: str) -> None:
    """Add a line to a claim's history, by the customer, agent, system or a handler."""
    conn.execute(
        "INSERT INTO history (claim_id, actor, text, created_at) VALUES (?, ?, ?, ?)",
        (claim_id, actor, text, db.now()),
    )


def verdict_line(decision: Verdict, payout: float) -> str:
    """Describe a decision for the claim's history."""
    if decision == "approve":
        return f"Approved ${payout:,.2f}"
    if decision == "decline":
        return "Declined the claim"
    return "Referred the claim to a handler"


def app_url() -> str:
    """Return the dashboard's address, for links in emails."""
    return os.getenv("UNDERCOVER_APP_URL", "http://localhost:5173")


def email_customer(
    conn: sqlite3.Connection, claim_id: str, subject: str, body: str
) -> None:
    """Put an email to the claim's customer in the outbox, with a link to the claim."""
    to = conn.execute(
        "SELECT json_extract(u.record, '$.email') AS email FROM claims c"
        " JOIN customers u USING (customer_id) WHERE c.claim_id = ?",
        (claim_id,),
    ).fetchone()["email"]
    link = f"{app_url()}/#/my-claim/{claim_id}"
    conn.execute(
        "INSERT INTO outbox (to_address, subject, body, created_at)"
        " VALUES (?, ?, ?, ?)",
        (to, subject, f"{body}\n\nSee your claim at {link}", db.now()),
    )


def pay(conn: sqlite3.Connection, claim_id: str, amount: float, actor: str) -> None:
    """Record a payment; the primary key means a claim is never paid twice."""
    conn.execute("INSERT INTO payments VALUES (?, ?, ?)", (claim_id, amount, db.now()))
    set_state(conn, claim_id, "decided")
    log(conn, claim_id, actor, f"Paid ${amount:,.2f}")
    email_customer(
        conn,
        claim_id,
        f"Your claim {claim_id} has been paid",
        f"We've approved your claim {claim_id} and paid ${amount:,.2f}.",
    )


def declined(conn: sqlite3.Connection, claim_id: str) -> None:
    """Tell the customer their claim was declined."""
    email_customer(
        conn,
        claim_id,
        f"A decision on your claim {claim_id}",
        f"We're sorry, but we've declined your claim {claim_id}."
        " The reasons are on your claim's page.",
    )


def assign(
    conn: sqlite3.Connection, claim_id: str, handler_id: str, actor: str
) -> None:
    """Assign a claim to a handler, replacing any earlier assignment."""
    name = handler_record(conn, handler_id).name
    conn.execute(
        "INSERT OR REPLACE INTO assignments VALUES (?, ?, ?)",
        (claim_id, handler_id, db.now()),
    )
    log(conn, claim_id, actor, f"Assigned to {name}")


def assign_next(conn: sqlite3.Connection, claim_id: str) -> None:
    """Assign a claim to the handler after the one who had the last turn."""
    handlers = [
        r["handler_id"]
        for r in conn.execute("SELECT handler_id FROM handlers ORDER BY handler_id")
    ]
    last = conn.execute("SELECT handler_id FROM turn").fetchone()
    following = [h for h in handlers if last is None or h > last["handler_id"]]
    handler_id = (following or handlers)[0]
    conn.execute("INSERT OR REPLACE INTO turn VALUES (1, ?)", (handler_id,))
    assign(conn, claim_id, handler_id, SYSTEM)
