import { date } from "./format";
import type { Email } from "./types";
import { useApi } from "./useApi";

export function OutboxPage() {
  const { data: emails } = useApi<Email[]>("/api/outbox", true);
  return (
    <>
      <h1>Outbox</h1>
      <p className="muted">
        The emails we&apos;ve sent customers, newest first. They wait here
        instead of being sent.
      </p>
      {emails?.length === 0 && <p className="muted">No emails yet</p>}
      {emails?.map((email) => (
        <article key={email.email_id} className="panel email">
          <h2>{email.subject}</h2>
          <p className="muted">
            To <span className="mono">{email.to_address}</span>,{" "}
            {date(email.created_at)}
          </p>
          <p className="email-body">{email.body}</p>
        </article>
      ))}
    </>
  );
}
