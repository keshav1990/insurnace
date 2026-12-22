"""Work the claims queue: uv run -m agent [--cap N] [CLM-XXXX ...]"""

import sys
import uuid

from langchain_core.language_models import BaseChatModel

from agent.main import backend, run


def _run_claim(claim_id: str, llm: BaseChatModel | None = None) -> None:
    """Run the agent on one claim without printing."""
    run(claim_id, f"{claim_id}-{uuid.uuid4().hex[:8]}", llm)


def work(claim_id: str, llm: BaseChatModel | None = None) -> None:
    """Work one claim and print where it ended up."""
    _run_claim(claim_id, llm)
    with backend() as client:
        claim = client.get(f"/api/claims/{claim_id}").raise_for_status().json()
    decision = claim["decision"]
    if decision is None:
        print(f"{claim_id}: no decision recorded, the claim is {claim['state']}")
    else:
        print(
            f"{claim_id}: {decision['decision']} ${decision['payout']:,.2f},"
            f" the claim is {claim['state']}"
        )


def parse_args(args: list[str]) -> tuple[int | None, list[str]]:
    """Parse [--cap N] [CLM-XXXX ...] from argv."""
    if args and args[0] == "--cap":
        return int(args[1]), []
    return None, args


def _update_item(
    run_id: str,
    claim_id: str,
    status: str,
    result: str | None = None,
    attempts: int = 0,
) -> None:
    with backend() as client:
        client.put(
            f"/api/runs/{run_id}/items/{claim_id}",
            json={"status": status, "result": result, "attempts": attempts},
        ).raise_for_status()


def _record_done(run_id: str, claim_id: str, claim: dict, attempt: int) -> None:
    decision = claim["decision"]
    result = (
        f"{decision['decision']} ${decision['payout']:,.2f}"
        if decision
        else "no decision"
    )
    _update_item(run_id, claim_id, "done", result=result, attempts=attempt)


def _work_with_retry(run_id: str, claim_id: str, llm: BaseChatModel | None) -> None:
    """Work a claim with up to two attempts; on second failure mark for_handler."""
    for attempt in range(1, 3):
        _update_item(run_id, claim_id, "in_progress", attempts=attempt)
        try:
            _run_claim(claim_id, llm)
        except Exception as exc:
            with backend() as client:
                claim = client.get(f"/api/claims/{claim_id}").raise_for_status().json()
            if claim["decision"] is not None:
                _record_done(run_id, claim_id, claim, attempt)
                return
            if attempt == 1:
                with backend() as client:
                    client.post(f"/api/claims/{claim_id}/reset").raise_for_status()
                _update_item(run_id, claim_id, "todo", attempts=attempt)
                continue
            _update_item(
                run_id,
                claim_id,
                "for_handler",
                result=f"Failed twice: {exc}",
                attempts=attempt,
            )
            return
        with backend() as client:
            claim = client.get(f"/api/claims/{claim_id}").raise_for_status().json()
        _record_done(run_id, claim_id, claim, attempt)
        return


def main(args: list[str], llm: BaseChatModel | None = None) -> None:
    """Work the given claims, or every waiting claim with an optional cap."""
    cap, claim_ids = parse_args(args)
    if claim_ids:
        for cid in claim_ids:
            work(cid, llm)
        return
    with backend() as client:
        waiting = [
            c["claim_id"]
            for c in client.get("/api/claims").raise_for_status().json()
            if c["state"] == "waiting"
        ]
    batch = waiting[:cap] if cap else waiting
    if not batch:
        print("No waiting claims.")
        return
    with backend() as client:
        run_resp = client.post("/api/runs", json={"cap": cap}).raise_for_status().json()
        run_id = run_resp["run_id"]
        client.post(
            f"/api/runs/{run_id}/items", json={"claim_ids": batch}
        ).raise_for_status()
    results = []
    for claim_id in batch:
        _work_with_retry(run_id, claim_id, llm)
        with backend() as client:
            claim = client.get(f"/api/claims/{claim_id}").raise_for_status().json()
        decision = claim["decision"]
        result = (
            f"{decision['decision']} ${decision['payout']:,.2f}"
            if decision
            else "no decision"
        )
        results.append(f"{claim_id}: {result}, the claim is {claim['state']}")
    with backend() as client:
        items = client.get(f"/api/runs/{run_id}/items").raise_for_status().json()
    remaining = [i["claim_id"] for i in items if i["status"] == "todo"]
    for claim_id in remaining:
        _work_with_retry(run_id, claim_id, llm)
    for line in results:
        print(line)
    print(f"Run {run_id}: {len(results)} claim(s).")


if __name__ == "__main__":
    main(sys.argv[1:])
