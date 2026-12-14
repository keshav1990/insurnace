import { type SubmitEvent, useCallback, useEffect, useState } from "react";
import { ApiError, getWithToken, postForm, postJson, problem } from "./api";
import { date, money } from "./format";
import type { MyClaim } from "./types";

const STATUS_BADGES: Record<string, string> = {
  Received: "badge-waiting",
  "Being reviewed": "badge-in_progress",
  "With our claims team": "badge-waiting_for_sign_off",
  "Approved, waiting for a final check": "badge-waiting_for_sign_off",
};

function Alert({ message }: Readonly<{ message: string | undefined }>) {
  if (!message) return null;
  return (
    <p role="alert" className="alert">
      {message}
    </p>
  );
}

function AskForCode({
  claimId,
  note,
  onSent,
}: Readonly<{
  claimId: string;
  note: string | undefined;
  onSent: (claimId: string) => void;
}>) {
  const [error, setError] = useState<string>();
  const submit = (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const claim = (form.get("claim_id") as string).trim().toUpperCase();
    postJson("/api/portal/codes", {
      email: form.get("email"),
      claim_id: claim,
    }).then(
      () => {
        onSent(claim);
      },
      (failure: unknown) => {
        setError(problem(failure));
      },
    );
  };
  return (
    <form
      className="panel form"
      aria-labelledby="check-heading"
      onSubmit={submit}
    >
      <h1 id="check-heading">Check a claim</h1>
      {note && <p className="muted">{note}</p>}
      <label>
        Email on the policy
        <input required name="email" type="email" />
      </label>
      <label>
        Claim code
        <input required name="claim_id" defaultValue={claimId} />
      </label>
      <button type="submit">Email me a code</button>
      <Alert message={error} />
    </form>
  );
}

function EnterCode({
  claimId,
  onOpened,
  onStartAgain,
}: Readonly<{
  claimId: string;
  onOpened: (token: string) => void;
  onStartAgain: () => void;
}>) {
  const [error, setError] = useState<string>();
  const submit = (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();
    const code = new FormData(event.currentTarget).get("code");
    postJson<{ token: string }>("/api/portal/sessions", {
      claim_id: claimId,
      code,
    }).then(
      (session) => {
        onOpened(session.token);
      },
      (failure: unknown) => {
        setError(problem(failure));
      },
    );
  };
  return (
    <form
      className="panel form"
      aria-labelledby="code-heading"
      onSubmit={submit}
    >
      <h1 id="code-heading">Enter your code</h1>
      <p className="muted">
        If those details match a claim, we&apos;ve emailed a 6-digit code to the
        address on the policy. It works once, for 10 minutes.
      </p>
      <label>
        Code
        <input
          required
          name="code"
          inputMode="numeric"
          autoComplete="one-time-code"
          pattern="\d{6}"
        />
      </label>
      <button type="submit">Open my claim</button>
      <button type="button" className="link-button" onClick={onStartAgain}>
        Ask for a new code
      </button>
      <Alert message={error} />
    </form>
  );
}

function Outcome({ claim }: Readonly<{ claim: MyClaim }>) {
  return (
    <>
      {claim.payout !== null && (
        <p>
          We&apos;ve paid you{" "}
          <span className="mono">{money(claim.payout)}</span>.
        </p>
      )}
      {claim.reasons && <p>{claim.reasons}</p>}
    </>
  );
}

function Notes({ claim }: Readonly<{ claim: MyClaim }>) {
  return (
    <section className="panel" aria-labelledby="notes-heading">
      <h2 id="notes-heading">Notes</h2>
      {claim.notes.length === 0 && <p className="muted">No notes yet</p>}
      {claim.notes.map((note) => (
        <article key={`${note.created_at}-${note.text}`} className="note">
          <p className="muted">
            {note.author}, {date(note.created_at)}
          </p>
          <p className="note-text">{note.text}</p>
        </article>
      ))}
    </section>
  );
}

function Respond({
  token,
  onChanged,
}: Readonly<{ token: string; onChanged: (claim: MyClaim) => void }>) {
  const [error, setError] = useState<string>();
  const [files, setFiles] = useState<File[]>([]);
  const headers = { Authorization: `Bearer ${token}` };
  const done = (form: HTMLFormElement) => (claim: MyClaim) => {
    form.reset();
    setError(undefined);
    onChanged(claim);
  };
  const failed = (failure: unknown) => {
    setError(problem(failure));
  };
  const reply = (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();
    const text = new FormData(event.currentTarget).get("text");
    postJson<MyClaim>("/api/portal/replies", { text }, headers).then(
      done(event.currentTarget),
      failed,
    );
  };
  const upload = (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();
    const body = new FormData();
    for (const file of files) body.append("files", file);
    postForm<MyClaim>("/api/portal/files", body, headers).then(
      done(event.currentTarget),
      failed,
    );
  };
  return (
    <section className="panel" aria-labelledby="respond-heading">
      <h2 id="respond-heading">Reply to us</h2>
      <form className="form" aria-label="Reply" onSubmit={reply}>
        <label>
          Your reply
          <textarea required name="text" rows={3} />
        </label>
        <button type="submit">Send the reply</button>
      </form>
      <form className="form" aria-label="Upload" onSubmit={upload}>
        <label>
          More documents (PDF, JPG or PNG)
          <input
            required
            multiple
            type="file"
            accept=".pdf,.jpg,.jpeg,.png"
            onChange={(event) => {
              setFiles(Array.from(event.target.files ?? []));
            }}
          />
        </label>
        <button type="submit">Upload</button>
      </form>
      <Alert message={error} />
    </section>
  );
}

function ClaimView({
  token,
  onEnded,
}: Readonly<{ token: string; onEnded: () => void }>) {
  const [claim, setClaim] = useState<MyClaim>();
  const load = useCallback(() => {
    getWithToken<MyClaim>("/api/portal/claim", token).then(
      setClaim,
      (failure: unknown) => {
        if (failure instanceof ApiError && failure.status === 401) onEnded();
      },
    );
  }, [token, onEnded]);
  useEffect(load, [load]);

  if (!claim) return <p className="muted">Loading your claim</p>;
  return (
    <>
      <section className="panel" aria-labelledby="claim-heading">
        <header className="claim-header">
          <h1 id="claim-heading" className="mono">
            {claim.claim_id}
          </h1>
          <span
            className={`badge ${STATUS_BADGES[claim.status] ?? "badge-decided"}`}
          >
            {claim.status}
          </span>
        </header>
        <p className="lead">{claim.summary}</p>
        <p className="muted">Last update {date(claim.last_update)}</p>
        <Outcome claim={claim} />
        {claim.files.length > 0 && (
          <p className="muted">Your files: {claim.files.join(", ")}</p>
        )}
      </section>
      <Notes claim={claim} />
      {claim.can_reply && <Respond token={token} onChanged={setClaim} />}
    </>
  );
}

export function MyClaimPage({ claimId }: Readonly<{ claimId: string }>) {
  const [sentFor, setSentFor] = useState<string>();
  const [token, setToken] = useState<string>();
  const [note, setNote] = useState<string>();
  const ended = useCallback(() => {
    setToken(undefined);
    setSentFor(undefined);
    setNote("Your session has ended. Ask for a new code.");
  }, []);

  if (token) return <ClaimView token={token} onEnded={ended} />;
  if (sentFor) {
    return (
      <EnterCode
        claimId={sentFor}
        onOpened={setToken}
        onStartAgain={() => {
          setSentFor(undefined);
        }}
      />
    );
  }
  return <AskForCode claimId={claimId} note={note} onSent={setSentFor} />;
}
