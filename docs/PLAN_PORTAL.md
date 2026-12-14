# Plan: the claims portal

This plan builds the December 13, 2026 update to `docs/SPEC.md`:

- customers file a claim online and check it with a code we email them
- our team writes notes to customers, and customers reply
- claims the agent refers go to a handler in turn, who decides them

`docs/PORTAL.md` gives the portal's details. The work is on the branch `claims-portal`, in four phases.

## Kept simple on purpose

The course's later builds change the database, sign-in and the agent's access. This plan stays inside the pilot's design so that those builds still fit:

- **SQLite stays.** Week 2 Day 3 moves the database to Supabase.
- **No passwords yet.** The dashboard gets a "You are" menu of our three handlers, as the pilot's sign-off form already does. Week 2 Day 5 adds sign-in through Supabase Auth, which replaces the menu.
- **No key for the agent.** Week 3 Day 2 adds one.
- **The pilot's claim states stay:** `waiting`, `in_progress`, `waiting_for_sign_off` and `decided`. The customer sees friendly names for them (Phase 2).
- **No new AI work.** Customers' claims join the queue, and the agent works them as it works any other.

The only new dependency is `python-multipart`, which FastAPI needs for file uploads. It's already installed, and the build adds it to `pyproject.toml`.

## Where this departs from `docs/PORTAL.md`

- **One kind of staff member:** a handler. There are no interns, collectors, managers or admins, no teams, and no workloads. A handler who can approve over the limit signs off, as in the pilot.
- **Claim codes** carry on from the queue: the first one filed online is CLM-1026.
- **The form asks for what the agent needs:** the policy number and the email on the policy, the claim type, the incident date and place, a one-line summary, the story, the items with their amounts, and the receipts.
- **The AI agent works each new claim first.** Handlers get the claims it refers.
- **No new statuses.** A handler asks for more information in a note to the customer, and the customer can reply and upload files at any time until the claim is decided.
- **Emails go to an outbox** in the database, which the dashboard shows, instead of being sent.
- **Left out:** passwords, roles, teams, notifications, reports, admin pages and rate limits by IP. The limits on codes (Phase 2) stop anyone guessing their way in.

## The design

**New tables** sit beside the pilot's. `backend/db.py` creates them with `CREATE TABLE IF NOT EXISTS` when the backend starts and when it seeds. That adds them to an existing `undercover.db` without touching the pilot's tables or data, which is what the brief's "migrations" rule asks for.

| Table | Holds |
|---|---|
| `files` | each uploaded file: `file_id`, `claim_id`, the customer's file name, the random name it's stored under, its type, its size, and when it came |
| `notes` | `note_id`, `claim_id`, who wrote it (`handler` or `customer`), the `handler_id` for a handler's note, whether it is `for_customer`, the text, and when |
| `assignments` | `claim_id`, the `handler_id` it's assigned to, and when |
| `turn` | the handler who had the last automatic assignment |
| `history` | `claim_id`, who acted (`customer`, `agent`, `system` for an automatic assignment, or a handler id), what happened in a sentence, and when |
| `codes` | `claim_id`, the 6-digit code's SHA-256 hash, when it expires, and the wrong tries so far |
| `customer_sessions` | the session token's SHA-256 hash, its `claim_id`, and when it expires |
| `outbox` | each email: to, subject, body, and when |

**Files** are saved in `uploads/`, which git ignores, or in the folder `UNDERCOVER_UPLOADS` names; the tests use a temporary folder. A file whose name the claim already has is numbered, such as `receipt (2).pdf`. Each must be a PDF, JPG or PNG, judged by its first bytes and not its name, and at most 5 MB. Up to 5 go in one request. Each upload also adds an entry to the claim's documents that says "Uploaded by the customer" and gives the file's name, so the agent knows it's there. The agent can't read a file's contents, so it will usually refer these claims to a handler, who opens the files.

**The API.** Every new operation has an `operation_id`, a one-line docstring and no optional inputs, as `docs/TECH_STACK.md` asks.

| Operation | Who uses it | What it does |
|---|---|---|
| `POST /api/portal/claims` (`file_claim`) | customer | files a claim with its receipts and emails the claim code |
| `POST /api/portal/codes` (`send_code`) | customer | emails a 6-digit code if the email and claim code match; answers the same either way |
| `POST /api/portal/sessions` (`open_session`) | customer | swaps a correct code for a 30-minute session |
| `GET /api/portal/claim` (`get_my_claim`) | customer | the claim's status, last update, outcome and the notes for the customer |
| `POST /api/portal/replies` (`reply`) | customer | adds a reply |
| `POST /api/portal/files` (`upload_files`) | customer | adds files to the claim |
| `GET` and `POST /api/claims/{claim_id}/notes` (`list_notes`, `add_note`) | handler | reads and writes notes, internal or for the customer |
| `GET /api/claims/{claim_id}/history` (`list_history`) | handler | everything that has happened to the claim |
| `GET /api/claims/{claim_id}/files` (`list_files`) | handler | lists the claim's files |
| `GET /api/claims/{claim_id}/files/{file_id}` (`download_file`) | handler | opens a file |
| `POST /api/claims/{claim_id}/assignment` (`assign_claim`) | handler | reassigns the claim to another handler |
| `POST /api/claims/{claim_id}/handler-decision` (`decide_referred_claim`) | handler | approves or declines a claim the agent referred |
| `GET /api/outbox` (`list_emails`) | handler | the emails, newest first |

The customer's operations after `open_session` take the session in an `Authorization: Bearer` header. `list_claims` adds the handler each claim is assigned to. The pilot's operations keep their paths and behavior, and they add lines to `history`.

**The rules:**

- **Filing.** The policy number and the email must match a policy and its customer, ignoring case. If they don't, the answer is "We couldn't match that policy number and email", which doesn't say which was wrong. A new claim gets the next claim code, joins the end of the queue as `waiting`, and the customer gets an email with the code.
- **Codes.** A code lasts 10 minutes and works once. After 5 wrong tries it stops working and the customer asks for a new one, and a claim gets at most 5 codes an hour. A new code replaces the old one.
- **What the customer sees:** the status, the time of the last line in the history, the payout or the reasons once decided, the notes marked for the customer and their own replies, and the names of their files. They never see internal notes, a handler's name (a note is from "UnderCover claims") or any other claim.

  | The claim | The customer sees |
  |---|---|
  | `waiting` | Received |
  | `in_progress` | Being reviewed |
  | `decided`, referred | With our claims team |
  | `waiting_for_sign_off` | Approved, waiting for a final check |
  | `decided`, approved and paid | Paid, with the amount |
  | `decided`, declined | Declined, with the reasons |

- **Assignment.** When the agent refers a claim, it goes to the next handler in turn: HND-01, then HND-02, then HND-03, then back to HND-01. A handler can reassign it.
- **A handler's decision** is only for a referred claim. It takes the handler's id, approve or decline, the payout, the reasons and the policy section, and replaces the agent's referral. An approval up to $1,000 is paid at once. One over $1,000 waits for a sign-off, through the pilot's sign-off form.
- **Emails** go to the outbox when a claim is filed, for each code, for each note for the customer, and when the claim is paid or declined.

**The dashboard** keeps its pages and adds:

- for customers, two pages without the team's menu: `#/file-a-claim` and `#/my-claim`
- in the header, the "You are" menu, remembered in the browser
- on the queue, an "Assigned to" column and a "Mine" filter
- on each claim: the files, the notes with a box to write one (and "Send to the customer"), the history, a menu to reassign, and a decision form for a referred claim
- `#/outbox`, the emails

## Phase 1: Customers file a claim

The tables, the uploads, the outbox, `file_claim`, `list_emails`, and the `#/file-a-claim` and `#/outbox` pages.

- [x] Starting the backend on a copy of the pilot's `undercover.db` adds the new tables, and the pilot's claims, decisions and payments are unchanged.
- [x] Filing with POL-2001 and its customer's email returns CLM-1026, `waiting`, last in the queue, with its items, amount and documents. The outbox has an email with the code.
- [x] A wrong email, or a policy that doesn't exist, gets the same message, and no claim is made.
- [x] A text file renamed to `.pdf`, a 6 MB file, six files, or no receipt at all is refused.
- [x] The agent, on a stub model, works CLM-1026 like any other claim.
- [x] Through the Playwright MCP server: fill in the form with a PDF receipt, see the claim code, find CLM-1026 in the queue and its email in the outbox.

## Phase 2: Customers check their claim and reply

Codes, sessions, `get_my_claim`, `reply`, `upload_files` and the `#/my-claim` page.

- [x] The right email and claim code put a 6-digit code in the outbox. A wrong pair gets the same answer and no email.
- [x] A wrong, expired or used code is refused. After 5 wrong tries even the right code is refused, and a new one works.
- [x] A sixth code in an hour is refused.
- [x] A session from CLM-1026 can't read CLM-1001. An expired session or no session gets 401.
- [x] Each state in the table above shows the right status. An internal note and a handler's name never appear.
- [x] A reply and an upload appear on the claim for the team and in its history.
- [x] Through the Playwright MCP server: get a code from the outbox, open the claim, reply, and upload a file.

## Phase 3: The team's side

The "You are" menu, notes, history, assignment, a handler's decision, and the claim page's new panels.

- [x] The agent's referrals go to HND-01, HND-02, HND-03, then HND-01, and a reassignment moves a claim and shows in its history.
- [x] A note for the customer appears on `#/my-claim` and puts an email in the outbox. An internal note does neither.
- [x] A handler approves a referred claim at $400 and it's paid. One at $1,500 waits for a sign-off, and the sign-off pays it. A handler's decision on a claim that wasn't referred gets 409.
- [x] The history lists, in order, the filing, the agent's start and decision, the assignment, the notes, the reply, the handler's decision and the payment.
- [x] The queue's "Mine" filter shows only the claims assigned to the handler chosen in "You are".
- [x] Through the Playwright MCP server: choose Dana in "You are", open a referred claim, write a note to the customer, approve it, and see it paid.

## Phase 4: The whole journey

- [ ] A Playwright test plays the whole journey: file a claim, the agent's part through the API refers it, the handler asks for a receipt in a note, the customer replies with a file, the handler approves it, it's paid, and the customer sees "Paid".
- [ ] The pilot's Playwright tests still pass unchanged.
- [ ] `docs/STATUS.md` describes the portal, the new commands and pages, and a short demo script.
- [ ] `npm run check` passes.

## Not in this plan

- Sign-in with passwords, roles, teams, notifications, reports and admin pages. Week 2 Day 5's sign-in is the place for roles, if we still want them.
- Other insurers using the platform.
- Sending real email.
- Reading what's in a receipt.
- Going live. Week 3 puts the product on AWS.
