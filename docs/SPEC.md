# UnderCover claims

From the head of claims operations at UnderCover Travel Insurance. First written for the pilot, and updated on December 13, 2026 for the claims portal and for other insurers.

## How claims work today

UnderCover sells travel insurance on three plans: Economy, Premium and First. Our three claims handlers work through a queue of claims by hand. For each claim, a handler reads the customer's story and documents and checks them against the policy and our policy wording. Then they approve the claim with a payout, decline it or refer it. A claim is referred when it needs someone's judgment or more information, as the claims manual explains.

## The UnderCover Agent

The pilot built an AI agent, the UnderCover Agent, which works the queue the way a handler does. For each claim it should:

- read the claim, the customer's policy and claim history, and the policy wording
- check the claim's dates and amounts (below)
- approve, decline or refer the claim
- work out the payout when it approves
- explain the decision in two or three sentences, along with the relevant section of the policy

Our goal is to handle claims straight through, as accurately as our handlers do. The agent works each new claim first, and our team takes the claims it refers and the payouts that need a sign-off.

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

- **The claims,** with where each one stands:

  | Status | Meaning |
  |---|---|
  | New | Filed, and the agent hasn't started |
  | AI review | The agent is working on it |
  | In review | A person has it |
  | Info requested | We've asked the customer for something |
  | Pending approval | A payout is waiting for a sign-off |
  | Remittance cleared | Paid |
  | Declined | Declined |
  | Closed | Finished with |

  Each person sees the claims their role allows. The team can search them and filter by status, date, the person handling them and team.
- **Each claim in full:** the agent's decision and its reasons, the customer's files, the notes, and a history of everything that has happened to it.
- **What the agent is doing on a claim while it works,** step by step.
- **The agent's instructions and the policy wording.** Everyone can read them, and only admins can change them.
- **Notifications** when a claim is assigned to you, an approval is waiting for you, or a customer replies or uploads.
- **Reports** for managers: open claims for each person, claims by status, the average time to resolve a claim, and how many claims the agent decided.

## Customers

- A customer files a claim online. They give their policy number, the email on the policy, what happened and when, the items they're claiming with their amounts, and their receipts (PDF, JPG or PNG). They get a claim code by email.
- They check their claim with their email and claim code, then a 6-digit code we email them. They see the status, the last update, and the notes we've written for them.
- They can reply to our notes until the claim is closed. While we're asking for more information, they can upload documents.
- They never see our internal notes, our staff's names or anyone else's claim.
- We email them when their claim's status changes and when we write them a note.

## Our team

- Everyone signs in with their email and a password.
- Each person has a role:

  | Role | Sees | Can do |
  |---|---|---|
  | Intern | Claims assigned to them | Add notes, ask the customer for information |
  | Handler | Claims assigned to them | The intern's actions, plus approve or decline, or send an approval for sign-off |
  | Team lead | Their team's claims, and approvals waiting for them | The handler's actions, plus sign off or reject approvals, reassign within the team, and close claims |
  | Manager | Every claim | The team lead's actions, plus reassign any claim, see the reports and set workloads |
  | Admin | Everything | The manager's actions, plus people, roles, teams, settings, the agent's instructions, the policy wording and our policy data |

- Each handler and intern belongs to one team lead's team.
- A claim that needs a person is assigned to the next handler in turn. The turn skips anyone who is away or already has their full workload. When everyone is full, the claim waits in an Unassigned queue, and the managers are told.
- The system checks every action against the person's role. Hiding a button is never the only check.

## Other insurers

We offer the platform to other travel insurers as a service. Each insurer signs up for a workspace of its own, and UnderCover's claims are the first workspace.

Each workspace has its own:

- people and teams
- customers, policies and claims
- files, notes and emails
- settings: its name and color, its approval limit, and whether the agent works its claims
- agent instructions and policy wording

No insurer can ever see another insurer's data.

## Rules

- **Sign-off.** A payout over the approval limit needs a sign-off from a team lead or a manager. UnderCover's limit is $1,000. The agent or a handler can approve such a claim, but the payment waits until someone signs off. The system must block the payment until then, even if the agent tries to pay.
- **The wording.** Decisions follow the policy wording, with one exception: the date check above compares the incident with the policy's cover dates, and it ignores when the claim was filed.
- **History.** Everything that happens to a claim is recorded in its history, along with who did it and when.
- **The answer key.** Our handlers' own decisions on the queue's claims are in `data/evals/`. We use them to check the agent's work. The agent must never see them.
- **Money.** Amounts are in US dollars.
- **The portal brief.** `docs/PORTAL.md` gives the details of the portal: the form, the status page, the codes, the workflow and the security checklist.

## Our records

Everything is in `data/`, described in `data/README.md`: the claims queue, the policies, the customers, the plans, the handlers, the policy wording and the claims manual. The held-out claims in `data/evals/` are for checking the agent later and stay out of the queue.

## Not for now

- The claims manual. The agent works from the policy wording alone.
- Billing other insurers.
- Real payments.
- Reading what's in a receipt. The agent reads the text of documents, so it sees an uploaded file's name but not what's in it.
