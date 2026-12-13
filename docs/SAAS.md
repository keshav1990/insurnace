# Claimdesk: claims handling as a service

From UnderCover's forward deployed engineer, December 13, 2026. Claimdesk is a working name.

## What we're building

We're turning the claims pilot into a multi-tenant SaaS for travel insurers, complete from end to end so it can be shown live. UnderCover Travel Insurance is the first workspace on it.

## What it needs

- **Workspaces.** Any insurer signs up for a workspace of its own. Each workspace's data is walled off from every other workspace's: its staff, customers, policies, claims, files, notes, emails, settings, agent instructions and policy wording.
- **The claims portal in `docs/PORTAL.md`, inside each workspace.** That brief covers:
  - the customer claim form and the status page
  - staff sign-in, roles and teams
  - assignment and the claim workflow
  - the staff dashboard
  - the security checklist and the tests
- **Notes and replies.** Staff add notes to a claim, either internal or for the customer. The customer reads the notes meant for them on the status page and replies. While the team is asking for more information, the customer can attach documents too. A reply tells the staff member handling the claim.
- **The UnderCover Agent works each new claim first.** It checks dates and amounts by the rules in `backend/instructions.md`. It compares the date of the incident with the policy's cover dates, not with the trip dates or the date the claim was filed. A workspace can turn the agent off.
- **Complete from end to end.** It runs from signing up to a claim that is paid and closed. It has demo data and a demo login for each role, and it's ready to put online at a live link.

## Not for now

- Billing
- Real payments
- Reading what's in a receipt
