import { useState } from "react";
import {
  date,
  money,
  STATE_LABELS,
  STATES,
  VERDICT_LABELS,
  words,
} from "./format";
import { StateBadge } from "./StateBadge";
import type { ClaimSummary, Handler, Run, RunStatus } from "./types";
import { useApi } from "./useApi";

const RUN_STATUS_LABELS: Record<RunStatus, string> = {
  todo: "To do",
  in_progress: "In progress",
  done: "Done",
  for_handler: "For handler",
};

function decisionText(claim: ClaimSummary): string {
  if (claim.decision === null) return "";
  const label = VERDICT_LABELS[claim.decision];
  return claim.decision === "approve" && claim.payout !== null
    ? `${label} ${money(claim.payout)}`
    : label;
}

export function QueuePage({ handlerId }: Readonly<{ handlerId: string }>) {
  const { data: claims, status } = useApi<ClaimSummary[]>("/api/claims", true);
  const { data: handlers } = useApi<Handler[]>("/api/handlers", false);
  const { data: currentRun } = useApi<Run>("/api/runs/current", true);
  const [mine, setMine] = useState(false);
  if (!claims) {
    return (
      <p className="muted">
        {status === undefined
          ? "Loading the queue"
          : "The queue could not be loaded"}
      </p>
    );
  }
  const shown =
    mine && handlerId
      ? claims.filter((claim) => claim.assigned_to === handlerId)
      : claims;
  return (
    <>
      <h1>Claims queue</h1>
      <section className="tiles" aria-label="Claims by state">
        {STATES.map((state) => (
          <div key={state} className={`tile tile-${state}`}>
            <span className="tile-count">
              {claims.filter((c) => c.state === state).length}
            </span>
            <span className="tile-label">{STATE_LABELS[state]}</span>
          </div>
        ))}
      </section>
      <div className="filters" role="group" aria-label="Show">
        <button
          type="button"
          aria-pressed={!mine}
          onClick={() => {
            setMine(false);
          }}
        >
          All claims
        </button>
        <button
          type="button"
          aria-pressed={mine}
          disabled={!handlerId}
          onClick={() => {
            setMine(true);
          }}
        >
          Mine
        </button>
      </div>
      <section className="panel">
        <table>
          <thead>
            <tr>
              <th>Claim</th>
              <th>Summary</th>
              <th>Type</th>
              <th>Submitted</th>
              <th className="number">Claimed</th>
              <th>State</th>
              <th>Decision</th>
              <th>Assigned to</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((claim) => (
              <tr key={claim.claim_id}>
                <td>
                  <a className="mono" href={`#/claims/${claim.claim_id}`}>
                    {claim.claim_id}
                  </a>
                </td>
                <td>{claim.summary}</td>
                <td>{words(claim.claim_type)}</td>
                <td className="mono">{date(claim.submitted_on)}</td>
                <td className="number">{money(claim.amount_claimed)}</td>
                <td>
                  <StateBadge state={claim.state} />
                </td>
                <td className="mono">{decisionText(claim)}</td>
                <td>
                  {handlers?.find((h) => h.handler_id === claim.assigned_to)
                    ?.name ?? ""}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
      {currentRun && (
        <section className="panel" aria-label="Current run">
          <h2>Current run</h2>
          <table>
            <thead>
              <tr>
                <th>Claim</th>
                <th>Status</th>
                <th>Result</th>
                <th className="number">Attempts</th>
              </tr>
            </thead>
            <tbody>
              {currentRun.items.map((item) => (
                <tr key={item.claim_id}>
                  <td>
                    <a className="mono" href={`#/claims/${item.claim_id}`}>
                      {item.claim_id}
                    </a>
                  </td>
                  <td>
                    <span className={`run-status run-status-${item.status}`}>
                      {RUN_STATUS_LABELS[item.status]}
                    </span>
                  </td>
                  <td className="mono">{item.result ?? ""}</td>
                  <td className="number">{item.attempts}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
    </>
  );
}
