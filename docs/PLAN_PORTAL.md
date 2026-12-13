# Plan: the claims portal, build 1 (customers)

This plan builds the customer half of the claims portal in `docs/PORTAL.md`:

- a public form where a customer files a claim with their receipts, and gets a claim code by email
- a status page, protected by the email, the claim code and a 6-digit code sent by email, where the customer sees where their claim stands and adds documents when asked
- the claim history (an audit log), a private file store, rate limits and a mailer underneath them
- on the staff dashboard: each claim's customer files and history, and an outbox of the emails sent

The staff half (sign-in, the five roles, teams, round-robin assignment, the staff workflow, notes, notifications, reports and admin) is build 2. It gets its own plan, `docs/PLAN_PORTAL_STAFF.md`, once this build is in.

The work is on the branch `claims-portal`, so the course branches stay as they are. It adds one dependency, `python-multipart`, for file uploads. It is already installed (Gradio needs it), and this build adds it to `pyproject.toml` by name.

## Where this departs from the brief

The brief was written for a generic app. The student agreed these changes on 2026-12-13, so the portal fits UnderCover as it stands:

1. **One claims system.** A portal claim is a row in the existing `claims` table, in the same shape as the seeded claims. It joins the end of the queue as `waiting`, and the dashboard and the UnderCover Agent handle it like any other claim. There is no second `claims` table and no second set of statuses: the customer sees a status worked out from the claim's state and decision (decision 11).
2. **Claim codes** continue UnderCover's own series from CLM-5001 (CLM-5001, CLM-5002 and so on), not the brief's CLM-2026-00123. Starting at 5001 keeps clear of the ids UnderCover already uses: the queue's CLM-1001 to CLM-1025, the security claim CLM-1901 and the customers' earlier claims.
3. **The form asks for what the agent needs.** It asks for the policy number and the email on that policy, not a name, phone, policy expiry date and renewal date. UnderCover policies cover a single trip and have no expiry or renewal date, and the customer's name and phone are already on file. The brief's "reason" becomes the claim type (the seven types in `data/claims.json`). Its "message" becomes a one-line summary and the full story. The form adds the incident date, where it happened, and the items claimed with their amounts, which the agent needs to work out a payout. The backend checks that the policy and email belong to the same customer.
4. **At least one receipt is required.** UnderCover's wording asks for documents with every claim, and it keeps the API's rule of no optional inputs.
5. **"Info Requested" is a referral.** The agent refers a claim when a document is missing or a person needs to judge it. The customer sees "More information needed" and can upload more documents.
6. **No assignment in this build.** Step 6's round robin needs the staff users of build 2.
7. **Tables.** This build adds `claim_files`, `claim_history` and `claim_access_codes` from the brief. It also adds `customer_sessions`, which holds the 30-minute customer session, and `outbox`, for the mailer. The brief's `users`, `claim_notes`, `notifications` and `assignment_state` belong to build 2. Primary keys follow the existing naming (`file_id`, `history_id`), not `id`.
8. **Staff file downloads are open, like the rest of the dashboard.** `docs/SPEC.md` has no sign-in: everyone who uses the screens sees everything, and the API already serves customers' addresses and stories without a check. This build serves receipts to the dashboard the same way. Build 2 puts the downloads and the outbox behind sign-in and permission checks. Until then, run the app only on your own machine.

## Design decisions

**1. Migrations.** `backend/migrations.py` holds a numbered list of migrations, and SQLite's `PRAGMA user_version` records the last one applied. `db.transaction()` applies any pending migrations the first time a process opens a database. `db.seed()` applies them after the pilot's schema. Migrations only add tables: they never alter or drop the pilot's tables or rows. `uv run -m backend.migrate` applies them to the current database and prints "Database at version 1".

**2. The claim history** is the audit log. `history.log()` writes one row: the claim, the action, the old and new values, the staff member (null for the customer, the agent or the system) and the IP address for customer actions. The actions are `created`, `state_changed`, `decision_recorded`, `paid`, `signed_off`, `code_sent`, `lookup_failed`, `code_failed`, `access_locked`, `access_granted`, `status_viewed`, `customer_upload` and `file_downloaded`. The pilot's operations log their changes too:

- `set_state()` logs `state_changed` whenever a state actually changes
- `record_decision` logs `decision_recorded` with the new value set to, for example, "approve 420.00"
- `pay()` logs `paid`
- `sign_off` logs `signed_off` with the handler's id

Their responses don't change.

**3. Filing a claim is one request**, multipart, with a `details` field (the form as JSON) and the `files`. The transaction starts with `BEGIN IMMEDIATE`, so two claims filed at the same moment take turns and never get the same claim code or queue position. The claim code is one more than the highest in the table, but at least CLM-5001. The queue position is one more than the last.

**4. Files.** A file is accepted only if both its extension and its first bytes say PDF, JPG or PNG. Each file is at most 5 MB, and a request carries at most 10 files. Files go in a private folder next to the database (`undercover-uploads/` beside `undercover.db`), under a random name. The original name is kept only in the database, with any folder part removed and cut to 120 characters. Nothing serves that folder directly. `uv run -m backend.seed` empties it along with the database, and `*-uploads/` is git-ignored. The agent reads documents as text, so each file is also added to the claim's `documents`:

```json
{
  "name": "receipt.pdf",
  "type": "customer_upload",
  "content": "Uploaded by the customer as a PDF. A handler can open it from the dashboard; its contents are not available as text."
}
```

**5. Spam protection and rate limits.** The form has a hidden `website` field that people never see. If it is filled in, the backend rejects the claim with 422. Rate limits live in memory in `backend/limits.py`, as a sliding window for each key, and reset when the backend restarts. Over a limit, the backend returns 429 "Too many requests. Try again later.":

| What | Limit |
|---|---|
| Filing a claim | 10 per IP address per hour |
| Asking for a code | 20 per IP address and 5 per email per 15 minutes |
| Entering a code | 20 per IP address per 15 minutes |

The IP address is the connection's address. Behind the Vite proxy that is the proxy itself, which is fine on your own machine. A deployment would have to read the address the proxy forwards.

**6. Verification codes.** A code is 6 digits from Python's `secrets`. It is stored only as an HMAC-SHA256 keyed with `UNDERCOVER_SECRET` from `.env`. A plain hash of a 6-digit code could be reversed by trying all million codes, but an HMAC can't be reversed without the key. When the setting is missing, the backend makes a random key at startup, so codes and sessions end when the backend restarts. Each code:

- expires 10 minutes after it is sent and works once
- is cancelled when a newer code is sent for the same claim
- allows 5 wrong tries. After the fifth, the code is cancelled and the claim's status page is locked for 15 minutes (`locked_until`), both for entering a code and for asking for a new one

`db.transaction()` rolls back when an error is raised. The code operations therefore write a failed try, and its history entry, before they leave the transaction, and raise the error after it.

**7. The customer session.** After the right code, the backend sets a random 32-byte token in the cookie `undercover_claim`, with HttpOnly, Secure, `SameSite=Strict`, `Path=/api/portal` and `Max-Age=1800`. The token is stored as a SHA-256 hash in `customer_sessions`, with the claim id and an expiry 30 minutes after sign-in. Using the page doesn't extend that expiry. Chrome and Firefox accept Secure cookies on `http://localhost`, so test the status page in one of those browsers.

**8. CSRF.** The session cookie is `SameSite=Strict`, so another site's page can't send it. The only form that posts with the cookie, the customer's upload, must also carry the header `X-UnderCover-Portal: 1`, which a form on another site can't add. The other portal requests carry no session, so there is nothing for a forged request to use.

**9. General errors.** Asking for a code or entering one with an email and claim code that don't belong together returns 404 "We couldn't find a claim with those details.". It's the same reply whether the claim code doesn't exist or the email is wrong. A wrong email on a real claim is logged as `lookup_failed` on that claim. Filing a claim with a policy number and email that don't match returns 422 "We couldn't match that policy number and email.". Emails and claim codes are trimmed before they are compared, emails are compared in lowercase, and claim codes in uppercase.

**10. Email.** `mail.send()` puts the message in the `outbox` table when `SMTP_HOST` is not set. The dashboard shows the outbox at `#/outbox`, and that's how you read codes while developing. When `SMTP_HOST` is set, the message goes out through SMTP with STARTTLS (`SMTP_PORT`, default 587, `SMTP_USERNAME`, `SMTP_PASSWORD`, `MAIL_FROM`), and nothing goes in the outbox. The backend now loads `.env` with python-dotenv, as the agent does. Links in emails start with `PORTAL_URL`, which defaults to `http://localhost:5173`. Pytest and Playwright set `SMTP_HOST` to empty, so tests never send real email. This build sends two emails:

- **Claim received:** "We have your claim CLM-5001. Check its status at http://localhost:5173/#/claim-status?code=CLM-5001"
- **Your code:** "Your UnderCover code is 123456. It expires in 10 minutes."

**11. What the customer sees.** The status is worked out from the claim:

| The claim | Status (label) | Can upload |
|---|---|---|
| `waiting` | `received` (Received) | No |
| `in_progress` | `being_reviewed` (Being reviewed) | No |
| `waiting_for_sign_off` | `approved` (Approved), with the payout and "Your payment is waiting for a final check." | No |
| `decided`, approved and paid | `paid` (Paid), with the amount | No |
| `decided`, declined | `declined` (Declined) | No |
| `decided`, referred | `more_information_needed` (More information needed) | Yes |

"Last updated" is the time of the claim's latest history entry, or its submitted date if it has none. The page also lists the files the customer has uploaded. It never shows the agent's reasons or steps, the policy section, handler names, the customer's details or any other claim.

**12. The customer pages** live in the dashboard app with a header of their own: the UnderCover name and "Travel insurance claims", with no staff navigation and no backend health. They are at `#/file-a-claim` and `#/claim-status`, and `#/claim-status?code=CLM-5001` fills in the claim code only. The brief's `/claims` is already taken by the staff claim page, `#/claims/CLM-1001`. The submit and upload buttons are disabled while a request is in flight, so a double click files one claim, not two.

**13. Time.** Every time in this build comes from `db.now()`, and `db.minutes_from_now(n)` builds on it. Tests move the clock by patching `db.now`.

**14. End-to-end tests.** The portal tests add claims to the queue that the pilot's tests count, so Playwright runs with `workers: 1`. The pilot's queue test now counts the 25 seeded claims, CLM-1001 to CLM-1025, rather than every claim link. Its intent is the same.

## The API

The new operations follow the pilot's rules: an `operation_id`, a one-line docstring, Pydantic models and no optional inputs.

| Method and path | `operation_id` | Used by |
|---|---|---|
| `POST /api/portal/claims` | `submit_portal_claim` | claim form |
| `POST /api/portal/status/code` | `request_status_code` | status page |
| `POST /api/portal/status/session` | `open_status_session` | status page |
| `GET /api/portal/status` | `get_portal_status` | status page |
| `POST /api/portal/status/files` | `upload_portal_files` | status page |
| `GET /api/claims/{claim_id}/files` | `list_claim_files` | dashboard |
| `GET /api/claims/{claim_id}/files/{file_id}` | `download_claim_file` | dashboard |
| `GET /api/claims/{claim_id}/history` | `list_claim_history` | dashboard |
| `GET /api/outbox` | `list_outbox` | dashboard, e2e |

- `submit_portal_claim` takes multipart `details` and `files` (1 to 10) and returns `{claim_id, status_link}`. `details` is the JSON of `PortalClaimIn`, which the backend validates:
  - `policy_id`: like POL-2001
  - `email`: has one @ and a dot after it, at most 254 characters
  - `claim_type`: one of the seven types
  - `incident_date`: a date no later than today
  - `incident_location`: 2 to 120 characters
  - `summary`: 5 to 150 characters
  - `story`: 20 to 5,000 characters
  - `items`: 1 to 20 items, each with a `description` (2 to 200 characters), a `category` (one of the 13 categories in `data/claims.json`) and an `amount` above 0 and at most $100,000, rounded to cents
  - `website`: empty

  A failure returns 422, and nothing is saved.
- `request_status_code` takes `{email, claim_code}` and returns the text "We sent a 6-digit code to the email on the claim."
- `open_status_session` takes `{email, claim_code, code}`. It returns `PortalStatus` and sets the cookie. A wrong code returns 400 "That code is not right. You have 3 tries left." An expired or used code returns 400 "That code has expired. Ask for a new one."
- `get_portal_status` returns the `PortalStatus` for the session's claim, or 401 "Your session has ended. Look up your claim again."
- `upload_portal_files` needs the session and the `X-UnderCover-Portal` header, and takes multipart `files`. It returns 409 "You can add documents when we ask for more information." unless the status is `more_information_needed`.
- `PortalStatus` has `claim_id`, `status`, `label`, `last_updated`, `payout` (null unless approved or paid) and `can_upload`. It also lists `files`, each with `file_name` and `uploaded_at`.
- `download_claim_file` returns the file as an attachment with its type (`application/pdf`, `image/jpeg` or `image/png`) and `X-Content-Type-Options: nosniff`, and it logs `file_downloaded`.
- `list_claim_history` returns entries oldest first. `list_outbox` returns emails newest first.

## Files

The brief asks for this list before any code.

Backend:

| File | Change |
|---|---|
| `backend/migrations.py` | New. `MIGRATIONS: list[str]` and `migrate(conn) -> int`. Migration 1 creates `claim_files`, `claim_history`, `claim_access_codes`, `customer_sessions` and `outbox`. |
| `backend/migrate.py` | New. The `uv run -m backend.migrate` command. |
| `backend/history.py` | New. `Actor(user_id: str \| None, ip_address: str \| None)` and `log(conn, claim_id, action, change=(None, None), actor=SYSTEM) -> None`. |
| `backend/limits.py` | New. `check(key: str, limit: int, window_seconds: int) -> None`, which raises 429, and `reset() -> None` for tests. |
| `backend/mail.py` | New. `send(conn, to, subject, body) -> None`. |
| `backend/uploads.py` | New. `read_upload(file: UploadFile) -> Upload`, which validates the file and raises 422, and `store(conn, claim_id, upload, uploaded_by) -> ClaimFile`. |
| `backend/access.py` | New. Codes and sessions: `issue_code`, `check_code`, `open_session`, `session_claim`, `locked_until`. |
| `backend/portal.py` | New. An `APIRouter` with the five `/api/portal` operations, and `customer_status(conn, claim_id) -> PortalStatus`. |
| `backend/db.py` | Applies migrations on seed and on first open, adds `uploads_dir()` and `minutes_from_now()`, and the seed empties the uploads folder. |
| `backend/main.py` | Loads `.env` and includes the portal router. Adds the four staff read operations, and history logging in `set_state`, `record_decision`, `pay` and `sign_off`. |
| `backend/models.py` | Adds `PortalClaimIn`, `PortalClaimOut`, `StatusLookupIn`, `StatusCodeIn`, `PortalStatus`, `PortalFile`, `ClaimFile`, `HistoryEntry` and `Email`. |
| `backend/tests/test_migrations.py`, `test_history.py`, `test_portal_claims.py`, `test_portal_status.py`, `test_mail.py` | New tests. |
| `conftest.py` | Also resets the rate limits and clears `SMTP_HOST` for each test. |
| `agent/tests/test_agent.py` | A test that the agent's tools read a portal claim. |

Dashboard and end-to-end tests:

| File | Change |
|---|---|
| `dashboard/src/App.tsx` | Sends the customer pages to `PortalApp`, and adds the Outbox link and route beside Queue and Instructions. |
| `dashboard/src/PortalApp.tsx` | New. The customer header and routes. |
| `dashboard/src/ClaimFormPage.tsx`, `ItemsEditor.tsx`, `portalOptions.ts` | New. The form, the item rows, and the claim types, categories and file limits with their labels. |
| `dashboard/src/ClaimStatusPage.tsx`, `PortalStatusView.tsx` | New. The lookup, the code, and the status with its upload box. |
| `dashboard/src/OutboxPage.tsx`, `ClaimFilesPanel.tsx`, `HistoryPanel.tsx` | New staff views. |
| `dashboard/src/ClaimPage.tsx` | Shows the files panel (only when there are files) and the history panel. |
| `dashboard/src/api.ts`, `types.ts`, `testing.ts`, `styles.css` | `postForm()`, the new types, test fixtures and form styles. |
| `dashboard/src/*.test.tsx` | A test file for each new component. |
| `e2e/portal.spec.ts` | New. |
| `e2e/pilot.spec.ts` | The queue test counts the 25 seeded claims (decision 14). |
| `playwright.config.ts` | `workers: 1`. The backend gets `SMTP_HOST: ""` and `PORTAL_URL: "http://localhost:5174"`. |

Docs and configuration:

| File | Change |
|---|---|
| `pyproject.toml` and `uv.lock` | `uv add python-multipart` |
| `.gitignore` | `*-uploads/` |
| `docs/STATUS.md` | Updated as each phase is finished. |

## Phase 1: Migrations and the claim history

Build `migrations.py`, `migrate.py`, `history.py`, the changes to `db.py`, history logging in the pilot's operations, and `list_claim_history`.

Success criteria:

- [ ] `uv run -m backend.seed` still prints "Seeded 25 claims", and the new database is at version 1 with the five new tables
- [ ] A test builds a database with the pilot's schema only, holding a decision, a sign-off, a payment and steps. Migrating it reaches version 1 with every pilot row unchanged, and migrating again changes nothing.
- [ ] A copy of the current `undercover.db`, in the scratchpad, migrates with `UNDERCOVER_DB=<copy> uv run -m backend.migrate`, which prints "Database at version 1". The copy's counts of claims, decisions, sign-offs, payments and steps are unchanged. The real `undercover.db` is untouched.
- [ ] Starting CLM-1008, approving $1,250.00 and signing off as HND-01 gives a history in this order:
  - `state_changed` (waiting to in_progress)
  - `decision_recorded` ("approve 1250.00")
  - `state_changed` (to waiting_for_sign_off)
  - `signed_off` (HND-01)
  - `paid` (1250.00)
  - `state_changed` (to decided)
- [ ] Starting a claim that is already in progress adds no history entry
- [ ] `GET /api/claims/CLM-9999/history` returns 404
- [ ] Every existing pytest passes unchanged, which shows the pilot's responses haven't changed. The OpenAPI contract test covers the new operation.
- [ ] `npm run check:python` passes, with coverage at or above 80%

## Phase 2: Filing a claim

Build `limits.py`, `mail.py`, `uploads.py`, `submit_portal_claim`, `list_claim_files`, `download_claim_file` and `list_outbox`. Load `.env` in the backend, add `python-multipart`, and update `conftest.py`.

Success criteria:

- [ ] Filing for POL-2001 as " Maya.Patel@Example.com " with a PDF receipt returns CLM-5001 with the status link `http://localhost:5173/#/claim-status?code=CLM-5001`
- [ ] CLM-5001 is last in `GET /api/claims` and `waiting`. Its `amount_claimed` is the total of its items, and the receipt is one of its documents, as a `customer_upload`.
- [ ] Its history has `created`, with the IP address
- [ ] The outbox holds one email to maya.patel@example.com with CLM-5001 and the link
- [ ] `list_claim_files` lists the receipt. On disk it sits in the uploads folder under a random name. The download returns the same bytes with `application/pdf`, an attachment header and `nosniff`, and it logs `file_downloaded`.
- [ ] A file named `../../etc/evil name.pdf` is stored under a random name, listed as `evil name.pdf`, and downloads with a safe header
- [ ] Each of these returns 422, saves no claim and leaves no file on disk:
  - an unknown policy, or an email that doesn't match the policy (both get the same message)
  - no files, or 11 files
  - a file of 5 MB and 1 byte
  - a `.gif`, or a `receipt.pdf` that holds PNG bytes
  - an item of $0
  - an incident date of tomorrow
  - the claim type `alien_abduction`
  - a filled-in `website`
- [ ] Ten claims filed at the same moment from ten threads get CLM-5001 to CLM-5010, each with its own queue position
- [ ] The 11th claim from one IP address within an hour returns 429
- [ ] With `SMTP_HOST` set, `mail.send` hands the message to SMTP (a stub records the host, port, STARTTLS, login and message), and nothing goes in the outbox
- [ ] With a stub model, the agent's `get_claim` tool on CLM-5001 returns the story, the items and the uploaded receipt, and `uv run -m agent` works CLM-5001 after the seeded claims
- [ ] `npm run check:python` passes

## Phase 3: Checking a claim's status

Build `access.py` and the other four portal operations.

Success criteria:

- [ ] The wrong email with CLM-1001's code and an unknown claim code both return 404 "We couldn't find a claim with those details.". The first is logged as `lookup_failed` on CLM-1001.
- [ ] maya.patel@example.com with "clm-1001 " puts a 6-digit code in the outbox and logs `code_sent`. The stored `code_hash` is 64 hex characters, and the code appears nowhere in the database.
- [ ] The right code returns the status "Received" and sets `undercover_claim` with HttpOnly, Secure, `SameSite=Strict`, `Path=/api/portal` and `Max-Age=1800`. It logs `access_granted`.
- [ ] Each of these is refused:
  - the same code a second time
  - a code entered 10 minutes and 1 second after it was sent (with the clock moved)
  - an earlier code, once a new one has been sent
- [ ] Four wrong codes return 400 with 4, 3, 2 and 1 tries left. The fifth returns 429 and logs `access_locked`. While the claim is locked, the right code and a request for a new code both return 429. After 15 minutes, a new code works.
- [ ] A 6th request for a code for the same email within 15 minutes returns 429, and so does a 21st from the same IP address
- [ ] `get_portal_status` returns 401 with no cookie and 401 more than 30 minutes after sign-in. With a session for CLM-1001 it shows only CLM-1001, and each view logs `status_viewed`.
- [ ] A test moves one claim through every row of the status table in decision 11 and checks the status, label, payout and `can_upload` at each step
- [ ] After CLM-1008 is approved, signed off by Dana Whitfield and paid, the status response contains neither the decision's reasons nor "Dana Whitfield"
- [ ] Uploading on a referred claim, with the header, lists the file and logs `customer_upload`. These are refused:
  - an upload without the header (422)
  - an upload on a claim that is not referred (409)
  - an upload with no session (401)
- [ ] `npm run check:python` passes

## Phase 4: The customer pages

Build `PortalApp`, the claim form and its confirmation, and the status page, in the brand's fonts and colors.

Success criteria:

- [ ] Vitest, the form:
  - every field is required
  - it offers the seven claim types and the 13 categories with plain labels
  - item rows can be added and removed, and the total shows as $420.00
  - a 6 MB file and a `.gif` are refused, with a message, before anything is sent
  - it sends `details` and `files`, and the confirmation shows the claim code and the status link
  - the button is disabled while sending
  - a 422 from the server shows its message on the form
- [ ] Vitest, the status page:
  - `#/claim-status?code=CLM-5001` fills in the claim code and leaves the email empty
  - a 404 shows the general message
  - the code step shows the tries left
  - the right code shows the status
- [ ] Vitest, the status view:
  - it shows the claim code, the label, the last updated date and the payout as $1,250.00
  - the upload box appears only when `can_upload` is set, and the upload sends `X-UnderCover-Portal`
  - an open session goes straight to the status, and a 401 shows the lookup
- [ ] Vitest: the customer pages show no staff navigation and no backend health
- [ ] `npm run check:ts` passes, with coverage at or above 80%
- [ ] With `npm run dev`, the Playwright MCP files a claim for POL-2001 as maya.patel@example.com with a PDF receipt and sees the claim code. It then opens the status page with the code from the outbox.
- [ ] Playwright MCP screenshots of the form and the status page, in light and dark mode, show the brand fonts and colors and readable text

## Phase 5: Staff pages and end-to-end tests

Build the files and history panels on the claim page and the outbox page with its link. Then change the Playwright configuration and the pilot's queue test, and write `e2e/portal.spec.ts`.

Success criteria:

- [ ] Vitest:
  - the claim page lists the customer's files with their sizes and download links, and has no files panel when there are none
  - the history panel lists entries oldest first, with plain labels
  - the outbox lists emails newest first
  - the navigation has Queue, Instructions and Outbox
- [ ] e2e: a customer files a claim with two receipts in the browser and sees the claim code. The outbox shows the claim-received email with the link. The claim waits at the end of the queue, and its claim page lists both receipts, which download.
- [ ] e2e: the email's link fills in the claim code and shows nothing of the claim. A wrong email shows the general message. The right email, with the code from the outbox, shows "Received".
- [ ] e2e: a claim referred through the API shows "More information needed" with an upload box. The customer's upload appears on the staff claim page and in its history.
- [ ] e2e: the pilot's tests and the health test still pass
- [ ] `npm run check` passes in full, and `npm run dev` still uses `undercover.db`, now migrated, on port 8000

## Phase 6: A live run and the docs

This is the only phase that calls a model: one claim on `openai/gpt-6-luna` costs a cent or two, and `MODEL_NAME=openrouter/free` costs nothing.

Success criteria:

- [ ] With `npm run dev` running, the Playwright MCP files a claim for a seeded policy and checks its status with the code from the outbox
- [ ] `uv run -m agent CLM-5001` records a decision, and the status page shows the matching customer status. `docs/STATUS.md` records what the agent decided and whether receipts it couldn't read led it to refer.
- [ ] `docs/STATUS.md` covers what's built and the new command `uv run -m backend.migrate`. It also lists the customer pages, the outbox, the settings (`UNDERCOVER_SECRET`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `MAIL_FROM`, `PORTAL_URL`) and the note on Secure cookies.
- [ ] `npm run check` passes in full

## Review focus

These are the cases the brief doesn't spell out that are most likely to trip up a real customer, and the test that pins each one:

1. **An email typed differently from the one on file**, with capitals or spaces: it matches (phases 2 and 3).
2. **A file that isn't what its name says**, or a file name with folders or odd characters: it is refused, or stored safely under a random name (phase 2).
3. **A status page left open past 30 minutes:** the next request gets 401 and the page goes back to the lookup, not an error (phase 4).
4. **A double click on Submit:** it files one claim (phase 4).
5. **A claim filed while `uv run -m agent` is running:** the command works the claims that were waiting when it started, so the new claim waits for the next run. STATUS.md says so.

## Not in this plan

These are left for build 2, in `docs/PLAN_PORTAL_STAFF.md`:

- staff sign-in at `/dashboard/login`, the five roles and their permissions, and the teams
- round-robin assignment and the Unassigned queue
- the staff workflow: Info Requested set by staff, Pending Approval, Remittance Cleared and Closed
- notes, and so the customer-visible notes on the status page
- notifications, manager reports and the admin pages
- emails to the customer when the status changes
- putting staff file downloads and the outbox behind sign-in

Also left out:

- reading what's in a receipt (OCR) so the agent can use it
- HTTPS: the development servers run on `http://localhost`, and HTTPS comes with a deployment
