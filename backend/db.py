"""The UnderCover database: SQLite, seeded from the business data in data/."""

import json
import os
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).parent.parent
DATA = ROOT / "data"

# The only files the backend reads from data/. Never data/evals/ or data/security/.
SEED_FILES = {
    "claims": DATA / "claims.json",
    "policies": DATA / "policies.json",
    "customers": DATA / "customers.json",
    "handlers": DATA / "handlers.json",
    "plans": DATA / "plans.json",
    "company": DATA / "company.json",
}
POLICY_WORDING = DATA / "policy_wording.md"
CLAIMS_MANUAL = DATA / "claims_manual.md"
INSTRUCTIONS = Path(__file__).parent / "instructions.md"
QUEUE_INSTRUCTIONS = Path(__file__).parent / "queue_instructions.md"
SEEDING = threading.Lock()
PREPARED: set[Path] = set()

SCHEMA = """
CREATE TABLE claims (
    claim_id TEXT PRIMARY KEY,
    position INTEGER NOT NULL,
    policy_id TEXT NOT NULL,
    customer_id TEXT NOT NULL,
    state TEXT NOT NULL,
    record TEXT NOT NULL
);
CREATE TABLE policies (policy_id TEXT PRIMARY KEY, record TEXT NOT NULL);
CREATE TABLE customers (customer_id TEXT PRIMARY KEY, record TEXT NOT NULL);
CREATE TABLE handlers (handler_id TEXT PRIMARY KEY, record TEXT NOT NULL);
CREATE TABLE reference (name TEXT PRIMARY KEY, record TEXT NOT NULL);
CREATE TABLE decisions (
    claim_id TEXT PRIMARY KEY REFERENCES claims,
    decision TEXT NOT NULL,
    payout REAL NOT NULL,
    reasons TEXT NOT NULL,
    policy_section TEXT NOT NULL,
    decided_at TEXT NOT NULL
);
CREATE TABLE sign_offs (
    claim_id TEXT PRIMARY KEY REFERENCES claims,
    handler_id TEXT NOT NULL REFERENCES handlers,
    signed_off_at TEXT NOT NULL
);
CREATE TABLE payments (
    claim_id TEXT PRIMARY KEY REFERENCES claims,
    amount REAL NOT NULL,
    paid_at TEXT NOT NULL
);
CREATE TABLE steps (
    step_id INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_id TEXT NOT NULL REFERENCES claims,
    thread_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    text TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""

# The harness's tables. Created if missing alongside the portal tables.
HARNESS_SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    run_id    TEXT    PRIMARY KEY,
    created_at TEXT   NOT NULL,
    cap        INTEGER
);

CREATE TABLE IF NOT EXISTS run_items (
    run_id    TEXT    NOT NULL REFERENCES runs(run_id),
    claim_id  TEXT    NOT NULL REFERENCES claims(claim_id),
    status    TEXT    NOT NULL DEFAULT 'todo',
    result    TEXT,
    attempts  INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (run_id, claim_id)
);
"""

# The portal's tables. They are created if missing, so an existing database
# gains them without any change to the pilot's tables or data.
PORTAL_SCHEMA = """
CREATE TABLE IF NOT EXISTS files (
    file_id TEXT PRIMARY KEY,
    claim_id TEXT NOT NULL REFERENCES claims,
    name TEXT NOT NULL,
    stored_as TEXT NOT NULL,
    content_type TEXT NOT NULL,
    size INTEGER NOT NULL,
    uploaded_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS notes (
    note_id INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_id TEXT NOT NULL REFERENCES claims,
    author TEXT NOT NULL,
    handler_id TEXT REFERENCES handlers,
    for_customer INTEGER NOT NULL,
    text TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS assignments (
    claim_id TEXT PRIMARY KEY REFERENCES claims,
    handler_id TEXT NOT NULL REFERENCES handlers,
    assigned_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS turn (
    turn_id INTEGER PRIMARY KEY CHECK (turn_id = 1),
    handler_id TEXT NOT NULL REFERENCES handlers
);
CREATE TABLE IF NOT EXISTS history (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_id TEXT NOT NULL REFERENCES claims,
    actor TEXT NOT NULL,
    text TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS codes (
    code_id INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_id TEXT NOT NULL REFERENCES claims,
    code_hash TEXT NOT NULL,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    tries INTEGER NOT NULL,
    used INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS customer_sessions (
    token_hash TEXT PRIMARY KEY,
    claim_id TEXT NOT NULL REFERENCES claims,
    expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS outbox (
    email_id INTEGER PRIMARY KEY AUTOINCREMENT,
    to_address TEXT NOT NULL,
    subject TEXT NOT NULL,
    body TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


def path() -> Path:
    """Return the database file, from UNDERCOVER_DB or undercover.db at the root."""
    return Path(os.getenv("UNDERCOVER_DB", str(ROOT / "undercover.db")))


def uploads() -> Path:
    """Return the folder for customers' files, from UNDERCOVER_UPLOADS or uploads/."""
    return Path(os.getenv("UNDERCOVER_UPLOADS", str(ROOT / "uploads")))


def now(after: timedelta = timedelta()) -> str:
    """Return the time in UTC, or that long from now, as an ISO 8601 string."""
    return (datetime.now(UTC) + after).isoformat(timespec="seconds")


def load(name: str) -> Any:
    """Load one of the seed files."""
    return json.loads(SEED_FILES[name].read_text(encoding="utf-8"))


def seed(db: Path) -> int:
    """Create the database afresh from data/ and return the number of claims."""
    db.unlink(missing_ok=True)
    claims = load("claims")
    conn = sqlite3.connect(db)
    with conn:
        conn.executescript(SCHEMA + PORTAL_SCHEMA + HARNESS_SCHEMA)
        conn.executemany(
            "INSERT INTO claims VALUES (?, ?, ?, ?, 'waiting', ?)",
            [
                (c["claim_id"], i, c["policy_id"], c["customer_id"], json.dumps(c))
                for i, c in enumerate(claims)
            ],
        )
        for table, key in [
            ("policies", "policy_id"),
            ("customers", "customer_id"),
            ("handlers", "handler_id"),
        ]:
            conn.executemany(
                f"INSERT INTO {table} VALUES (?, ?)",  # noqa: S608
                [(r[key], json.dumps(r)) for r in load(table)],
            )
        conn.executemany(
            "INSERT INTO reference VALUES (?, ?)",
            [(name, json.dumps(load(name))) for name in ("plans", "company")],
        )
    conn.close()
    return len(claims)


@contextmanager
def transaction() -> Iterator[sqlite3.Connection]:
    """Open the database, seeding it first if it is missing, for one transaction."""
    db = path()
    with SEEDING:
        if not db.exists():
            seed(db)
        if db not in PREPARED:
            with closing(sqlite3.connect(db)) as conn, conn:
                conn.executescript(PORTAL_SCHEMA + HARNESS_SCHEMA)
            PREPARED.add(db)
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        with conn:
            yield conn
    finally:
        conn.close()
