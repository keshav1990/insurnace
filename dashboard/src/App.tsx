import { useEffect, useState } from "react";
import { ClaimPage } from "./ClaimPage";
import { FileClaimPage } from "./FileClaimPage";
import { InstructionsPage } from "./InstructionsPage";
import { MyClaimPage } from "./MyClaimPage";
import { OutboxPage } from "./OutboxPage";
import { QueuePage } from "./QueuePage";
import { useApi } from "./useApi";
import { useHandlerId } from "./useHandlerId";
import { YouAre } from "./YouAre";

function useHash(): string {
  const [hash, setHash] = useState(window.location.hash);
  useEffect(() => {
    const changed = () => {
      setHash(window.location.hash);
    };
    window.addEventListener("hashchange", changed);
    return () => {
      window.removeEventListener("hashchange", changed);
    };
  }, []);
  return hash;
}

function healthText(status: number | undefined, up: boolean): string {
  if (status !== undefined) return "down";
  return up ? "up" : "checking";
}

const TEAM_PAGES = [
  { hash: "#/instructions", label: "Instructions" },
  { hash: "#/outbox", label: "Outbox" },
];

function TeamPage({
  hash,
  handlerId,
}: Readonly<{ hash: string; handlerId: string }>) {
  const claim = /^#\/claims\/([\w-]+)$/.exec(hash);
  if (claim) {
    return (
      <ClaimPage key={claim[1]} claimId={claim[1]} handlerId={handlerId} />
    );
  }
  if (hash === "#/instructions") return <InstructionsPage />;
  if (hash === "#/outbox") return <OutboxPage />;
  return <QueuePage handlerId={handlerId} />;
}

function TeamApp({ hash }: Readonly<{ hash: string }>) {
  const health = useApi<{ status: string }>("/api/health", true);
  const [handlerId, setHandlerId] = useHandlerId();
  const onQueue =
    !hash.startsWith("#/claims/") && !TEAM_PAGES.some((p) => p.hash === hash);
  return (
    <>
      <header className="top">
        <a className="brand" href="#/">
          UnderCover
        </a>
        <span className="tagline">Claims dashboard</span>
        <nav aria-label="Main">
          <a href="#/" aria-current={onQueue ? "page" : undefined}>
            Queue
          </a>
          {TEAM_PAGES.map((page) => (
            <a
              key={page.hash}
              href={page.hash}
              aria-current={hash === page.hash ? "page" : undefined}
            >
              {page.label}
            </a>
          ))}
          <a href="#/file-a-claim">Customer portal</a>
        </nav>
        <YouAre handlerId={handlerId} onChoose={setHandlerId} />
        <span className="health">
          Backend: {healthText(health.status, health.data !== undefined)}
        </span>
      </header>
      <main>
        <TeamPage hash={hash} handlerId={handlerId} />
      </main>
    </>
  );
}

function CustomerApp({ hash }: Readonly<{ hash: string }>) {
  const filing = hash === "#/file-a-claim";
  return (
    <>
      <header className="top">
        <a className="brand" href="#/file-a-claim">
          UnderCover
        </a>
        <span className="tagline">Travel insurance claims</span>
        <nav aria-label="Customer">
          <a href="#/file-a-claim" aria-current={filing ? "page" : undefined}>
            File a claim
          </a>
          <a href="#/my-claim" aria-current={filing ? undefined : "page"}>
            Check a claim
          </a>
        </nav>
      </header>
      <main className="narrow">
        {filing ? (
          <FileClaimPage />
        ) : (
          <MyClaimPage
            key={hash}
            claimId={/^#\/my-claim\/([\w-]+)$/.exec(hash)?.[1] ?? ""}
          />
        )}
      </main>
    </>
  );
}

export function App() {
  const hash = useHash();
  if (hash === "#/file-a-claim" || hash.startsWith("#/my-claim")) {
    return <CustomerApp hash={hash} />;
  }
  return <TeamApp hash={hash} />;
}
