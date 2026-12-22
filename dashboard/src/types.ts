export type State =
  "waiting" | "in_progress" | "waiting_for_sign_off" | "decided";

export type Verdict = "approve" | "decline" | "refer";

export interface ClaimSummary {
  claim_id: string;
  summary: string;
  claim_type: string;
  submitted_on: string;
  amount_claimed: number;
  state: State;
  decision: Verdict | null;
  payout: number | null;
  assigned_to: string | null;
}

export interface Item {
  description: string;
  category: string;
  amount: number;
}

export interface ClaimDocument {
  name: string;
  type: string;
  content: string;
}

export interface Decision {
  decision: Verdict;
  payout: number;
  reasons: string;
  policy_section: string;
  decided_at: string;
}

export interface Claim {
  claim_id: string;
  policy_id: string;
  customer_id: string;
  claim_type: string;
  submitted_on: string;
  incident_date: string;
  incident_location: string;
  summary: string;
  story: string;
  items: Item[];
  amount_claimed: number;
  documents: ClaimDocument[];
  state: State;
  decision: Decision | null;
  sign_off: {
    handler_id: string;
    handler_name: string;
    signed_off_at: string;
  } | null;
  payment: { amount: number; paid_at: string } | null;
  assigned_to: string | null;
}

export interface Plan {
  plan: string;
  name: string;
  trip_cancellation_max: number;
  trip_delay_waiting_hours: number;
  trip_delay_max: number;
  baggage_delay_waiting_hours: number;
  baggage_delay_max: number;
  baggage_max: number;
  per_item_limit: number;
  passport_max: number;
  emergency_medical_max: number;
  deductible: number;
}

export interface Policy {
  policy_id: string;
  purchased_on: string;
  sold_through: string;
  trip: {
    destination: string;
    departs_on: string;
    returns_on: string;
    trip_cost: number;
  };
  travelers: string[];
  plan: Plan;
  add_ons: { add_on: string; name: string; effect: string }[];
}

export interface Customer {
  customer_id: string;
  name: string;
  email: string;
  phone: string;
  customer_since: string;
  previous_claims: {
    claim_id: string;
    filed_on: string;
    claim_type: string;
    summary: string;
    outcome: string;
    amount_paid: number;
  }[];
}

export interface Handler {
  handler_id: string;
  name: string;
  role: string;
  can_approve_over_limit: boolean;
}

export interface Step {
  step_id: number;
  thread_id: string;
  kind: "tool_call" | "tool_result" | "message";
  text: string;
  created_at: string;
}

export interface Email {
  email_id: number;
  to_address: string;
  subject: string;
  body: string;
  created_at: string;
}

export interface CustomerNote {
  author: "You" | "UnderCover claims";
  text: string;
  created_at: string;
}

export interface MyClaim {
  claim_id: string;
  summary: string;
  status: string;
  last_update: string;
  payout: number | null;
  reasons: string | null;
  can_reply: boolean;
  notes: CustomerNote[];
  files: string[];
}

export interface Note {
  note_id: number;
  author: "handler" | "customer";
  author_name: string;
  for_customer: boolean;
  text: string;
  created_at: string;
}

export interface HistoryLine {
  event_id: number;
  actor: string;
  actor_name: string;
  text: string;
  created_at: string;
}

export interface FileInfo {
  file_id: string;
  name: string;
  content_type: string;
  size: number;
  uploaded_at: string;
}

export type RunStatus = "todo" | "in_progress" | "done" | "for_handler";

export interface RunItem {
  run_id: string;
  claim_id: string;
  status: RunStatus;
  result: string | null;
  attempts: number;
}

export interface Run {
  run_id: string;
  created_at: string;
  cap: number | null;
  items: RunItem[];
}
