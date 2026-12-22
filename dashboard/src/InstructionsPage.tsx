import { useApi } from "./useApi";

export function InstructionsPage() {
  const { data: queueData } = useApi<{ text: string }>(
    "/api/queue-instructions",
    false,
  );
  const { data: claimData } = useApi<{ text: string }>(
    "/api/instructions",
    false,
  );
  return (
    <>
      <h1>The agent&apos;s instructions</h1>
      <p className="muted">
        What the UnderCover Agent is told before it works each claim. Read only.
      </p>
      <section className="panel">
        <h2>Queue runner</h2>
        {queueData ? (
          <pre className="instructions">{queueData.text}</pre>
        ) : (
          <p className="muted">Loading the instructions</p>
        )}
      </section>
      <section className="panel">
        <h2>Claim working</h2>
        {claimData ? (
          <pre className="instructions">{claimData.text}</pre>
        ) : (
          <p className="muted">Loading the instructions</p>
        )}
      </section>
    </>
  );
}
