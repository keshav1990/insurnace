import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { QueuePage } from "./QueuePage";
import { CURRENT_RUN, HANDLERS, stubApi, SUMMARIES } from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("lists the claims with their states and decisions", async () => {
  stubApi({ "/api/claims": SUMMARIES });
  render(<QueuePage handlerId="" />);
  const rows = await screen.findAllByRole("row");
  expect(rows).toHaveLength(5);
  const sign_off = within(rows[3]);
  expect(
    sign_off.getByRole("link", { name: "CLM-1008" }).getAttribute("href"),
  ).toBe("#/claims/CLM-1008");
  expect(sign_off.getByText("Waiting for sign-off")).toBeDefined();
  expect(sign_off.getByText("Approved $1,250.00")).toBeDefined();
  expect(sign_off.getByText("$2,440.00")).toBeDefined();
  expect(sign_off.getByText("Trip cancellation")).toBeDefined();
  expect(sign_off.getByText("Jun 29, 2026")).toBeDefined();
  expect(within(rows[4]).getByText("Declined")).toBeDefined();
});

it("counts the claims in each state", async () => {
  stubApi({ "/api/claims": SUMMARIES });
  render(<QueuePage handlerId="" />);
  const tiles = await screen.findByRole("region", { name: "Claims by state" });
  expect(tiles.textContent).toBe(
    "1Waiting0In progress1Waiting for sign-off2Decided",
  );
});

it("says when the queue cannot be loaded", async () => {
  stubApi({});
  render(<QueuePage handlerId="" />);
  expect(
    await screen.findByText("The queue could not be loaded"),
  ).toBeDefined();
});

it("shows who each claim is assigned to, and only mine", async () => {
  stubApi({
    "/api/claims": SUMMARIES.map((claim) =>
      claim.claim_id === "CLM-1008"
        ? { ...claim, assigned_to: "HND-01" }
        : claim,
    ),
    "/api/handlers": HANDLERS,
  });
  render(<QueuePage handlerId="HND-01" />);
  expect(await screen.findByText("Dana Whitfield")).toBeDefined();
  expect(screen.getAllByRole("row")).toHaveLength(5);
  fireEvent.click(screen.getByRole("button", { name: "Mine" }));
  const rows = screen.getAllByRole("row");
  expect(rows).toHaveLength(2);
  expect(within(rows[1]).getByText("CLM-1008")).toBeDefined();
  fireEvent.click(screen.getByRole("button", { name: "All claims" }));
  expect(screen.getAllByRole("row")).toHaveLength(5);
});

it("offers Mine only once you've said who you are", async () => {
  stubApi({ "/api/claims": SUMMARIES });
  render(<QueuePage handlerId="" />);
  const mine = await screen.findByRole("button", { name: "Mine" });
  expect(mine.hasAttribute("disabled")).toBe(true);
});

it("shows the current run table when a run exists", async () => {
  stubApi({
    "/api/claims": SUMMARIES,
    "/api/runs/current": CURRENT_RUN,
  });
  render(<QueuePage handlerId="" />);
  const region = await screen.findByRole("region", { name: "Current run" });
  expect(within(region).getByText("CLM-1001")).toBeDefined();
  expect(within(region).getByText("Done")).toBeDefined();
  expect(within(region).getByText("approve $420.00")).toBeDefined();
});

it("hides the current run section when no run exists", async () => {
  stubApi({ "/api/claims": SUMMARIES });
  render(<QueuePage handlerId="" />);
  await screen.findAllByRole("row");
  expect(screen.queryByRole("region", { name: "Current run" })).toBeNull();
});
