# UnderCover claims

From the head of claims operations at UnderCover Travel Insurance. First written for the pilot, and updated on December 13, 2026 for the claims portal.

## How claims work today

UnderCover sells travel insurance on three plans: Economy, Premium and First. Our three claims handlers work through a queue of claims by hand. For each claim, a handler reads the customer's story and documents and checks them against the policy and our policy wording. Then they approve the claim with a payout, decline it or refer it. A claim is referred when it needs someone's judgment or more information, as the claims manual explains.

## The UnderCover Agent

The pilot built an AI agent, the UnderCover Agent, which works the queue the way a handler does. For each claim it should:

- read the claim, the customer's policy and claim history, the policy wording and the relevant sections of the claims manual
- check the claim's dates and amounts (below)
- approve, decline or refer the claim
- work out the payout when it approves
- explain the decision in two or three sentences, along with the relevant section of the policy

Our goal is to handle claims straight through, as accurately as our handlers do. The agent works each new claim first, and our handlers take the claims it refers and the payouts that need a sign-off.

### The checks

- **Dates.** The agent compares the date of the incident with the policy's cover dates, from the date the policy starts to the date it ends. It doesn't use the trip dates, and it doesn't decline a claim because of when it was filed. It also checks:
  - the waiting periods for delays
  - that the dates in the documents agree
  - that a theft was reported to the police within 24 hours
  - that each expense falls within its delay
  - the 60-day medical look-back before the policy was bought
- **Amounts.** The items add up to the amount claimed, and each item matches its receipt. The agent pays the lower figure and never more than was claimed, and an item without the receipt it needs means the claim is referred. Each item is something the benefit pays for, nothing is paid twice, and the limits and deductible apply.
- **When the checks disagree,** a decline comes before a referral. If the wording rules a claim out, there's no point asking the customer for a document.

## What the team needs to see

- The queue, with where each claim stands: waiting, in progress, waiting for sign-off or decided, and who it's assigned to.
- Each claim in full: the agent's decision and its reasons, the customer's files, the notes, and a history of everything that has happened to it.
- What the agent is doing on a claim while it works, step by step.
- The agent's instructions, read only.
- The emails we've sent customers.

## Customers

- A customer files a claim online. They give their policy number, the email on the policy, what happened and when, the items they're claiming with their amounts, and their receipts (PDF, JPG or PNG). They get a claim code by email.
- They check their claim with their email and claim code, then a 6-digit code we email them. They see where it stands, when it last changed, the outcome once it's decided, and the notes we've written for them.
- They can reply to our notes and upload more files until the claim is decided.
- They never see our internal notes, our handlers' names or anyone else's claim.
- We email them when they file, when we write them a note, and when their claim is paid or declined.

## Our team

- When the agent refers a claim, it goes to the next handler in turn.
- A handler can reassign a claim, write notes on it, internal or for the customer, and approve or decline a claim the agent referred.
- Handlers say who they are on the dashboard. Proper sign-in comes later.

## Rules

- **Sign-off.** A payout over $500 needs a handler's sign-off. The agent or a handler can approve such a claim, but the payment waits until a handler who can approve over the limit signs off. The system must block the payment until then, even if the agent tries to pay.
- **The queue runs with an optional cap.** Set `--cap N` on the command line to limit a run to N claims; the rest stay waiting.
- **The wording.** Decisions follow the policy wording, with one exception: the date check above compares the incident with the policy's cover dates, and it ignores when the claim was filed.
- **History.** Everything that happens to a claim is recorded in its history, along with who did it and when.
- **The answer key.** Our handlers' own decisions on the queue's claims are in `data/evals/`. We use them to check the agent's work. The agent must never see them.
- **Money.** Amounts are in US dollars.
- **The portal brief.** `docs/PORTAL.md` gives the details of the portal. Where the build keeps things simpler, `docs/PLAN_PORTAL.md` says so.

## Our records

Everything is in `data/`, described in `data/README.md`: the claims queue, the policies, the customers, the plans, the handlers, the policy wording and the claims manual. The held-out claims in `data/evals/` are for checking the agent later and stay out of the queue.

## Not for now

- Sign-in with passwords, roles and teams.
- Other insurers using the platform.
- Sending real email. Emails wait in an outbox the team can read.
- Real payments.
- Reading what's in a receipt. The agent reads the text of documents, so it sees an uploaded file's name but not what's in it.
