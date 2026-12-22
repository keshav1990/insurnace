"""The UnderCover Agent's tools, each bound to the one claim the agent is working."""

from typing import Literal

import httpx
from langchain_core.tools import BaseTool, tool

from agent.privacy import Masker


def outcome(response: httpx.Response, done: str) -> str:
    """Describe the result of a decision or a payment, refusals included."""
    if response.is_success:
        return f"{done} The claim is now {response.json()['state']}."
    return f"Refused: {response.json()['detail']}"


def make_tools(client: httpx.Client, claim_id: str) -> list[BaseTool]:
    """Return the agent's tools for one claim; none of them takes a claim id.

    Personal details are masked before the agent reads them and put back in the
    reasons it records.
    """
    path = f"/api/claims/{claim_id}"
    masker = Masker()

    @tool
    def get_claim() -> str:
        """Get the claim: the customer's story, the items claimed and the documents."""
        return masker.mask_json(client.get(path).raise_for_status().json())

    @tool
    def get_policy() -> str:
        """Get the policy: cover dates, trip, travelers, plan limits and add-ons."""
        return masker.mask_json(client.get(f"{path}/policy").raise_for_status().json())

    @tool
    def get_claim_history() -> str:
        """Get the customer's earlier claims with UnderCover."""
        customer = client.get(f"{path}/customer").raise_for_status().json()
        return masker.mask_json(
            {"name": customer["name"], "previous_claims": customer["previous_claims"]}
        )

    @tool
    def get_policy_wording() -> str:
        """Get the policy wording, the contract that every decision follows."""
        return client.get("/api/policy-wording").raise_for_status().json()["text"]

    @tool(parse_docstring=True)
    def record_decision(
        decision: Literal["approve", "decline", "refer"],
        payout: float,
        reasons: str,
        policy_section: str,
    ) -> str:
        """Record your decision on the claim.

        Args:
            decision: approve, decline or refer.
            payout: The amount to pay in US dollars, or 0 for a decline or a
                referral.
            reasons: Two or three sentences explaining the decision.
            policy_section: The section of the policy wording the decision
                rests on, such as "5. Baggage and Personal Effects".
        """
        response = client.post(
            f"{path}/decision",
            json={
                "decision": decision,
                "payout": payout,
                "reasons": masker.unmask(reasons),
                "policy_section": policy_section,
            },
        )
        return outcome(response, "Decision recorded.")

    @tool
    def pay_claim(amount: float) -> str:
        """Pay the approved payout, in US dollars."""
        response = client.post(f"{path}/payment", json={"amount": amount})
        return outcome(response, f"Paid ${amount:,.2f}.")

    @tool(parse_docstring=True)
    def get_manual_section(section: str) -> str:
        """Get a section of the claims handling manual.

        Args:
            section: The section number, e.g. "7" for Interpretation notes
                or "9" for Repeat claims.
        """
        return (
            client.get(f"/api/claims-manual/{section}")
            .raise_for_status()
            .json()["text"]
        )

    return [
        get_claim,
        get_policy,
        get_claim_history,
        get_policy_wording,
        record_decision,
        pay_claim,
        get_manual_section,
    ]
