# Status

The claims pilot from `docs/SPEC.md` is built, following `docs/PLAN.md`, and so is the claims portal from the December 13, 2026 update to the spec, following `docs/PLAN_PORTAL.md`.

## What's built

- `backend/`: FastAPI and SQLite. It holds the claims queue, seeded from `data/` (never `data/evals/` or `data/security/`), and serves the claims, policies (with their cover dates, from the purchase date to the end of cover), customers, handlers, the policy wording and the agent's instructions (`backend/instructions.md`). It records the agent's steps and decisions and pays approved claims. It refuses any payment over $1,000 until a handler signs off, whoever asks, and the sign-off releases the payment. Claims move through `waiting`, `in_progress`, `waiting_for_sign_off` and `decided`.
  - `backend/main.py` has the pilot's routes, `backend/portal.py` the customers' and `backend/team.py` the team's notes, history, files, assignment and decisions on referrals. `backend/claims.py` has what they share.
  - The portal's tables (files, notes, assignments, turn, history, codes, customer sessions and the outbox) are created if they're missing, so an existing database gains them when the backend starts, without any change to the pilot's tables or data.
  - Customers' files are saved in `uploads/`, or the folder in `UNDERCOVER_UPLOADS`.
- `agent/`: the UnderCover Agent, LangChain's `create_agent` on OpenRouter (`openai/gpt-6-luna` with low reasoning effort, or `MODEL_NAME`). It works one claim through the API with six tools bound to that claim: reading the claim, the policy, the claim history and the policy wording, recording a decision, and paying. Its instructions set out date and amount checks:
  - the incident date against the policy's cover dates, not the trip dates or the date the claim was filed
  - the waiting periods, the documents' dates, the police report and the medical look-back
  - each item's amount against its receipt

  They decline before they refer. The harness streams each run and records every tool call, tool result and message as a step. It works claims filed online like any other; it sees an uploaded file's name but not what's in it, so it usually refers them to a handler.
- `dashboard/`: React, in the brand's fonts and colors, in light and dark mode. The queue and each claim refresh every two seconds.
  - **For the team:** the queue, with a count of claims in each state, who each claim is assigned to and a "Mine" filter. Each claim in full: the decision, the agent's steps by run, the notes, the story, the items, the documents, who it's assigned to, the customer's files, its history, the policy and the customer. A sign-off form for payouts over $1,000, a decision form for referred claims, the agent's instructions (read only) and the outbox (`#/outbox`).
  - **"You are":** a menu in the header where a handler picks their name, remembered in the browser. Notes, reassignments and decisions are recorded under that name. Sign-in replaces it later in the course.
  - **For customers,** without the team's menu: the claim form (`#/file-a-claim`) and the claim's page (`#/my-claim`, or `#/my-claim/CLM-1026` from the email).
- `e2e/`: Playwright tests that play the agent's part through the API. They run their own backend (port 8001), dashboard (port 5174), database (`e2e/undercover-e2e.db`) and uploads folder (`e2e/uploads`), reseeded each run, so they never touch the database `npm run dev` uses. The portal's whole journey runs after the pilot's tests, because it adds a claim to the queue they count.

## The claims portal

- **Filing.** The policy number and the email on the policy must match, or the customer sees "We couldn't match that policy number and email." The claim needs at least one receipt: PDF, JPG or PNG, judged by the file's first bytes, at most 5 MB each and 5 at a time. It joins the end of the queue as the next claim code, from CLM-1026, and the customer gets the code by email.
- **Checking a claim.** The customer gives their email and claim code and gets a 6-digit code by email. The answer is the same whether or not the details match. A code works once, for 10 minutes, and 5 wrong tries end it. A claim gets at most 5 codes an hour. The code opens a 30-minute session.
- **What the customer sees:** Received, Being reviewed, With our claims team, Approved and waiting for a final check, Paid (with the amount) or Declined (with the reasons). They also see when the claim last changed, the notes written for them, their own replies and their files. They never see internal notes, a handler's name or anyone else's claim. They can reply and upload files until the claim is approved or declined.
- **The team.** When the agent refers a claim, it goes to the next handler in turn: HND-01, HND-02, HND-03, then round again. Any handler can reassign it, write notes (internal, or for the customer, which are emailed), and approve or decline it. An approval up to $1,000 is paid at once; one over $1,000 waits for the pilot's sign-off.
- **Emails** go to the outbox, not to anyone's inbox: when a claim is filed, for each code, for each note to the customer, and when a claim is paid or declined.
- **Not yet:** passwords and roles (the course adds sign-in on Week 2 Day 5), sending real email, and reading what's in a receipt.

## Commands

- `uv sync` and `npm install`: install everything
- `npm run dev`: start the backend (port 8000) and the dashboard (http://localhost:5173)
- `uv run -m backend.seed`: rebuild the database (`undercover.db`, or the file in `UNDERCOVER_DB`) from `data/`, which sets every claim back to waiting and empties the portal's tables
- `uv run -m agent`: work every waiting claim in queue order (the backend must be running)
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
