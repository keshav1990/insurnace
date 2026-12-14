import { type SubmitEvent, useState } from "react";
import { postJson, problem } from "./api";
import { dateTime } from "./format";
import type { Claim, FileInfo, Handler, HistoryLine, Note } from "./types";
import { useApi } from "./useApi";

function noteKind(note: Note): string {
  if (note.author === "customer") return "From the customer";
  return note.for_customer ? "To the customer" : "Internal";
}

export function NotesPanel({
  claimId,
  handlerId,
}: Readonly<{ claimId: string; handlerId: string }>) {
  const url = `/api/claims/${claimId}/notes`;
  const notes = useApi<Note[]>(url, true);
  const [error, setError] = useState<string>();

  const submit = (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    postJson<Note[]>(url, {
      handler_id: handlerId,
      for_customer: data.get("for_customer") === "on",
      text: data.get("text"),
    }).then(
      () => {
        form.reset();
        setError(undefined);
        notes.reload();
      },
      (failure: unknown) => {
        setError(problem(failure));
      },
    );
  };

  return (
    <section className="panel" aria-labelledby="notes-heading">
      <h2 id="notes-heading">Notes</h2>
      {notes.data?.length === 0 && <p className="muted">No notes yet</p>}
      {notes.data?.map((note) => (
        <article key={note.note_id} className="note">
          <p className="muted">
            {note.author_name}, {dateTime(note.created_at)}{" "}
            <span className="tag">{noteKind(note)}</span>
          </p>
          <p className="note-text">{note.text}</p>
        </article>
      ))}
      {handlerId ? (
        <form className="note-form" aria-label="Add a note" onSubmit={submit}>
          <label>
            New note
            <textarea required name="text" rows={3} />
          </label>
          <label className="check">
            <input type="checkbox" name="for_customer" />
            Send to the customer
          </label>
          <button type="submit">Add the note</button>
          {error && (
            <p role="alert" className="alert">
              {error}
            </p>
          )}
        </form>
      ) : (
        <p className="muted">
          Choose who you are at the top of the page to write a note.
        </p>
      )}
    </section>
  );
}

export function HistoryPanel({ claimId }: Readonly<{ claimId: string }>) {
  const { data: lines } = useApi<HistoryLine[]>(
    `/api/claims/${claimId}/history`,
    true,
  );
  return (
    <section className="panel" aria-labelledby="history-heading">
      <h2 id="history-heading">History</h2>
      {lines?.length === 0 && <p className="muted">Nothing yet</p>}
      {lines && lines.length > 0 && (
        <table className="timeline">
          <thead>
            <tr>
              <th>When</th>
              <th>Who</th>
              <th>What</th>
            </tr>
          </thead>
          <tbody>
            {lines.map((line) => (
              <tr key={line.event_id}>
                <td className="muted">{dateTime(line.created_at)}</td>
                <td>{line.actor_name}</td>
                <td>{line.text}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}

function size(bytes: number): string {
  return bytes < 1024 * 1024
    ? `${Math.ceil(bytes / 1024).toString()} KB`
    : `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

export function FilesPanel({ claimId }: Readonly<{ claimId: string }>) {
  const url = `/api/claims/${claimId}/files`;
  const { data: files } = useApi<FileInfo[]>(url, true);
  if (!files?.length) return null;
  return (
    <section className="panel" aria-labelledby="files-heading">
      <h2 id="files-heading">Files from the customer</h2>
      <ul className="files">
        {files.map((file) => (
          <li key={file.file_id}>
            <a href={`${url}/${file.file_id}`} target="_blank" rel="noreferrer">
              {file.name}
            </a>{" "}
            <span className="muted">
              {size(file.size)}, {dateTime(file.uploaded_at)}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}

export function AssignmentPanel({
  claim,
  handlerId,
  onChanged,
}: Readonly<{ claim: Claim; handlerId: string; onChanged: () => void }>) {
  const { data: handlers } = useApi<Handler[]>("/api/handlers", false);
  const [failed, setFailed] = useState(false);
  const reassign = (next: string) => {
    postJson<Claim>(`/api/claims/${claim.claim_id}/assignment`, {
      handler_id: next,
      by_handler_id: handlerId,
    }).then(onChanged, () => {
      setFailed(true);
    });
  };
  return (
    <section className="panel picker" aria-labelledby="assigned-heading">
      <h2 id="assigned-heading">Assigned to</h2>
      <select
        aria-label="Assigned to"
        value={claim.assigned_to ?? ""}
        disabled={!handlerId}
        onChange={(event) => {
          reassign(event.target.value);
        }}
      >
        <option value="" disabled>
          Not assigned
        </option>
        {handlers?.map((h) => (
          <option key={h.handler_id} value={h.handler_id}>
            {h.name}
          </option>
        ))}
      </select>
      {!handlerId && (
        <p className="muted">Choose who you are to reassign the claim.</p>
      )}
      {failed && (
        <p role="alert" className="alert">
          The claim could not be reassigned.
        </p>
      )}
    </section>
  );
}
