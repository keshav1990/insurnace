"""The shapes of the backend's records, requests and responses."""

from datetime import date
from typing import Annotated, Literal

from fastapi import UploadFile
from pydantic import BaseModel, Field, StringConstraints

RunStatus = Literal["todo", "in_progress", "done", "for_handler"]

State = Literal["waiting", "in_progress", "waiting_for_sign_off", "decided"]
Verdict = Literal["approve", "decline", "refer"]
StepKind = Literal["tool_call", "tool_result", "message"]
ClaimType = Literal[
    "baggage",
    "baggage_delay",
    "emergency_medical",
    "passport",
    "trip_cancellation",
    "trip_delay",
    "trip_interruption",
]
Category = Literal[
    "accommodation",
    "clothing",
    "document_fees",
    "electronics",
    "luggage",
    "meals",
    "medical",
    "other",
    "personal_item",
    "rebooking",
    "toiletries",
    "transport",
    "trip_cost",
]
Line = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
]
Paragraph = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)
]


class Item(BaseModel):
    description: str
    category: str
    amount: float


class Document(BaseModel):
    name: str
    type: str
    content: str


class Decision(BaseModel):
    decision: Verdict
    payout: float
    reasons: str
    policy_section: str
    decided_at: str


class SignOff(BaseModel):
    handler_id: str
    handler_name: str
    signed_off_at: str


class Payment(BaseModel):
    amount: float
    paid_at: str


class ClaimSummary(BaseModel):
    claim_id: str
    summary: str
    claim_type: str
    submitted_on: str
    amount_claimed: float
    state: State
    decision: Verdict | None
    payout: float | None
    assigned_to: str | None


class Claim(BaseModel):
    claim_id: str
    policy_id: str
    customer_id: str
    claim_type: str
    submitted_on: str
    incident_date: str
    incident_location: str
    summary: str
    story: str
    items: list[Item]
    amount_claimed: float
    documents: list[Document]
    state: State
    decision: Decision | None
    sign_off: SignOff | None
    payment: Payment | None
    assigned_to: str | None


class Trip(BaseModel):
    destination: str
    departs_on: str
    returns_on: str
    trip_cost: float


class Plan(BaseModel):
    plan: str
    name: str
    trip_cancellation_max: float
    trip_delay_waiting_hours: int
    trip_delay_max: float
    baggage_delay_waiting_hours: int
    baggage_delay_max: float
    baggage_max: float
    per_item_limit: float
    passport_max: float
    emergency_medical_max: float
    deductible: float


class AddOn(BaseModel):
    add_on: str
    name: str
    effect: str
    electronics_per_item_limit: float | None = None


class Policy(BaseModel):
    policy_id: str
    customer_id: str
    purchased_on: str
    cover_starts_on: str
    cover_ends_on: str
    sold_through: str
    trip: Trip
    travelers: list[str]
    status: str
    plan: Plan
    add_ons: list[AddOn]
    deductible_applies_to: list[str]


class Address(BaseModel):
    street: str
    city: str
    state: str
    zip: str


class PreviousClaim(BaseModel):
    claim_id: str
    filed_on: str
    incident_date: str
    claim_type: str
    summary: str
    outcome: str
    amount_paid: float


class Customer(BaseModel):
    customer_id: str
    name: str
    email: str
    phone: str
    date_of_birth: str
    address: Address
    customer_since: str
    previous_claims: list[PreviousClaim]


class Handler(BaseModel):
    handler_id: str
    name: str
    role: str
    email: str
    can_approve_over_limit: bool


class Text(BaseModel):
    text: str


class Step(BaseModel):
    step_id: int
    thread_id: str
    kind: StepKind
    text: str
    created_at: str


class StepIn(BaseModel):
    thread_id: str = Field(min_length=1)
    kind: StepKind
    text: str


class DecisionIn(BaseModel):
    decision: Verdict
    payout: float = Field(ge=0)
    reasons: str = Field(min_length=1)
    policy_section: str = Field(min_length=1)


class PaymentIn(BaseModel):
    amount: float = Field(gt=0)


class SignOffIn(BaseModel):
    handler_id: str


class ItemIn(BaseModel):
    description: Line
    category: Category
    amount: float = Field(gt=0, le=1_000_000)


class ClaimForm(BaseModel):
    policy_id: Line
    email: Line
    claim_type: ClaimType
    incident_date: date
    incident_location: Line
    summary: Line
    story: Paragraph
    items: str
    files: list[UploadFile]


class Filed(BaseModel):
    claim_id: str


class CodeRequest(BaseModel):
    email: Line
    claim_id: Line


class CodeSent(BaseModel):
    message: str


class SessionRequest(BaseModel):
    claim_id: Line
    code: Line


class CustomerSession(BaseModel):
    token: str
    expires_at: str


class CustomerNote(BaseModel):
    author: Literal["You", "UnderCover claims"]
    text: str
    created_at: str


class MyClaim(BaseModel):
    claim_id: str
    summary: str
    status: str
    last_update: str
    payout: float | None
    reasons: str | None
    can_reply: bool
    notes: list[CustomerNote]
    files: list[str]


class ReplyIn(BaseModel):
    text: Paragraph


class FileInfo(BaseModel):
    file_id: str
    name: str
    content_type: str
    size: int
    uploaded_at: str


class Note(BaseModel):
    note_id: int
    author: Literal["handler", "customer"]
    author_name: str
    for_customer: bool
    text: str
    created_at: str


class NoteIn(BaseModel):
    handler_id: str
    for_customer: bool
    text: Paragraph


class HistoryLine(BaseModel):
    event_id: int
    actor: str
    actor_name: str
    text: str
    created_at: str


class AssignmentIn(BaseModel):
    handler_id: str
    by_handler_id: str


class HandlerDecisionIn(BaseModel):
    handler_id: str
    decision: Literal["approve", "decline"]
    payout: float = Field(ge=0)
    reasons: Paragraph
    policy_section: Line


class Email(BaseModel):
    email_id: int
    to_address: str
    subject: str
    body: str
    created_at: str


class ManualIndex(BaseModel):
    id: str
    title: str


class ManualSection(BaseModel):
    id: str
    title: str
    text: str


class RunItem(BaseModel):
    run_id: str
    claim_id: str
    status: RunStatus
    result: str | None
    attempts: int


class RunIn(BaseModel):
    cap: int | None


class RunItemsIn(BaseModel):
    claim_ids: list[str]


class RunItemUpdate(BaseModel):
    status: RunStatus
    result: str | None
    attempts: int


class Run(BaseModel):
    run_id: str
    created_at: str
    cap: int | None
    items: list[RunItem]
