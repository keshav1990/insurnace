"""The team's work on a claim: notes, history, files, assignment and referrals."""

import sqlite3

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import FileResponse

from backend import db
from backend.claims import (
    AGENT,
    CUSTOMER,
    SYSTEM,
    approval_limit,
    assign,
    claim_row,
    conflict,
    declined,
    email_customer,
    handler_record,
    load_claim,
    log,
    pay,
    set_state,
    verdict_line,
)
from backend.models import (
    AssignmentIn,
    Claim,
    Email,
    FileInfo,
    HandlerDecisionIn,
    HistoryLine,
    Note,
    NoteIn,
)

router = APIRouter(prefix="/api")

ACTOR_NAMES = {CUSTOMER: "Customer", AGENT: "UnderCover Agent", SYSTEM: "UnderCover"}


def notes(conn: sqlite3.Connection, claim_id: str) -> list[Note]:
    """Return a claim's notes, oldest first."""
    rows = conn.execute(
        "SELECT n.*, json_extract(h.record, '$.name') AS name FROM notes n"
        " LEFT JOIN handlers h USING (handler_id) WHERE claim_id = ?"
        " ORDER BY note_id",
        (claim_id,),
    ).fetchall()
    return [
        Note(
            note_id=r["note_id"],
            author=r["author"],
            author_name=r["name"] or "Customer",
            for_customer=bool(r["for_customer"]),
            text=r["text"],
            created_at=r["created_at"],
        )
        for r in rows
    ]


@router.get("/claims/{claim_id}/notes", operation_id="list_notes")
def list_notes(claim_id: str) -> list[Note]:
    """List the notes on a claim, internal and for the customer, oldest first."""
    with db.transaction() as conn:
        claim_row(conn, claim_id)
        return notes(conn, claim_id)


@router.post("/claims/{claim_id}/notes", operation_id="add_note", status_code=201)
def add_note(claim_id: str, note: NoteIn) -> list[Note]:
    """Add a handler's note to a claim; a note for the customer is emailed to them."""
    with db.transaction() as conn:
        claim_row(conn, claim_id)
        handler_record(conn, note.handler_id)
        conn.execute(
            "INSERT INTO notes (claim_id, author, handler_id, for_customer, text,"
            " created_at) VALUES (?, 'handler', ?, ?, ?, ?)",
            (claim_id, note.handler_id, note.for_customer, note.text, db.now()),
        )
        if note.for_customer:
            log(conn, claim_id, note.handler_id, "Wrote a note to the customer")
            email_customer(
                conn,
                claim_id,
                f"A note about your claim {claim_id}",
                f"We've written you a note about your claim {claim_id}:\n\n"
                f"{note.text}\n\nYou can reply on your claim's page.",
            )
        else:
            log(conn, claim_id, note.handler_id, "Wrote an internal note")
        return notes(conn, claim_id)


@router.get("/claims/{claim_id}/history", operation_id="list_history")
def list_history(claim_id: str) -> list[HistoryLine]:
    """List everything that has happened to a claim, oldest first."""
    with db.transaction() as conn:
        claim_row(conn, claim_id)
        rows = conn.execute(
            "SELECT e.event_id, e.actor, e.text, e.created_at,"
            " json_extract(h.record, '$.name') AS name FROM history e"
            " LEFT JOIN handlers h ON h.handler_id = e.actor"
            " WHERE e.claim_id = ? ORDER BY e.event_id",
            (claim_id,),
        ).fetchall()
    return [
        HistoryLine(
            event_id=r["event_id"],
            actor=r["actor"],
            actor_name=r["name"] or ACTOR_NAMES[r["actor"]],
            text=r["text"],
            created_at=r["created_at"],
        )
        for r in rows
    ]


@router.get("/claims/{claim_id}/files", operation_id="list_files")
def list_files(claim_id: str) -> list[FileInfo]:
    """List the files a customer uploaded to a claim."""
    with db.transaction() as conn:
        claim_row(conn, claim_id)
        rows = conn.execute(
            "SELECT * FROM files WHERE claim_id = ? ORDER BY rowid", (claim_id,)
        ).fetchall()
    return [FileInfo.model_validate(dict(r)) for r in rows]


@router.get(
    "/claims/{claim_id}/files/{file_id}",
    operation_id="download_file",
    response_class=FileResponse,
)
def download_file(claim_id: str, file_id: str) -> FileResponse:
    """Open a file a customer uploaded to a claim."""
    with db.transaction() as conn:
        row = conn.execute(
            "SELECT * FROM files WHERE claim_id = ? AND file_id = ?",
            (claim_id, file_id),
        ).fetchone()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"No file {file_id}")
    return FileResponse(
        db.uploads() / row["stored_as"],
        media_type=row["content_type"],
        filename=row["name"],
        content_disposition_type="inline",
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.post("/claims/{claim_id}/assignment", operation_id="assign_claim")
def assign_claim(claim_id: str, body: AssignmentIn) -> Claim:
    """Reassign a claim to a handler."""
    with db.transaction() as conn:
        claim_row(conn, claim_id)
        handler_record(conn, body.by_handler_id)
        assign(conn, claim_id, body.handler_id, body.by_handler_id)
        return load_claim(conn, claim_id)


@router.post(
    "/claims/{claim_id}/handler-decision", operation_id="decide_referred_claim"
)
def decide_referred_claim(claim_id: str, body: HandlerDecisionIn) -> Claim:
    """Approve or decline a claim the agent referred, as a handler."""
    payout = round(body.payout, 2)
    approve = body.decision == "approve"
    if approve != (payout > 0):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "An approval needs a payout above 0, and a decline a payout of 0",
        )
    with db.transaction() as conn:
        decision = load_claim(conn, claim_id).decision
        if decision is None or decision.decision != "refer":
            raise conflict(
                f"Claim {claim_id} isn't referred, so it can't be decided here"
            )
        handler = handler_record(conn, body.handler_id)
        conn.execute(
            "INSERT OR REPLACE INTO decisions VALUES (?, ?, ?, ?, ?, ?)",
            (
                claim_id,
                body.decision,
                payout,
                body.reasons,
                body.policy_section,
                db.now(),
            ),
        )
        log(conn, claim_id, handler.handler_id, verdict_line(body.decision, payout))
        if not approve:
            declined(conn, claim_id)
        elif payout > approval_limit(conn):
            set_state(conn, claim_id, "waiting_for_sign_off")
        else:
            pay(conn, claim_id, payout, handler.handler_id)
        return load_claim(conn, claim_id)


@router.get("/outbox", operation_id="list_emails")
def list_emails() -> list[Email]:
    """List the emails we've sent customers, newest first."""
    with db.transaction() as conn:
        rows = conn.execute("SELECT * FROM outbox ORDER BY email_id DESC").fetchall()
    return [Email.model_validate(dict(r)) for r in rows]
