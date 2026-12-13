# Plan: Claimdesk, the claims SaaS

This plan builds `docs/SAAS.md`. That brief turns the claims pilot into a multi-tenant SaaS for travel insurers, with the claims portal in `docs/PORTAL.md` inside every workspace. UnderCover Travel Insurance is the first workspace.

It is bigger than the pilot, about three times the work, so it has nine phases. Each phase leaves a product that works and can be shown. The work is on the branch `claims-portal`.

New dependencies:

- **Postgres 17, run locally with Docker.** Docker Desktop is installed. Start it before `npm run dev` or `npm run check`.
- **`argon2-cffi`**, for hashing staff passwords.
- **`python-multipart`**, for file uploads. It is already installed, and the build adds it to `pyproject.toml` by name.

Postgres replaces SQLite, so `docs/TECH_STACK.md` is updated in Phase 1.

## Where this departs from `docs/SPEC.md` and `docs/TECH_STACK.md`

The pilot's documents still describe the pilot. On this branch, `docs/SAAS.md` changes them in these ways:

- **Sign-in.** The spec has none. Here staff sign in, and each role sees only its own claims.
- **Messages to customers.** The spec sends none. Here customers get emails, and notes they can reply to.
- **The agent's instructions.** The spec makes them read only. Here admins edit their own workspace's instructions and policy wording, and everyone else reads them.
- **Decisions follow the policy wording,** except where the instructions now override it. The agent compares the incident date with the policy's cover dates and ignores when the claim was filed. UnderCover's wording, though, has a 90-day limit for filing (section 11) and excludes events outside the trip (section 9). The student chose this on 2026-12-13.
- **The database.** The tech stack says SQLite, and this plan moves to Postgres (decision 1). Phase 1 updates `docs/TECH_STACK.md`.

The spec's other rules stand:

- A payout over the limit is never paid before someone signs off. The limit is now a setting for each workspace, and UnderCover's is $1,000.
- No real payments.
- The claims manual is left out.
- The agent never sees `data/evals/`.

## Where this departs from `docs/PORTAL.md`

1. **Roles.** The brief's human "agent" becomes a **handler**, so it isn't confused with the AI agent. Its "collector" becomes a **team lead**. The roles are `intern`, `handler`, `team_lead`, `manager` and `admin`, and a person's team lead is `team_lead_id` (the brief's `collector_id`).
2. **One claims system.** Customers' claims join the pilot's claims, in the pilot's record shape, so the dashboard and the AI agent handle them like any other. The brief's statuses become the states in decision 7.
3. **Claim codes have a prefix for each workspace.** UnderCover keeps CLM (CLM-1001, CLM-1026 and on). A new workspace picks its own prefix at sign-up, such as ACM-1001. So a claim code is unique across the platform, and the pilot's `/api/claims/{claim_id}` paths stay as they are.
4. **The form asks for what the agent needs.** It asks for the policy number and the email on the policy, not a name, phone, policy expiry date and renewal date. It also asks for:
   - the claim type (the brief's "reason")
   - the incident date and where it happened
   - a one-line summary and the story (the brief's "message")
   - the items and their amounts, which the agent uses to work out a payout
   - the receipts, at least one

   The policy's cover dates (decision 13) are on file, so the customer doesn't type them in.
5. **The AI agent works each new claim first**, and people take the claims it refers or that need a sign-off. A workspace that turns the agent off gets the brief's flow: each new claim is assigned when it's filed (decision 8).
6. **Table names** follow the pilot's convention (`file_id`, `note_id`), not `id`. `claim_notes` also holds the customer's replies (decision 10).

## Design decisions

**1. Postgres in Docker.** A SaaS keeps many insurers' data in one database, and Postgres can enforce the wall between them itself (decision 2). Postgres also runs on free hosting tiers, where SQLite needs a paid disk.

- `compose.yaml` runs `postgres:17` on port 5433, so it can't clash with another Postgres. An init script creates a non-superuser role, `claims_app`, and three databases: `claims`, `claims_test` and `claims_e2e`.
- `DATABASE_URL` holds the connection, and defaults to the local `claims` database.
- The backend uses `psycopg` with a connection pool and plain SQL, as the pilot did with `sqlite3`.
- `npm run db` runs `scripts/db.mjs`, which starts the database and waits for it. `npm run dev` and `npm run check:python` run it first. It's a `.mjs` file because `docs/PROCESS.md` asks for scripts that work on Windows.

**2. Every workspace's data is walled off by the database, not just by the code.**

- Every table except `workspaces` has a `workspace_id`, and every one has Row-Level Security turned on and forced.
- One policy per table allows only the rows where `workspace_id = current_setting('app.workspace_id')::uuid`.
- `db.transaction(workspace_id)` runs `SET LOCAL app.workspace_id` before anything else. A query that forgets to filter by workspace still sees only its own workspace's rows. With no workspace set, it sees nothing.
- The app connects as `claims_app`. That role is not a superuser, so it can't bypass the policies.
- A test runs every read operation as a second workspace and gets 404 or an empty list for UnderCover's data.

**3. Migrations** are numbered SQL files in `backend/migrations/`, recorded in a `schema_migrations` table. `uv run -m backend.migrate` applies any that are pending, and the backend applies them at startup.

The pilot's data lives in the SQLite file `undercover.db`, which stays where it is. `uv run -m backend.import_sqlite undercover.db` copies its decisions, sign-offs, payments and steps into the UnderCover workspace, so nothing from the pilot's live run is lost.

**4. Staff sign-in.** Each person signs in at their workspace's page (`#/undercover/sign-in`) with an email and a password. People belong to one workspace, so the same email can sign in to two workspaces as two separate people.

- **Passwords** are hashed with Argon2 and are at least 12 characters.
- **Sessions** are random tokens, stored as SHA-256 hashes in `staff_sessions`. They expire after 8 hours. The cookie `claimdesk_session` is HttpOnly, Secure and `SameSite=Strict`.
- **Failed sign-ins:** five in a row lock the account for 15 minutes, and there are at most 20 tries per IP address per 15 minutes.
- **Forgotten passwords and invitations** both email a one-time link. Its token is stored hashed and lasts 30 minutes for a reset and 7 days for an invitation. Setting a password ends the person's other sessions, and so does deactivating them.
- **Permissions** are read fresh on every request, so a change of role takes effect at once.
- **CSRF:** every request that changes something must carry the header `X-Claimdesk: 1`, which a form on another site can't send.
- **Every response** carries `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY` and `Referrer-Policy: same-origin`.

**5. The AI agent signs in with a service key.** The agent and its worker send `Authorization: Bearer $AGENT_SERVICE_KEY`. The backend finds the workspace from the claim code's prefix and allows only the agent's operations on that claim:

- reading the claim, the policy, the customer, the policy wording and the instructions
- starting the claim, recording steps, and recording a decision and a payment

The pilot's `/api/policy-wording` and `/api/instructions` become per workspace. Staff read them through their session. The agent reads them at `/api/claims/{claim_id}/policy-wording` and `/api/claims/{claim_id}/instructions`, which its tools call instead.

**6. Roles and what they can do.** The server checks every operation, and hiding a button is never the only check.

| Role | Sees | Can do |
|---|---|---|
| Intern | Claims assigned to them | Add notes, request information from the customer |
| Handler | Claims assigned to them | The intern's actions, plus approve or decline, and mark an approval as needing sign-off |
| Team lead | Their team's claims, and approvals waiting for a team lead | The handler's actions, plus sign off or reject approvals, reassign within the team, and close claims |
| Manager | Every claim | The team lead's actions, plus reassign any claim, see reports and set workloads |
| Admin | Everything | The manager's actions, plus people, roles, teams, settings, the agent's instructions, the policy wording, the policy data and the audit log |

A workspace always keeps at least one active admin.

**7. Claim states.** The pilot's `decided` state splits into `paid`, `declined` and `in_review`. A migration in Phase 4 moves existing claims across: paid ones to `paid`, declined ones to `declined`, and referred ones to `in_review` with nobody assigned.

| State | Staff see | Customer sees | Gets there when |
|---|---|---|---|
| `waiting` | New | Received | The claim is filed |
| `in_progress` | AI review | Being reviewed | The agent starts on it |
| `in_review` | In review | Being reviewed | The agent refers it, the agent is off, or the customer answers a request for information |
| `info_requested` | Info requested | More information needed | Someone asks the customer for something, in a note for the customer |
| `waiting_for_sign_off` | Pending approval | Approved, with "Your payment is waiting for a final check." | An approval over the workspace's limit, or one marked as needing sign-off |
| `paid` | Remittance cleared | Paid | An approval at or under the limit is paid, or a team lead signs off |
| `declined` | Declined | Declined | The agent or a person declines it, or a team lead rejects the approval |
| `closed` | Closed | Closed | A team lead or manager closes a paid or declined claim |

The pilot's rules stand:

- A payout over the limit is never paid until someone signs off, whoever asks for it.
- A claim is never paid twice.

Each workspace sets its own limit, and UnderCover's is $1,000. Every change of state is logged in `claim_history`. The customer gets an email whenever the status they see changes.

The colors follow `docs/BRAND.md`'s order, five at most, so related states share a color. The pilot's four states keep the colors they have now.

| Color | States |
|---|---|
| Sea Green | New |
| Marigold | AI review, In review |
| Coral | Info requested, Pending approval |
| Cerulean | Remittance cleared, Declined, Closed |
| Raspberry | Alerts only: the Unassigned queue and the bell's count |

**8. Assignment.** A claim is assigned when it reaches `in_review` with nobody on it. That happens when the agent refers it, or when it's filed in a workspace whose agent is off.

- The next handler is picked in turn, after the one in the workspace's `assignment_state` row. The pick skips handlers who are inactive or already at their `max_open_claims`, which defaults to 20.
- The `assignment_state` row is locked with `SELECT ... FOR UPDATE`, so claims arriving together take turns.
- When every handler is full, the claim stays unassigned in the Unassigned queue, and every manager is notified.
- An approval the agent sends for sign-off goes to every team lead. An approval a handler sends goes to that handler's team lead.
- A handler who is deactivated has their open claims assigned again.
- Every assignment is logged, and so is every reassignment.

**9. The agent worker.** `uv run -m agent --watch` checks `GET /api/agent/queue` every 10 seconds and works each claim in it. The queue holds the waiting claims of every workspace that has the agent on and hasn't reached its daily limit. The daily limit is 25 claims for each workspace, and `AI_DAILY_LIMIT` sets a limit for the whole platform, 100 by default. These limits cap what a public demo can spend.

`npm run dev` doesn't start the worker, because it calls a model. `uv run -m agent` and `uv run -m agent CLM-1001` work as before.

**10. Notes and replies.** `claim_notes` holds each note and records:

- who wrote it: a staff member, or the customer
- whether it is for the customer or internal
- the text, up to 5,000 characters
- the time

A note for the customer sends the customer an email: "There's a new message about your claim CLM-1026," with the status link. The email doesn't contain the message itself. The status page shows the notes meant for the customer and the customer's replies as one conversation, oldest first. Staff names never appear there: the author is shown as "UnderCover claims team".

The customer can reply at any time until the claim is closed, with up to 10 replies an hour. Attachments are allowed only while the claim is `info_requested`. A reply or an upload while the claim is `info_requested` moves it back to `in_review`. Either one notifies whoever is assigned, or the managers when nobody is.

**11. Notifications and email.** `notifications` holds the in-app messages. The bell in the header polls every 10 seconds and shows the unread count. Notifications are sent when:

- a claim is assigned to you
- an approval is waiting for you
- the customer replies or uploads
- the Unassigned queue gets a claim

Email works as in the earlier portal plan:

- with no `SMTP_HOST`, it goes to an outbox that only admins can read, at `#/{slug}/outbox`
- with `SMTP_HOST`, it goes out through SMTP
- links in emails start with `APP_URL`

**12. The customer portal** works as the earlier portal plan described, inside each workspace:

- **Pages:** the form is at `#/{slug}/claim` and the status page at `#/{slug}/claim-status?code=CLM-1026`. The API is under `/api/portal/{slug}/`.
- **Files:** PDF, JPG or PNG, checked by both the extension and the first bytes, up to 5 MB each and 10 at a time. They're stored under random names in a private folder. Phase 9 adds S3-compatible storage for the live site, because free hosts wipe local disks.
- **The status page:** email and claim code first, with the same reply whether the code doesn't exist or the email is wrong. Then a 6-digit code:
  - it's stored as an HMAC keyed with `SECRET_KEY`
  - it lasts 10 minutes and works once
  - a new code cancels the old one
  - five wrong codes lock the claim for 15 minutes
- **The customer's session:** 30 minutes, for that one claim, in a Secure `SameSite=Strict` cookie scoped to `/api/portal/`.
- **Rate limits** are kept in memory:
  - filing: 10 claims per IP address per hour
  - asking for a code: 20 per IP address and 5 per email per 15 minutes
  - entering a code: 20 per IP address per 15 minutes
- **Spam:** a hidden `website` field must stay empty.
- **Last updated** is the claim's latest history entry.

**13. Policies carry their cover dates.** A policy has `cover_starts_on` and `cover_ends_on`, and the agent compares the incident date with them (`backend/instructions.md`). UnderCover's policies, which are per trip, start cover on the purchase date and end it on the return date, as the API already gives them. A workspace that imports its own policies supplies the two dates directly.

**14. Pages.**

| Address | Page |
|---|---|
| `#/` | The landing page: what Claimdesk does, "Start a workspace", "Sign in" and "Try the demo" |
| `#/start` | Sign-up |
| `#/{slug}/sign-in`, `#/{slug}/forgot-password`, `#/{slug}/set-password?token=...` | Signing in and setting a password |
| `#/{slug}/claims` and `#/{slug}/claims/CLM-1001` | The claims list and a claim, for staff |
| `#/{slug}/reports`, `#/{slug}/people`, `#/{slug}/settings`, `#/{slug}/agent`, `#/{slug}/data`, `#/{slug}/audit`, `#/{slug}/outbox` | Reports and admin |
| `#/{slug}/claim` and `#/{slug}/claim-status` | The customer pages, in the workspace's name and accent color |

The hash router stays, so the built dashboard works on any static host without server rules. The platform uses the fonts and colors in `docs/BRAND.md`. Each workspace sets its name and one accent color, which its customer pages use.

**15. Sign-up.** The sign-up form asks for:

- the insurer's name
- a slug: lowercase letters and hyphens, 3 to 30 characters
- a claim prefix: 2 to 5 capital letters
- the admin's name, email and password
- whether to start with sample data

It refuses a slug or prefix that is taken or reserved: `api`, `start`, `admin`, `www` and CLM. Sign-up is limited to 3 per IP address per day.

The sample data is a copy of UnderCover's:

- the plans, the policy wording and the agent's instructions, with the insurer's name in place of UnderCover's
- the policies and customers
- 5 of the queue's claims

**16. Audit.** Everything that happens to a claim goes in `claim_history`, including when staff open a claim or download a file. `audit_log` records:

- sign-ins and failed sign-ins
- password resets
- changes to people, roles, teams and settings
- edits to the instructions and the wording
- imports

Admins read the audit log at `#/{slug}/audit`.

**17. The UnderCover workspace and demo mode.** `uv run -m backend.seed` rebuilds the database. It creates the UnderCover workspace from `data/` and its people:

- Dana Whitfield (team lead), with Marcus Oyelaran and Priya Raman (handlers) in her team, carried over from `data/handlers.json`
- Jordan Lee (intern), in Dana's team
- Sam Okafor (manager)
- Riley Chen (admin)

Their password is `DEMO_PASSWORD`, which defaults to `claimdesk-demo-2026`. With `DEMO_MODE=1`, the landing page lists these sign-ins. Nobody can then change the demo people's passwords or emails or deactivate them.

**18. Time.** Every time comes from `db.now()`, so tests move the clock by patching it.

## The API

Every operation keeps the pilot's rules: an `operation_id`, a one-line docstring, Pydantic models and no optional inputs. "Staff" means a signed-in person whose role allows the operation (decision 6). The pilot's operations not listed here stay as they are, now inside the caller's workspace.

| Area | Operations |
|---|---|
| Platform | `create_workspace` (POST /api/workspaces), `get_workspace` (GET /api/workspaces/{slug}: the public name and accent color) |
| Sign-in | `sign_in` (POST /api/workspaces/{slug}/sessions), `sign_out` (DELETE /api/session), `get_me` (GET /api/me), `request_password_reset`, `set_password` |
| Claims | `list_claims`, with role filtering, search, and filters for state, dates, assignee and team. `get_claim`, `record_claim_view`, `list_claim_files`, `download_claim_file`, `list_claim_history` |
| Workflow | `request_info` {note}, `decide_claim` {decision, payout, reasons, needs_sign_off}, `sign_off`, `reject_approval` {reason}, `reassign_claim` {user_id}, `close_claim` |
| Notes | `list_notes`, `add_note` {text, for_customer} |
| Notifications | `list_notifications`, `mark_notifications_read` |
| Reports | `get_reports`: open claims for each person, claims in each state, the average time from filing to paid or declined, and the share the agent decided |
| Admin | `list_people`, `invite_person`, `update_person`, `get_settings`, `update_settings`, `get_document` and `update_document` (the instructions and the wording), `import_policies`, `list_audit`, `list_outbox` |
| Agent | `get_agent_queue`, plus the pilot's agent operations, which now need the service key |
| Portal | `submit_portal_claim`, `request_status_code`, `open_status_session`, `get_portal_status` (with the conversation), `add_portal_reply` {text}, `upload_portal_files` |

## Phase 1: Postgres and migrations

Move the pilot to Postgres with no change in behavior:

- `compose.yaml`, the `db` script and the init script
- `backend/db.py` on psycopg, with `backend/migrations/0001_pilot.sql` and `backend/migrate.py`
- the SQL in `backend/main.py` ported
- `backend/import_sqlite.py`
- a pytest fixture that migrates `claims_test` once, then empties and reseeds it before each test
- Playwright pointed at `claims_e2e`
- `docs/TECH_STACK.md` updated

Success criteria:

- [ ] `npm run db` starts Postgres. `uv run -m backend.migrate` prints "Database at version 1", and `uv run -m backend.seed` prints "Seeded 25 claims".
- [ ] All 34 existing pytest tests pass, with only the fixture changed
- [ ] `uv run -m backend.import_sqlite undercover.db` copies the pilot's decisions, sign-offs, payments and steps. Afterwards the API shows the same states and payouts for the same claims as the old SQLite file did (CLM-1001 paid $420.00, CLM-1003 paid $3,750.00).
- [ ] With a stub model, `uv run -m agent CLM-1001` works the claim as before
- [ ] `npm run check` passes in full, e2e included

## Phase 2: Workspaces, sign-in and tenant isolation

This phase builds:

- migration 0002: `workspaces`, `people`, `staff_sessions`, `password_tokens` and `audit_log`, a `workspace_id` on every pilot table, and the Row-Level Security policies
- UnderCover and its demo people in the seed
- sign-in, sign-out, the account lock, forgotten passwords and the security headers
- the service key for the agent
- the landing page, the sign-in pages, and the staff pages moved under `#/{slug}/`

The e2e tests sign in first.

Success criteria:

- [ ] Every staff operation returns 401 without a session. The agent's operations return 401 without the service key, and the service key gets 403 on staff-only operations.
- [ ] A test creates a second workspace with its own claim. Every read operation, signed in to either workspace, returns 404 or leaves out the other's claim. A direct SQL query with the other workspace set returns no rows.
- [ ] Five wrong passwords lock Dana's account for 15 minutes and log it. The right password then gets 423, and after 15 minutes it works again.
- [ ] A password reset emails a link to the outbox. The link sets a new password once, and after 30 minutes it is refused.
- [ ] The session cookie is HttpOnly, Secure, `SameSite=Strict` and 8 hours. A POST without `X-Claimdesk` gets 403.
- [ ] With a stub model, the agent works CLM-1001 using the service key and the per-claim wording and instructions
- [ ] e2e: Dana signs in at `#/undercover/sign-in`, sees the queue, opens CLM-1001 and signs out. The pilot's e2e tests pass after signing in.
- [ ] With `npm run dev`, the Playwright MCP shows the landing page, the sign-in page, and the queue after signing in as Dana, in light and dark mode
- [ ] `npm run check` passes in full

## Phase 3: Sign-up, people, teams and settings

This phase builds:

- sign-up with sample data
- the People page: invite, role, team lead, active and the maximum open claims
- the Settings page: name, accent color, approval limit, agent on or off, and the agent's daily limit
- the Agent page, for editing the instructions and the policy wording
- the Data page, for importing policies and customers as JSON in the shape `data/` uses, cover dates included
- the audit log
- claims each role can see, from decision 6

Success criteria:

- [ ] Signing up "Acme Travel Cover" (acme, ACM) with sample data creates the workspace and signs the admin in. The sample claims are ACM-1001 to ACM-1005, and UnderCover can't see any of Acme's data.
- [ ] A taken slug, a reserved slug, the prefix CLM and a 4th sign-up from one IP address in a day are each refused
- [ ] An invitation emails a link. The person sets a password and signs in with the role they were given.
- [ ] As each demo person, `list_claims` and a direct `get_claim` return exactly the claims their role allows. A 404 is returned for the rest, through the API and through direct URLs.
- [ ] The last active admin can't be demoted or deactivated. A deactivated person's sessions end at once.
- [ ] Each settings change, role change, instruction edit and import shows in the audit log with who made it
- [ ] Vitest covers each new page. The navigation keeps Queue and Instructions and adds Reports and the admin links for the roles that have them.
- [ ] With `npm run dev`, the Playwright MCP signs up a workspace with sample data and shows its claims, People and Settings pages
- [ ] `npm run check` passes in full

## Phase 4: The claim workflow, assignment and notifications

This phase builds:

- migration 0003: the new states, `assignment_state` and `notifications`, with existing claims moved across (decision 7)
- the workflow operations
- the agent's referrals going into assignment
- the bell and the emails
- the action buttons on the claim page, showing only those the person's role allows
- the Unassigned and Approvals views

Success criteria:

- [ ] A test runs every workflow operation as every role, on claims in and out of the person's sight. The allowed ones succeed. The rest return 403, or 404 when the claim is out of sight.
- [ ] Six referrals with Marcus and Priya active go Marcus, Priya, Marcus, Priya and so on. With Priya inactive they all go to Marcus. With Marcus full too, the claim is unassigned and Sam Okafor is notified.
- [ ] Twenty referrals at the same moment, from twenty threads, are shared out evenly with none lost
- [ ] Marcus approving $1,250.00 notifies Dana, by the bell and by email. Dana signing off pays it, and Dana rejecting declines it. Neither Marcus nor Jordan can sign off.
- [ ] The agent declining sets `declined`, and approving $420.00 and paying sets `paid`. The $1,000 rule still refuses a payment over the limit before sign-off.
- [ ] With the agent off, a new claim is assigned when it is filed
- [ ] Each action above appears in the claim's history, and each change in the customer's status sends one email
- [ ] e2e: Marcus requests information on a referred claim, and Dana signs off an approval in the dashboard
- [ ] With `npm run dev`, the Playwright MCP shows the action buttons on one claim for Jordan, Marcus, Dana and Sam in turn, and the bell's count after an assignment
- [ ] `npm run check` passes in full

## Phase 5: The customer portal

Build the form, the confirmation, the status page, the file store, the codes, the customer sessions and the rate limits (decision 12).

Success criteria:

- [ ] Filing for POL-2001 as " Maya.Patel@Example.com ", with an incident date inside its cover and a PDF receipt, returns CLM-1026. The claim waits at the end of UnderCover's queue, and the outbox has the email with the status link.
- [ ] Each of these returns 422 and saves nothing:
  - the wrong email, or an unknown policy (both get the same message)
  - no files, or 11 files
  - a 5 MB + 1 byte file
  - a `.gif`, or PNG bytes named `.pdf`
  - an item of $0
  - an incident date after today
  - a filled-in `website`
- [ ] A file named `../../etc/evil name.pdf` is stored under a random name and downloads as `evil name.pdf`
- [ ] Ten claims filed at the same moment get ten different codes and queue positions
- [ ] The wrong email with a real claim code and an unknown claim code get the same 404 message, and the first is logged
- [ ] The right email puts a 6-digit code in the outbox. Only its HMAC is stored.
- [ ] Each of these is refused: a code used twice, a code more than 10 minutes old, and an older code once a new one has been sent
- [ ] Five wrong codes lock the claim for 15 minutes
- [ ] The session ends after 30 minutes, and shows only its own claim
- [ ] A claim in another workspace isn't found through UnderCover's portal
- [ ] Vitest covers the form, including the item rows, the total, the file checks and the button disabled while sending. It also covers the lookup, the code and the status view.
- [ ] e2e: a customer files a claim with two receipts and checks its status with the code from the outbox. The link in the email fills in only the claim code.
- [ ] Playwright MCP screenshots of the form and the status page in light and dark mode, in UnderCover's accent color
- [ ] `npm run check` passes in full

## Phase 6: Notes and replies

Build `claim_notes`, notes on the claim page (internal or for the customer), the conversation on the status page, replies and attachments, and their emails and notifications (decision 10).

Success criteria:

- [ ] An internal note never reaches the status page or an email. A note for the customer appears on the status page as "UnderCover claims team", and its email has the link but not the text.
- [ ] Marcus requests information. Maya replies with a receipt, the claim moves to `in_review`, and Marcus is notified. The reply and the file appear on the claim page and in its history.
- [ ] A reply with a file is refused unless the claim is `info_requested`. A reply on a closed claim is refused, and so is an 11th reply in an hour.
- [ ] A reply on an unassigned claim notifies the managers
- [ ] Vitest covers the notes panel and the conversation
- [ ] e2e: the round trip above, in the browser
- [ ] With `npm run dev`, the Playwright MCP shows the notes panel on the claim page and the conversation on the status page
- [ ] `npm run check` passes in full

## Phase 7: The agent worker, the claims list and reports

This phase builds:

- `uv run -m agent --watch`, the agent queue and the daily limits
- the claims list, with search and filters
- the Reports page
- the cover dates on the claim page's policy panel

Success criteria:

- [ ] With a stub model, the worker works the waiting claims of every workspace that has the agent on, oldest first. It skips a workspace with the agent off, and one that is at its daily limit. It stops when the platform's limit is reached.
- [ ] The claims list finds a claim by its code or by the customer's name, and filters by state, date range, assignee and team, all within what the role can see
- [ ] The reports' numbers match a test fixture with known claims: open claims for each person, claims in each state, average time to resolve, and the share the agent decided
- [ ] With `npm run dev`, the Playwright MCP shows the claims list filtered by state and assignee, and the Reports page
- [ ] One portal claim is worked by the real model (a cent or two, or nothing with `MODEL_NAME=openrouter/free`). Its decision and steps show on the claim page, and the customer's status changes with it.
- [ ] `npm run check` passes in full

## Phase 8: The showcase

This phase builds:

- the landing page in full
- demo mode (decision 17)
- an e2e test of the whole journey
- `docs/SHOWCASE.md`: what Claimdesk is, the architecture, the security choices, how to run it, and the demo logins
- screenshots

Success criteria:

- [ ] e2e, from end to end:
  1. a customer files a claim
  2. the agent's part is played through the API: it refers the claim, and it's assigned to Marcus
  3. Marcus asks for a receipt
  4. the customer replies with it
  5. Marcus approves $1,250.00
  6. Dana signs off, and it's paid
  7. Sam closes it
  8. the customer sees "Closed"

  Every step is in the claim's history.
- [ ] With `DEMO_MODE=1`, the landing page lists the demo sign-ins. A demo person's password can't be changed.
- [ ] `docs/SHOWCASE.md` and the screenshots, in light and dark mode, cover the landing page, a claim, the customer pages, reports and the admin pages
- [ ] `docs/STATUS.md` describes everything built and every command
- [ ] `npm run check` passes in full

## Phase 9: Going live

This phase needs your accounts. I'll suggest a host and wait for your go-ahead before creating anything. My suggestion, at no cost:

- **Render**'s free web service, running the backend, the built dashboard and the agent worker
- **Supabase**'s free Postgres and its S3-compatible storage
- a **free SMTP tier** from an email provider

Success criteria:

- [ ] With `S3_BUCKET` set, files go to S3-compatible storage through boto3. In the tests, a stub records the uploads and downloads.
- [ ] A `Dockerfile` builds the dashboard and serves it from FastAPI. The worker runs alongside the backend in the same service.
- [ ] Every secret is set in the host's settings and none is in git: `DATABASE_URL`, `SECRET_KEY`, `AGENT_SERVICE_KEY`, `OPENROUTER_API_KEY`, `SMTP_*`, `S3_*` and `APP_URL`
- [ ] On the live link, the e2e journey from Phase 8 passes against the live site, using a test workspace that is deleted afterwards
- [ ] `docs/SHOWCASE.md` has the live link

## Review focus

These are cases the briefs don't spell out that are likely to trip up real users. A test pins each one:

1. **The same email in two workspaces:** two separate people. Each signs in only at their own workspace (Phase 2).
2. **A slug or prefix that clashes, or a reserved word:** refused at sign-up with a clear message (Phase 3).
3. **The last admin removing themselves:** refused, so a workspace can't lock itself out (Phase 3).
4. **Deactivating a handler who has open claims:** their claims are assigned again, or go to Unassigned with the managers notified (Phase 4).
5. **A role changed while the person is signed in:** the next request uses the new role, and deactivating someone ends their sessions (Phase 3).

## Not in this plan

- billing, real payments and reading what's in a receipt (`docs/SAAS.md`)
- workspaces on their own subdomains, such as acme.claimdesk.app. The slug is in the path instead.
- signing in with Google or Microsoft (SSO), and two-factor authentication for staff
- moving the product to a repository of its own. That's a step for after Phase 9 if you want it.
