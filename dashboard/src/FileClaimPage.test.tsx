import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { FileClaimPage } from "./FileClaimPage";
import { stubApi } from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function fill(label: string, value: string) {
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
}

function fillTheForm() {
  fill("Policy number", "POL-2001");
  fill("Email on the policy", "maya.patel@example.com");
  fill("Date it happened", "2026-06-18");
  fill("Where it happened", "Rome, Italy");
  fill("In one line, what happened", "Flight home canceled");
  fill("What happened", "My flight home was canceled.");
  fill("Item", "Airport hotel");
  fill("Amount in US dollars", "245");
  fireEvent.change(screen.getByLabelText(/^Receipts and documents/), {
    target: { files: [new File(["%PDF-1.7"], "receipt.pdf")] },
  });
}

it("files a claim and shows its code", async () => {
  const fetchMock = stubApi({
    "POST /api/portal/claims": { claim_id: "CLM-1026" },
  });
  render(<FileClaimPage />);
  fillTheForm();
  fireEvent.click(screen.getByRole("button", { name: "Add an item" }));
  const [, second] = screen.getAllByLabelText("Item");
  fireEvent.change(second, { target: { value: "Dinner" } });
  fireEvent.change(screen.getAllByLabelText("Category")[1], {
    target: { value: "meals" },
  });
  fireEvent.change(screen.getAllByLabelText("Amount in US dollars")[1], {
    target: { value: "175.5" },
  });
  fireEvent.submit(screen.getByRole("form", { name: "File a claim" }));

  expect(await screen.findByText("CLM-1026")).toBeDefined();
  expect(
    screen.getByRole("link", { name: "Check your claim" }).getAttribute("href"),
  ).toBe("#/my-claim/CLM-1026");
  const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
  expect(url).toBe("/api/portal/claims");
  const body = init.body as FormData;
  expect(body.get("policy_id")).toBe("POL-2001");
  expect(body.get("claim_type")).toBe("trip_delay");
  expect(JSON.parse(body.get("items") as string)).toEqual([
    { description: "Airport hotel", category: "other", amount: 245 },
    { description: "Dinner", category: "meals", amount: 175.5 },
  ]);
  expect((body.get("files") as File).name).toBe("receipt.pdf");
});

it("removes an item", () => {
  render(<FileClaimPage />);
  expect(screen.queryByRole("button", { name: "Remove" })).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Add an item" }));
  fireEvent.change(screen.getAllByLabelText("Item")[1], {
    target: { value: "Taxi" },
  });
  fireEvent.click(screen.getAllByRole("button", { name: "Remove" })[0]);
  const [left] = screen.getAllByLabelText("Item");
  expect((left as HTMLInputElement).value).toBe("Taxi");
  expect(screen.getAllByLabelText("Item")).toHaveLength(1);
});

it("shows the backend's message when the claim is refused", async () => {
  vi.stubGlobal(
    "fetch",
    vi
      .fn()
      .mockResolvedValue(
        Response.json(
          { detail: "We couldn't match that policy number and email." },
          { status: 422 },
        ),
      ),
  );
  render(<FileClaimPage />);
  fillTheForm();
  fireEvent.submit(screen.getByRole("form", { name: "File a claim" }));
  expect((await screen.findByRole("alert")).textContent).toBe(
    "We couldn't match that policy number and email.",
  );
  await waitFor(() => {
    expect(
      screen
        .getByRole("button", { name: "Send the claim" })
        .hasAttribute("disabled"),
    ).toBe(false);
  });
});
