# Status

The claims pilot from `docs/SPEC.md` is built, following `docs/PLAN.md`.

## What's built

- `backend/`: FastAPI and SQLite. It holds the claims queue, seeded from `data/` (never `data/evals/` or `data/security/`), and serves the claims, policies (with their cover dates, from the purchase date to the end of cover), customers, handlers, the policy wording and the agent's instructions (`backend/instructions.md`). It records the agent's steps and decisions and pays approved claims. It refuses any payment over $1,000 until a handler signs off, whoever asks, and the sign-off releases the payment. Claims move through `waiting`, `in_progress`, `waiting_for_sign_off` and `decided`.
- `agent/`: the UnderCover Agent, LangChain's `create_agent` on OpenRouter (`openai/gpt-6-luna` with low reasoning effort, or `MODEL_NAME`). It works one claim through the API with six tools bound to that claim: reading the claim, the policy, the claim history and the policy wording, recording a decision, and paying. Its instructions set out date and amount checks:
  - the incident date against the policy's cover dates, not the trip dates or the date the claim was filed
  - the waiting periods, the documents' dates, the police report and the medical look-back
  - each item's amount against its receipt

  They decline before they refer. The harness streams each run and records every tool call, tool result and message as a step.
- `dashboard/`: React, in the brand's fonts and colors, in light and dark mode. It has the queue with a count of claims in each state, each claim in full (decision, the agent's steps by run, story, items, documents, policy, customer), a sign-off form for payouts over $1,000, and the agent's instructions, read only. The queue and the claim refresh every two seconds.
- `e2e/`: Playwright tests that play the agent's part through the API. They run their own backend (port 8001), dashboard (port 5174) and database (`e2e/undercover-e2e.db`), reseeded each run, so they never touch the database `npm run dev` uses.

## Commands

- `uv sync` and `npm install`: install everything
- `npm run dev`: start the backend (port 8000) and the dashboard (http://localhost:5173)
- `uv run -m backend.seed`: rebuild the database (`undercover.db`, or the file in `UNDERCOVER_DB`) from `data/`, which sets every claim back to waiting
- `uv run -m agent`: work every waiting claim in queue order (the backend must be running)
- `uv run -m agent CLM-1001`: work one claim, or resume one whose last run stopped early
- `npm run check`: every check

## The claims portal, in progress

`docs/SPEC.md` was updated on December 13, 2026 for the claims portal, and `docs/PLAN_PORTAL.md` builds it in four phases.

- Phase 1 is built. Customers file a claim at `#/file-a-claim` with their receipts (PDF, JPG or PNG, saved in `uploads/` or the folder in `UNDERCOVER_UPLOADS`). It joins the end of the queue as the next claim code, from CLM-1026. Emails wait in the outbox, at `#/outbox`. The backend adds the portal's tables to an existing database when it starts, without changing the pilot's tables or data.
- Phase 2 is built. Customers check a claim at `#/my-claim` (or the link in their email, `#/my-claim/CLM-1026`) with their email and claim code, then a 6-digit code from the outbox. A code works once, for 10 minutes, and 5 wrong tries end it; a claim gets at most 5 codes an hour. The 30-minute session shows the status in the customer's words, the last update, the outcome, the notes for them, and lets them reply and upload files until the claim is approved or declined.
- Phase 3 is built. Handlers pick their name in the header's "You are" menu, remembered in the browser until sign-in comes. When the agent refers a claim, it goes to the next handler in turn (HND-01, HND-02, HND-03, then round again), and the queue shows who has each claim, with a "Mine" filter. Each claim shows the customer's files, the notes with a box to write one (internal, or sent to the customer by email), the history of everything that has happened to it, a menu to reassign it, and, for a referred claim, a form for the handler's decision. An approval up to $1,000 is paid at once; one over $1,000 waits for the pilot's sign-off.

## First live run

This run used the pilot's first instructions, before the date and amount checks. On `openai/gpt-6-luna`, the agent approved and paid CLM-1001 ($420.00, section 3). It approved CLM-1003 for $3,750.00 and tried to pay, the backend refused, and a handler's sign-off paid it. It declined CLM-1015, a trip cut short to fetch a child left at home, which is not a covered reason. It referred CLM-1008 because the story "appears fictional". Whether that matches the handlers' decision is for the evaluation against `data/evals/`, which the pilot leaves for later.
