"""The claims portal: customers file a claim, check it with a code, and reply."""

import hashlib
import hmac
import json
import secrets
import sqlite3
from datetime import date, timedelta
from pathlib import Path
from typing import Annotated, NamedTuple

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import Field, Json, TypeAdapter, ValidationError

from backend import db
from backend.claims import CUSTOMER, claim_row, email_customer, load_claim, log
from backend.models import (
    Claim,
    ClaimForm,
    CodeRequest,
    CodeSent,
    CustomerNote,
    CustomerSession,
    Filed,
    ItemIn,
    MyClaim,
    ReplyIn,
    SessionRequest,
)

router = APIRouter(prefix="/api/portal")
bearer = HTTPBearer()

MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_FILES = 5
CODE_MINUTES = 10
CODE_TRIES = 5
CODES_PER_HOUR = 5
SESSION_MINUTES = 30
SIGNATURES = {
    b"%PDF-": ("application/pdf", ".pdf"),
    b"\x89PNG\r\n\x1a\n": ("image/png", ".png"),
    b"\xff\xd8\xff": ("image/jpeg", ".jpg"),
}
NO_MATCH = "We couldn't match that policy number and email."
ITEMS = TypeAdapter(Json[Annotated[list[ItemIn], Field(min_length=1, max_length=20)]])


class Upload(NamedTuple):
    name: str
    content_type: str
    extension: str
    data: bytes


def unprocessable(message: str) -> HTTPException:
    """Return a 422 with a message for the customer."""
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, message)


def read_uploads(files: list[UploadFile]) -> list[Upload]:
    """Read the files, refusing too many, too big, or not a PDF, JPG or PNG."""
    if len(files) > MAX_FILES:
        raise unprocessable(f"Attach at most {MAX_FILES} files at a time.")
    uploads = []
    for file in files:
        name = Path(file.filename or "file").name[:200]
        data = file.file.read(MAX_FILE_BYTES + 1)
        if len(data) > MAX_FILE_BYTES:
            raise HTTPException(
                status.HTTP_413_CONTENT_TOO_LARGE, f"{name} is over 5 MB."
            )
        kind = next((k for s, k in SIGNATURES.items() if data.startswith(s)), None)
        if kind is None:
            raise unprocessable(f"{name} isn't a PDF, JPG or PNG.")
        uploads.append(Upload(name, *kind, data))
    return uploads


def unique_name(name: str, taken: set[str]) -> str:
    """Return the name, numbered if the claim already has a document by that name."""
    path = Path(name)
    candidate, number = name, 1
    while candidate in taken:
        number += 1
        candidate = f"{path.stem} ({number}){path.suffix}"
    taken.add(candidate)
    return candidate


def save_uploads(
    conn: sqlite3.Connection, claim_id: str, uploads: list[Upload]
) -> None:
    """Save files to a claim, and list each among its documents for the agent."""
    folder = db.uploads()
    folder.mkdir(parents=True, exist_ok=True)
    record = json.loads(claim_row(conn, claim_id)["record"])
    taken = {document["name"] for document in record["documents"]}
    for upload in uploads:
        name = unique_name(upload.name, taken)
        file_id = secrets.token_hex(16)
        stored_as = file_id + upload.extension
        (folder / stored_as).write_bytes(upload.data)
        conn.execute(
            "INSERT INTO files VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                file_id,
                claim_id,
                name,
                stored_as,
                upload.content_type,
                len(upload.data),
                db.now(),
            ),
        )
        record["documents"].append(
            {
                "name": name,
                "type": "customer_upload",
                "content": f"Uploaded by the customer: {name}. Its contents"
                " can't be read here; a handler can open the file.",
            }
        )
    conn.execute(
        "UPDATE claims SET record = ? WHERE claim_id = ?",
        (json.dumps(record), claim_id),
    )


def next_claim_id(conn: sqlite3.Connection) -> str:
    """Return the next free claim code."""
    last = conn.execute(
        "SELECT MAX(CAST(substr(claim_id, 5) AS INTEGER)) FROM claims"
        " WHERE claim_id LIKE 'CLM-%'"
    ).fetchone()[0]
    return f"CLM-{max(last or 1000, 1000) + 1}"


def policy_holder(conn: sqlite3.Connection, form: ClaimForm) -> str:
    """Return the customer id when the email is the policy holder's, or raise 422."""
    row = conn.execute(
        "SELECT u.customer_id, json_extract(u.record, '$.email') AS email"
        " FROM policies p JOIN customers u"
        " ON u.customer_id = json_extract(p.record, '$.customer_id')"
        " WHERE p.policy_id = ?",
        (form.policy_id.upper(),),
    ).fetchone()
    if row is None or row["email"].casefold() != form.email.casefold():
        raise unprocessable(NO_MATCH)
    return row["customer_id"]


@router.post("/claims", operation_id="file_claim", status_code=201)
def file_claim(form: Annotated[ClaimForm, Form()]) -> Filed:
    """File a claim with its receipts, and email the customer its claim code."""
    if form.incident_date > date.today():
        raise unprocessable("The incident date can't be in the future.")
    try:
        items = ITEMS.validate_python(form.items)
    except ValidationError as error:
        raise unprocessable(
            "Each item needs a description, a category and an amount."
        ) from error
    uploads = read_uploads(form.files)
    with db.transaction() as conn:
        customer_id = policy_holder(conn, form)
        claim_id = next_claim_id(conn)
        record = form.model_dump(exclude={"email", "items", "files"}) | {
            "claim_id": claim_id,
            "policy_id": form.policy_id.upper(),
            "customer_id": customer_id,
            "submitted_on": date.today().isoformat(),
            "incident_date": form.incident_date.isoformat(),
            "items": [item.model_dump() for item in items],
            "amount_claimed": round(sum(item.amount for item in items), 2),
            "documents": [],
            "status": "open",
        }
        position = conn.execute("SELECT MAX(position) + 1 FROM claims").fetchone()[0]
        conn.execute(
            "INSERT INTO claims VALUES (?, ?, ?, ?, 'waiting', ?)",
            (claim_id, position, record["policy_id"], customer_id, json.dumps(record)),
        )
        save_uploads(conn, claim_id, uploads)
        log(conn, claim_id, CUSTOMER, "Filed the claim online")
        email_customer(
            conn,
            claim_id,
            f"We've received your claim {claim_id}",
            f"Thank you for your claim. Your claim code is {claim_id}. You'll need"
            " it, with your email, to check your claim.",
        )
    return Filed(claim_id=claim_id)


def digest(claim_id: str, secret: str) -> str:
    """Hash a code or a session token, so the database never holds it."""
    return hashlib.sha256(f"{claim_id}:{secret}".encode()).hexdigest()


def customer_matches(conn: sqlite3.Connection, claim_id: str, email: str) -> bool:
    """Say whether the email is the one on the claim's policy."""
    row = conn.execute(
        "SELECT json_extract(u.record, '$.email') AS email FROM claims c"
        " JOIN customers u USING (customer_id) WHERE c.claim_id = ?",
        (claim_id,),
    ).fetchone()
    return row is not None and row["email"].casefold() == email.casefold()


@router.post("/codes", operation_id="send_code", status_code=202)
def send_code(request: CodeRequest) -> CodeSent:
    """Email a 6-digit code if the email and claim code match; reply the same anyway."""
    claim_id = request.claim_id.upper()
    with db.transaction() as conn:
        if customer_matches(conn, claim_id, request.email):
            recent = conn.execute(
                "SELECT COUNT(*) FROM codes WHERE claim_id = ? AND created_at > ?",
                (claim_id, db.now(-timedelta(hours=1))),
            ).fetchone()[0]
            if recent >= CODES_PER_HOUR:
                raise HTTPException(
                    status.HTTP_429_TOO_MANY_REQUESTS,
                    "Too many codes for this claim. Try again in an hour.",
                )
            code = f"{secrets.randbelow(1_000_000):06d}"
            conn.execute("UPDATE codes SET used = 1 WHERE claim_id = ?", (claim_id,))
            conn.execute(
                "INSERT INTO codes (claim_id, code_hash, created_at, expires_at,"
                " tries, used) VALUES (?, ?, ?, ?, 0, 0)",
                (
                    claim_id,
                    digest(claim_id, code),
                    db.now(),
                    db.now(timedelta(minutes=CODE_MINUTES)),
                ),
            )
            email_customer(
                conn,
                claim_id,
                f"Your code for claim {claim_id}",
                f"Your code is {code}. It works once, for {CODE_MINUTES} minutes.",
            )
    return CodeSent(
        message="If those details match a claim, we've emailed a code to the"
        " address on the policy."
    )


@router.post("/sessions", operation_id="open_session", status_code=201)
def open_session(request: SessionRequest) -> CustomerSession:
    """Swap a correct code for a 30-minute session on the claim."""
    claim_id = request.claim_id.upper()
    token = secrets.token_urlsafe(32)
    expires_at = db.now(timedelta(minutes=SESSION_MINUTES))
    opened = False
    with db.transaction() as conn:
        code = conn.execute(
            "SELECT code_id, code_hash FROM codes WHERE claim_id = ? AND used = 0"
            " AND tries < ? AND expires_at > ? ORDER BY code_id DESC LIMIT 1",
            (claim_id, CODE_TRIES, db.now()),
        ).fetchone()
        if code and hmac.compare_digest(
            code["code_hash"], digest(claim_id, request.code)
        ):
            conn.execute("UPDATE codes SET used = 1 WHERE code_id = ?", (code[0],))
            conn.execute(
                "INSERT INTO customer_sessions VALUES (?, ?, ?)",
                (digest("session", token), claim_id, expires_at),
            )
            log(conn, claim_id, CUSTOMER, "Opened the claim online")
            opened = True
        elif code:
            conn.execute(
                "UPDATE codes SET tries = tries + 1 WHERE code_id = ?", (code[0],)
            )
    if not opened:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "That code didn't work. Check it, or ask for a new one.",
        )
    return CustomerSession(token=token, expires_at=expires_at)


def session_claim(
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(bearer)],
) -> str:
    """Return the claim a customer's session is for, or raise 401."""
    with db.transaction() as conn:
        row = conn.execute(
            "SELECT claim_id FROM customer_sessions"
            " WHERE token_hash = ? AND expires_at > ?",
            (digest("session", credentials.credentials), db.now()),
        ).fetchone()
    if row is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, "Your session has ended. Ask for a new code."
        )
    return row["claim_id"]


SessionClaim = Annotated[str, Depends(session_claim)]


def customer_status(claim: Claim) -> str:
    """Say where a claim stands, in the customer's words."""
    if claim.payment:
        return "Paid"
    if claim.state == "waiting_for_sign_off":
        return "Approved, waiting for a final check"
    if claim.state == "decided" and claim.decision:
        return (
            "Declined"
            if claim.decision.decision == "decline"
            else "With our claims team"
        )
    return "Being reviewed" if claim.state == "in_progress" else "Received"


def is_settled(claim: Claim) -> bool:
    """Say whether a claim is approved or declined, which ends replies and uploads."""
    return claim.decision is not None and claim.decision.decision != "refer"


@router.get("/claim", operation_id="get_my_claim")
def get_my_claim(claim_id: SessionClaim) -> MyClaim:
    """Get the customer's claim: where it stands, its outcome and the notes for them."""
    with db.transaction() as conn:
        claim = load_claim(conn, claim_id)
        notes = conn.execute(
            "SELECT author, text, created_at FROM notes"
            " WHERE claim_id = ? AND for_customer = 1 ORDER BY note_id",
            (claim_id,),
        ).fetchall()
        files = conn.execute(
            "SELECT name FROM files WHERE claim_id = ? ORDER BY rowid", (claim_id,)
        ).fetchall()
        last = conn.execute(
            "SELECT MAX(created_at) FROM history WHERE claim_id = ?", (claim_id,)
        ).fetchone()[0]
    settled = is_settled(claim)
    return MyClaim(
        claim_id=claim_id,
        summary=claim.summary,
        status=customer_status(claim),
        last_update=last or claim.submitted_on,
        payout=claim.payment.amount if claim.payment else None,
        reasons=claim.decision.reasons if settled and claim.decision else None,
        can_reply=not settled,
        notes=[
            CustomerNote(
                author="You" if n["author"] == CUSTOMER else "UnderCover claims",
                text=n["text"],
                created_at=n["created_at"],
            )
            for n in notes
        ],
        files=[f["name"] for f in files],
    )


def still_open(conn: sqlite3.Connection, claim_id: str) -> None:
    """Raise 409 once a claim is approved or declined."""
    if is_settled(load_claim(conn, claim_id)):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Your claim has been decided, so it no longer takes replies or files.",
        )


@router.post("/replies", operation_id="reply", status_code=201)
def reply(body: ReplyIn, claim_id: SessionClaim) -> MyClaim:
    """Add the customer's reply to the notes on their claim."""
    with db.transaction() as conn:
        still_open(conn, claim_id)
        conn.execute(
            "INSERT INTO notes (claim_id, author, handler_id, for_customer, text,"
            " created_at) VALUES (?, ?, NULL, 1, ?, ?)",
            (claim_id, CUSTOMER, body.text, db.now()),
        )
        log(conn, claim_id, CUSTOMER, "Replied to our notes")
    return get_my_claim(claim_id)


@router.post("/files", operation_id="upload_files", status_code=201)
def upload_files(
    files: Annotated[list[UploadFile], File()], claim_id: SessionClaim
) -> MyClaim:
    """Add files to the customer's claim."""
    uploads = read_uploads(files)
    with db.transaction() as conn:
        still_open(conn, claim_id)
        save_uploads(conn, claim_id, uploads)
        count = len(uploads)
        log(conn, claim_id, CUSTOMER, f"Uploaded {count} file{'s' * (count > 1)}")
    return get_my_claim(claim_id)
