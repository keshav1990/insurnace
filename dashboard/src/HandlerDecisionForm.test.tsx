import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { HandlerDecisionForm } from "./HandlerDecisionForm";
import { CLAIM, stubApi } from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function fill(label: string, value: string) {
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
}

it("approves a referred claim as the handler", async () => {
  const fetchMock = stubApi({
    "POST /api/claims/CLM-1001/handler-decision": CLAIM,
  });
  const onDecided = vi.fn();
  render(
    <HandlerDecisionForm
      claimId="CLM-1001"
      handlerId="HND-01"
      onDecided={onDecided}
    />,
  );
  fill("Payout in US dollars", "420");
  fill("Reasons", "The bill checks out.");
  fill("Policy section", "3. Trip Delay");
  fireEvent.submit(screen.getByRole("form", { name: "Your decision" }));
  await waitFor(() => {
    expect(onDecided).toHaveBeenCalled();
  });
  expect(fetchMock).toHaveBeenCalledWith(
    "/api/claims/CLM-1001/handler-decision",
    expect.objectContaining({
      body: JSON.stringify({
        handler_id: "HND-01",
        decision: "approve",
        payout: 420,
        reasons: "The bill checks out.",
        policy_section: "3. Trip Delay",
      }),
    }),
  );
});

it("declines with no payout, and shows a refusal", async () => {
  const fetchMock = vi
    .fn()
    .mockResolvedValue(
      Response.json(
        { detail: "Claim CLM-1001 isn't referred" },
        { status: 409 },
      ),
    );
  vi.stubGlobal("fetch", fetchMock);
  render(
    <HandlerDecisionForm
      claimId="CLM-1001"
      handlerId="HND-01"
      onDecided={vi.fn()}
    />,
  );
  fill("Decision", "decline");
  expect(screen.queryByLabelText("Payout in US dollars")).toBeNull();
  fill("Reasons", "Not covered.");
  fill("Policy section", "9. Exclusions");
  fireEvent.submit(screen.getByRole("form", { name: "Your decision" }));
  expect((await screen.findByRole("alert")).textContent).toBe(
    "Claim CLM-1001 isn't referred",
  );
  const init = fetchMock.mock.calls[0][1] as RequestInit;
  expect(JSON.parse(init.body as string)).toMatchObject({
    decision: "decline",
    payout: 0,
  });
});

it("asks who you are first", () => {
  render(
    <HandlerDecisionForm claimId="CLM-1001" handlerId="" onDecided={vi.fn()} />,
  );
  expect(
    screen.getByText(
      "Choose who you are at the top of the page to decide this claim.",
    ),
  ).toBeDefined();
});
