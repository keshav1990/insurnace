import { type SubmitEvent, useState } from "react";
import { postJson, problem } from "./api";
import type { Claim } from "./types";

export function HandlerDecisionForm({
  claimId,
  handlerId,
  onDecided,
}: Readonly<{ claimId: string; handlerId: string; onDecided: () => void }>) {
  const [decision, setDecision] = useState("approve");
  const [error, setError] = useState<string>();
  if (!handlerId) {
    return (
      <p className="muted">
        Choose who you are at the top of the page to decide this claim.
      </p>
    );
  }

  const submit = (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    postJson<Claim>(`/api/claims/${claimId}/handler-decision`, {
      handler_id: handlerId,
      decision,
      payout: decision === "approve" ? Number(form.get("payout")) : 0,
      reasons: form.get("reasons"),
      policy_section: form.get("policy_section"),
    }).then(onDecided, (failure: unknown) => {
      setError(problem(failure));
    });
  };

  return (
    <form
      className="form handler-decision"
      aria-label="Your decision"
      onSubmit={submit}
    >
      <h3>Your decision</h3>
      <label>
        Decision
        <select
          value={decision}
          onChange={(event) => {
            setDecision(event.target.value);
          }}
        >
          <option value="approve">Approve</option>
          <option value="decline">Decline</option>
        </select>
      </label>
      {decision === "approve" && (
        <label>
          Payout in US dollars
          <input required name="payout" type="number" min="0.01" step="0.01" />
        </label>
      )}
      <label>
        Reasons
        <textarea required name="reasons" rows={3} />
      </label>
      <label>
        Policy section
        <input required name="policy_section" />
      </label>
      <button type="submit">Record the decision</button>
      {error && (
        <p role="alert" className="alert">
          {error}
        </p>
      )}
    </form>
  );
}
