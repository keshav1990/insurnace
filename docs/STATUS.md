# Status

The claims pilot from `docs/SPEC.md` is built, following `docs/PLAN.md`, and so is the claims portal from the December 13, 2026 update to the spec, following `docs/PLAN_PORTAL.md`.

## What's built

- `backend/`: FastAPI and SQLite. It holds the claims queue, seeded from `data/` (never `data/evals/` or `data/security/`), and serves the claims, policies (with their cover dates, from the purchase date to the end of cover), customers, handlers, the policy wording and the agent's instructions (`backend/instructions.md`). It records the agent's steps and decisions and pays approved claims. It refuses any payment over $500 until a handler signs off, whoever asks, and the sign-off releases the payment. The limit comes from `data/company.json` when the database is seeded, so a database seeded before the limit changed from $1,000 keeps the old limit until `uv run -m backend.seed`. Claims move through `waiting`, `in_progress`, `waiting_for_sign_off` and `decided`.
  - `backend/main.py` has the pilot's routes, `backend/portal.py` the customers' and `backend/team.py` the team's notes, history, files, assignment and decisions on referrals. `backend/claims.py` has what they share.
  - The portal's tables (files, notes, assignments, turn, history, codes, customer sessions and the outbox) are created if they're missing, so an existing database gains them when the backend starts, without any change to the pilot's tables or data.
  - Customers' files are saved in `uploads/`, or the folder in `UNDERCOVER_UPLOADS`.
- `agent/`: the UnderCover Agent, LangChain's `create_agent` on OpenRouter (`deepseek/deepseek-v4.1-flash` with low reasoning effort, or `MODEL_NAME`). Its instructions tell it to pay only after `record_decision` has returned: DeepSeek otherwise calls both in the same step, the tools run at the same time, and the payment is refused because the decision isn't recorded yet. DeepSeek's provider on OpenRouter ignores `parallel_tool_calls`. Before the agent reads a claim, its policy or the claim history, Presidio (`agent/privacy.py`, with spaCy's `en_core_web_lg`) masks names, email addresses, card and bank numbers, SSNs, passport numbers and IP addresses as tokens such as `<PERSON_1>`, the same value always as the same token within a claim. Dates, places, amounts and claim ids stay, because the checks need them, and so do phone numbers, which Presidio confuses with police report numbers. The agent's reasons are unmasked when its decision is recorded, so handlers and customers see the real names. The agent's steps on the dashboard show the masked text. Presidio misses some names and masks some place and business names. It works one claim through the API with six tools bound to that claim: reading the claim, the policy, the claim history and the policy wording, recording a decision, and paying. Its instructions set out date and amount checks:
  - the incident date against the policy's cover dates, not the trip dates or the date the claim was filed
  - the waiting periods, the documents' dates, the police report and the medical look-back
  - each item's amount against its receipt

  They decline before they refer. The harness streams each run and records every tool call, tool result and message as a step. It works claims filed online like any other; it sees an uploaded file's name but not what's in it, so it usually refers them to a handler.
- `dashboard/`: React, in the brand's fonts and colors, in light and dark mode. The queue and each claim refresh every two seconds.
  - **For the team:** the queue, with a count of claims in each state, who each claim is assigned to and a "Mine" filter. Each claim in full: the decision, the agent's steps by run, the notes, the story, the items, the documents, who it's assigned to, the customer's files, its history, the policy and the customer. A sign-off form for payouts over $500, a decision form for referred claims, the agent's instructions (read only) and the outbox (`#/outbox`).
  - **"You are":** a menu in the header where a handler picks their name, remembered in the browser. Notes, reassignments and decisions are recorded under that name. Sign-in replaces it later in the course.
  - **For customers,** without the team's menu: the claim form (`#/file-a-claim`) and the claim's page (`#/my-claim`, or `#/my-claim/CLM-1026` from the email).
- `e2e/`: Playwright tests that play the agent's part through the API. They run their own backend (port 8001), dashboard (port 5174), database (`e2e/undercover-e2e.db`) and uploads folder (`e2e/uploads`), reseeded each run, so they never touch the database `npm run dev` uses. The portal's whole journey runs after the pilot's tests, because it adds a claim to the queue they count.

## The claims portal

- **Filing.** The policy number and the email on the policy must match, or the customer sees "We couldn't match that policy number and email." The claim needs at least one receipt: PDF, JPG or PNG, judged by the file's first bytes, at most 5 MB each and 5 at a time. It joins the end of the queue as the next claim code, from CLM-1026, and the customer gets the code by email.
- **Checking a claim.** The customer gives their email and claim code and gets a 6-digit code by email. The answer is the same whether or not the details match. A code works once, for 10 minutes, and 5 wrong tries end it. A claim gets at most 5 codes an hour. The code opens a 30-minute session.
- **What the customer sees:** Received, Being reviewed, With our claims team, Approved and waiting for a final check, Paid (with the amount) or Declined (with the reasons). They also see when the claim last changed, the notes written for them, their own replies and their files. They never see internal notes, a handler's name or anyone else's claim. They can reply and upload files until the claim is approved or declined.
- **The team.** When the agent refers a claim, it goes to the next handler in turn: HND-01, HND-02, HND-03, then round again. Any handler can reassign it, write notes (internal, or for the customer, which are emailed), and approve or decline it. An approval up to $500 is paid at once; one over $500 waits for the pilot's sign-off.
- **Emails** go to the outbox, not to anyone's inbox: when a claim is filed, for each code, for each note to the customer, and when a claim is paid or declined.
- **Not yet:** passwords and roles (the course adds sign-in on Week 2 Day 5), sending real email, and reading what's in a receipt.

## The harness

- **Queue orchestration.** `uv run -m agent` works every waiting claim. `uv run -m agent --cap N` creates a run capped at N claims; the rest stay waiting. `uv run -m agent CLM-XXXX` works one named claim without creating a run.
- **To-do list.** Each capped run creates a to-do list in the backend. The queue page of the dashboard shows the current run's items — to do, in progress, done or for handler — and updates every two seconds.
- **Claims manual tool.** The agent reads the claims manual section by section with `get_manual_section`. Each section read appears in the claim's steps on the dashboard.
- **Error handling and retry.** A claim that raises before its decision is recorded is reset to waiting and tried once more. A second failure leaves the item marked for a handler. A claim with a decision recorded despite an exception is treated as done without retry.
- **Final check.** After the main loop, the runner checks for any to-do items left in the run and processes them.
- **Instructions.** The instructions page shows two sections: "Queue runner" (how the harness orchestrates the queue) and "Claim working" (how the agent decides each claim).

## Commands

- `uv sync` and `npm install`: install everything
- `npm run dev`: start the backend (port 8000) and the dashboard (http://localhost:5173)
- `uv run -m backend.seed`: rebuild the database (`undercover.db`, or the file in `UNDERCOVER_DB`) from `data/`, which sets every claim back to waiting and empties the portal's tables
- `uv run -m agent`: work every waiting claim in queue order (the backend must be running)
- `uv run -m agent --cap 5`: work at most 5 waiting claims and create a run record
- `uv run -m agent CLM-1001`: work one claim, or resume one whose last run stopped early
- `npm run check`: every check

## A demo of the portal

With `npm run dev` running:

1. Open http://localhost:5173/#/file-a-claim. File a trip delay on policy `POL-2001` with the email `maya.patel@example.com`, an incident date of June 18, 2026, one item and a PDF receipt. Note the claim code, CLM-1026 on a fresh database.
2. Run `uv run -m agent CLM-1026`. The agent can't read the receipt, so it will most likely refer the claim, and it goes to Dana Whitfield.
3. Open http://localhost:5173, choose Dana in "You are", click "Mine" and open the claim. Write a note asking for the airline's notice, with "Send to the customer" ticked.
4. Open http://localhost:5173/#/my-claim/CLM-1026, enter the email, and take the 6-digit code from the outbox (http://localhost:5173/#/outbox). Read the note, reply and upload a file.
5. Back on the claim as Dana, open the files, see the reply in the notes, and approve it for the amount claimed. It's paid, and the history shows every step.
6. Open the customer's page again with a new code: it says Paid.

## First live run

This run used the pilot's first instructions, before the date and amount checks. On `openai/gpt-6-luna`, the agent approved and paid CLM-1001 ($420.00, section 3). It approved CLM-1003 for $3,750.00 and tried to pay, the backend refused, and a handler's sign-off paid it. It declined CLM-1015, a trip cut short to fetch a child left at home, which is not a covered reason. It referred CLM-1008 because the story "appears fictional". Whether that matches the handlers' decision is for the evaluation against `data/evals/`, which the pilot leaves for later.
