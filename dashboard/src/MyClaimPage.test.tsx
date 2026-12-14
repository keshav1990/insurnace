import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { MyClaimPage } from "./MyClaimPage";
import { stubApi } from "./testing";
import type { MyClaim } from "./types";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const OPEN: MyClaim = {
  claim_id: "CLM-1026",
  summary: "Flight home canceled",
  status: "With our claims team",
  last_update: "2026-12-14T10:00:00+00:00",
  payout: null,
  reasons: null,
  can_reply: true,
  notes: [
    {
      author: "UnderCover claims",
      text: "Please send the hotel bill.",
      created_at: "2026-12-14T10:00:00+00:00",
    },
  ],
  files: ["receipt.pdf"],
};

const REPLIED: MyClaim = {
  ...OPEN,
  notes: [
    ...OPEN.notes,
    {
      author: "You",
      text: "Attached.",
      created_at: "2026-12-14T11:00:00+00:00",
    },
  ],
};

function submit(name: string) {
  fireEvent.submit(screen.getByRole("form", { name }));
}

function fill(label: string, value: string) {
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
}

async function openClaim() {
  render(<MyClaimPage claimId="CLM-1026" />);
  expect(screen.getByLabelText<HTMLInputElement>("Claim code").value).toBe(
    "CLM-1026",
  );
  fill("Email on the policy", "maya.patel@example.com");
  submit("Check a claim");
  await screen.findByRole("heading", { name: "Enter your code" });
  fill("Code", "123456");
  submit("Enter your code");
}

it("opens a claim with an emailed code, and replies", async () => {
  const fetchMock = stubApi({
    "POST /api/portal/codes": { message: "sent" },
    "POST /api/portal/sessions": { token: "t0ken", expires_at: "later" },
    "/api/portal/claim": OPEN,
    "POST /api/portal/replies": REPLIED,
    "POST /api/portal/files": {
      ...REPLIED,
      files: ["receipt.pdf", "bill.pdf"],
    },
  });
  await openClaim();
  expect(await screen.findByText("With our claims team")).toBeDefined();
  expect(screen.getByText("Please send the hotel bill.")).toBeDefined();
  expect(screen.getByText("Your files: receipt.pdf")).toBeDefined();
  expect(fetchMock).toHaveBeenCalledWith("/api/portal/claim", {
    headers: { Authorization: "Bearer t0ken" },
  });

  fill("Your reply", "Attached.");
  submit("Reply");
  expect(await screen.findByText("Attached.")).toBeDefined();
  expect(fetchMock).toHaveBeenCalledWith("/api/portal/replies", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: "Bearer t0ken",
    },
    body: JSON.stringify({ text: "Attached." }),
  });

  fireEvent.change(screen.getByLabelText("More documents (PDF, JPG or PNG)"), {
    target: { files: [new File(["%PDF"], "bill.pdf")] },
  });
  submit("Upload");
  expect(
    await screen.findByText("Your files: receipt.pdf, bill.pdf"),
  ).toBeDefined();
});

it("shows a paid claim without a reply form", async () => {
  stubApi({
    "POST /api/portal/codes": { message: "sent" },
    "POST /api/portal/sessions": { token: "t0ken", expires_at: "later" },
    "/api/portal/claim": {
      ...OPEN,
      status: "Paid",
      payout: 420,
      reasons: "The delay is covered.",
      can_reply: false,
      notes: [],
      files: [],
    },
  });
  await openClaim();
  expect(await screen.findByText("Paid")).toBeDefined();
  expect(screen.getByText("$420.00")).toBeDefined();
  expect(screen.getByText("The delay is covered.")).toBeDefined();
  expect(screen.getByText("No notes yet")).toBeDefined();
  expect(screen.queryByRole("form", { name: "Reply" })).toBeNull();
});

it("says when a code is refused, and starts again", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string) =>
      Promise.resolve(
        url === "/api/portal/codes"
          ? Response.json({ message: "sent" }, { status: 202 })
          : Response.json(
              {
                detail:
                  "That code didn't work. Check it, or ask for a new one.",
              },
              { status: 401 },
            ),
      ),
    ),
  );
  await openClaim();
  expect((await screen.findByRole("alert")).textContent).toBe(
    "That code didn't work. Check it, or ask for a new one.",
  );
  fireEvent.click(screen.getByRole("button", { name: "Ask for a new code" }));
  expect(screen.getByRole("heading", { name: "Check a claim" })).toBeDefined();
});

it("goes back to the start when the session has ended", async () => {
  stubApi({
    "POST /api/portal/codes": { message: "sent" },
    "POST /api/portal/sessions": { token: "t0ken", expires_at: "later" },
  });
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string) =>
      Promise.resolve(
        url === "/api/portal/claim"
          ? new Response("ended", { status: 401 })
          : Response.json({ token: "t0ken" }),
      ),
    ),
  );
  await openClaim();
  expect(
    await screen.findByText("Your session has ended. Ask for a new code."),
  ).toBeDefined();
});

it("says when too many codes were asked for", async () => {
  vi.stubGlobal(
    "fetch",
    vi
      .fn()
      .mockResolvedValue(
        Response.json(
          { detail: "Too many codes for this claim. Try again in an hour." },
          { status: 429 },
        ),
      ),
  );
  render(<MyClaimPage claimId="" />);
  fill("Email on the policy", "maya.patel@example.com");
  fill("Claim code", "clm-1026");
  submit("Check a claim");
  await waitFor(() => {
    expect(screen.getByRole("alert").textContent).toBe(
      "Too many codes for this claim. Try again in an hour.",
    );
  });
});
