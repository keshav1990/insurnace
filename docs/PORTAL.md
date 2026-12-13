# Add-on: Claims Portal (customer claims + staff dashboard)

Scope: add this feature to the existing app. Don't rebuild or restructure what's already there.

## Step 0: Review the existing code first

- Identify the current stack: framework, database, ORM, auth (if any), email service, file storage and UI library.
- Follow the existing conventions: folder structure, naming, API style, components, styling and environment variables.
- Reuse what already exists (user model, auth, mailer, upload handling, layout and components) instead of creating duplicates.
- If an existing users or auth system is found, extend it with roles. Don't build a second login system.
- Make all database changes through new migrations. Don't edit or drop existing tables or data.
- Keep existing routes, pages and APIs working unchanged. Put new routes under a clear prefix, for example /claims, /claim-status, /dashboard/claims.
- Before writing code, list the files to add or change and confirm the plan.

## Step 1: Database changes (new migrations)

users (extend the existing table, or create one if none exists):

| Field | Purpose |
|---|---|
| role | intern, agent, collector, manager, admin |
| collector_id | The team lead (collector) for an agent or intern |
| is_active | Whether the user can receive tickets |
| max_open_tickets | Workload limit, for example 20 |
| password_hash | Only if the existing auth doesn't already have it |

claims (new):

| Field | Purpose |
|---|---|
| id | Row ID |
| claim_code | Unique, for example CLM-2026-00123 |
| name, email, email_normalized, phone | Customer details; email_normalized is lowercase and trimmed |
| policy_expiry_date, renewal_date | Policy dates |
| reason, message | Claim details |
| status | Current status |
| assigned_agent_id, assigned_collector_id | Who handles it |
| needs_approval | Yes/no |
| created_at, updated_at | Timestamps |

Statuses: New → In Review → Info Requested → Pending Approval → Approved / Rejected → Remittance Cleared → Closed

claim_files (new): id, claim_id, file_name, storage_path, file_type, size, uploaded_by (customer or user_id), uploaded_at

claim_notes (new): id, claim_id, user_id, note, visible_to_customer, created_at

claim_history (new): id, claim_id, user_id (null for the customer or system), action, old_value, new_value, ip_address, created_at

claim_access_codes (new): id, claim_id, code_hash, expires_at, attempts, used_at, ip_address, created_at

notifications (new, unless a notification system already exists): id, user_id, claim_id, message, is_read, created_at

assignment_state (new): stores the last assigned agent, used for round robin

## Step 2: Customer claim form (public)

- Add a landing page at /claims with a "Request a Claim" form, styled to match the existing site.
- Fields:
  - Name, email, phone (required)
  - Policy expiry date (required)
  - Renewal date
  - Reason (dropdown)
  - Message
  - Receipt uploads (multiple files; PDF, JPG or PNG; size limit per file)
- Validate every field on the server as well as in the browser.
- On submit:
  - Save the claim and its files in private storage (not publicly accessible).
  - Generate a unique claim_code.
  - Auto-assign an agent (Step 6).
  - Log "created" in claim_history.
  - Show a confirmation page with the claim code and the status page link.
  - Email the customer the claim code and the link /claim-status?code=CLM-2026-00123, using the existing mailer.
- Rate-limit the form and add spam protection.

## Step 3: Customer status page (protected with email + claim code + verification code)

- Add a page at /claim-status with two fields: email and claim code. The link in the email pre-fills the claim code only.
- The server checks that the email and claim code belong to the same claim.
- If they don't match, show a general "We couldn't find a claim with those details." Don't reveal which field was wrong.
- If they match, create a 6-digit verification code and email it to the claim's email address.
  - Store only a hash of the code.
  - It expires in 10 minutes and works once.
  - Allow a maximum of 5 attempts, then lock for 15 minutes.
  - Sending a new code cancels the previous one.
- After a correct code, start a customer session limited to that claim, lasting 30 minutes.
- The status page shows:
  - claim code, current status, last updated date
  - notes marked visible to the customer
  - an upload button for extra documents when the status is Info Requested
- It never shows internal notes, staff names or other claims.
- Rate-limit lookups by IP and by email, and log successful and failed access in claim_history.

## Step 4: Staff login and roles

- Use the existing login if there is one. Otherwise add an email + password login at /dashboard/login.
- Passwords are hashed (bcrypt or argon2) and session cookies are secure.
- Lock the account temporarily after repeated failed logins, and add a "forgot password" flow.
- Only an admin can create users, set roles and assign agents to collectors.

Permissions:

| Role | Sees | Can do |
|---|---|---|
| Intern | Tickets assigned to them | Collect missing info, add notes, set Info Requested |
| Agent | Their assigned tickets | Review, decide simple claims, send to collector for approval or remittance |
| Collector | Their team's tickets and tickets awaiting their approval | Approve or reject, mark Remittance Cleared, reassign within the team |
| Manager | All tickets and teams | Reassign any ticket, view reports, manage workloads |
| Admin | Everything | Manage users, roles, teams and settings |

Enforce permissions on the server for every route and API call, not only by hiding buttons.

## Step 5: Team hierarchy

- Each agent and intern belongs to one collector through collector_id.
- Collectors see and manage their team's tickets.
- Managers see all teams.
- Admin can move members between collectors.

## Step 6: Automatic ticket assignment

- Assign each new claim to the next active agent in rotation (round robin), using assignment_state.
- Skip agents who are inactive or at their max_open_tickets limit.
- Set assigned_collector_id to that agent's collector.
- If every agent is full, place the claim in an Unassigned queue and notify the managers.
- Make assignment safe when claims arrive at the same moment (use a transaction or lock), so two claims don't pick the same slot.
- Log every assignment and reassignment in claim_history.

## Step 7: Claim workflow

- Intern or agent reviews the claim. If information is missing, they set Info Requested, which emails the customer and lets them upload files.
- Agent decides one of three outcomes:
  - simple claim: Approved or Rejected
  - needs human approval: needs_approval = yes, status Pending Approval, which notifies the agent's collector in-app and by email
  - needs remittance: send to the collector
- Collector approves or rejects, then marks Remittance Cleared when paid.
- Manager or collector sets Closed.
- On every status change:
  - log it in claim_history
  - update the status page
  - email the customer

## Step 8: Staff dashboard

- Add a ticket list at /dashboard/claims, filtered by role, with search and filters (status, date, agent, team).
- Ticket detail page:
  - customer info
  - secure file downloads (permission-checked)
  - notes (internal or customer-visible)
  - history timeline
  - action buttons allowed for the user's role
- Notification bell for new assignments, approval requests and customer uploads.
- Manager reports: open tickets per agent, status counts, average resolution time.
- Admin pages: users, roles, teams, agent limits.
- Add a link in the existing navigation; don't replace the existing navigation.

## Step 9: Security checklist

- HTTPS, secure cookies, CSRF protection on forms
- Hashed passwords and verification codes
- Server-side permission checks everywhere
- File type and size validation; files served only through permission-checked routes
- Rate limits on the claim form, status lookup, verification codes and staff login
- Audit log for views and changes
- Secrets in environment variables, following the existing .env pattern

## Step 10: Testing

Existing app:

- [ ] All existing features, pages and tests still work.
- [ ] Migrations run cleanly on a copy of the current database.

Customer:

- [ ] A customer can submit a claim with files and receives the claim code by email.
- [ ] A wrong email with a valid code shows a general "not found" message.
- [ ] The correct email and code send a 6-digit verification code.
- [ ] An expired, reused or wrong verification code is rejected, and access locks after 5 attempts.
- [ ] The email link alone doesn't show the claim.
- [ ] The customer session expires after 30 minutes.
- [ ] The customer can upload files only when the status is Info Requested.

Staff:

- [ ] Each role sees only its allowed tickets, including through direct URLs and the API.
- [ ] Assignment rotates and skips full or inactive agents.
- [ ] Simultaneous claims don't break the rotation.
- [ ] An approval request notifies the correct collector.
- [ ] A collector can approve or reject and clear remittance.
- [ ] Managers can reassign, and the admin can manage users and teams.
- [ ] Every action appears in the claim history.
