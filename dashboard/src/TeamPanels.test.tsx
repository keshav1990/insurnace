import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import {
  AssignmentPanel,
  FilesPanel,
  HistoryPanel,
  NotesPanel,
} from "./TeamPanels";
import { CLAIM, HANDLERS, stubApi } from "./testing";
import type { Note } from "./types";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const NOTES: Note[] = [
  {
    note_id: 1,
    author: "handler",
    author_name: "Dana Whitfield",
    for_customer: true,
    text: "Please send the hotel bill.",
    created_at: "2026-12-14T10:00:00+00:00",
  },
  {
    note_id: 2,
    author: "customer",
    author_name: "Customer",
    for_customer: true,
    text: "Attached.",
    created_at: "2026-12-14T11:00:00+00:00",
  },
  {
    note_id: 3,
    author: "handler",
    author_name: "Dana Whitfield",
    for_customer: false,
    text: "Bill matches.",
    created_at: "2026-12-14T12:00:00+00:00",
  },
];

it("lists the notes and adds one for the customer", async () => {
  const fetchMock = stubApi({
    "/api/claims/CLM-1001/notes": NOTES,
    "POST /api/claims/CLM-1001/notes": NOTES,
  });
  render(<NotesPanel claimId="CLM-1001" handlerId="HND-01" />);
  expect(await screen.findByText("Please send the hotel bill.")).toBeDefined();
  expect(screen.getByText("To the customer")).toBeDefined();
  expect(screen.getByText("From the customer")).toBeDefined();
  expect(screen.getByText("Internal")).toBeDefined();

  fireEvent.change(screen.getByLabelText("New note"), {
    target: { value: "Thank you." },
  });
  fireEvent.click(screen.getByLabelText("Send to the customer"));
  fireEvent.submit(screen.getByRole("form", { name: "Add a note" }));
  await waitFor(() => {
    expect(fetchMock).toHaveBeenCalledWith("/api/claims/CLM-1001/notes", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        handler_id: "HND-01",
        for_customer: true,
        text: "Thank you.",
      }),
    });
  });
});

it("asks who you are before you write a note, and shows refusals", async () => {
  stubApi({ "/api/claims/CLM-1001/notes": [] });
  const { rerender } = render(<NotesPanel claimId="CLM-1001" handlerId="" />);
  expect(await screen.findByText("No notes yet")).toBeDefined();
  expect(
    screen.getByText(
      "Choose who you are at the top of the page to write a note.",
    ),
  ).toBeDefined();

  rerender(<NotesPanel claimId="CLM-1001" handlerId="HND-01" />);
  fireEvent.change(screen.getByLabelText("New note"), {
    target: { value: "Hi" },
  });
  fireEvent.submit(screen.getByRole("form", { name: "Add a note" }));
  expect(await screen.findByRole("alert")).toBeDefined();
});

it("shows the history", async () => {
  stubApi({
    "/api/claims/CLM-1001/history": [
      {
        event_id: 1,
        actor: "customer",
        actor_name: "Customer",
        text: "Filed the claim online",
        created_at: "2026-12-14T10:00:00+00:00",
      },
    ],
  });
  render(<HistoryPanel claimId="CLM-1001" />);
  expect(await screen.findByText("Filed the claim online")).toBeDefined();
  expect(screen.getByText("Customer")).toBeDefined();
  expect(screen.getAllByRole("row")).toHaveLength(2);
});

it("says when there is no history", async () => {
  stubApi({ "/api/claims/CLM-1001/history": [] });
  render(<HistoryPanel claimId="CLM-1001" />);
  expect(await screen.findByText("Nothing yet")).toBeDefined();
});

it("links to the customer's files", async () => {
  stubApi({
    "/api/claims/CLM-1001/files": [
      {
        file_id: "abc",
        name: "receipt.pdf",
        content_type: "application/pdf",
        size: 2048,
        uploaded_at: "2026-12-14T10:00:00+00:00",
      },
      {
        file_id: "def",
        name: "photo.png",
        content_type: "image/png",
        size: 3 * 1024 * 1024,
        uploaded_at: "2026-12-14T10:00:00+00:00",
      },
    ],
  });
  render(<FilesPanel claimId="CLM-1001" />);
  const link = await screen.findByRole("link", { name: "receipt.pdf" });
  expect(link.getAttribute("href")).toBe("/api/claims/CLM-1001/files/abc");
  expect(screen.getByText(/^2 KB/)).toBeDefined();
  expect(screen.getByText(/^3\.0 MB/)).toBeDefined();
});

it("reassigns a claim", async () => {
  const fetchMock = stubApi({
    "/api/handlers": HANDLERS,
    "POST /api/claims/CLM-1001/assignment": CLAIM,
  });
  const onChanged = vi.fn();
  render(
    <AssignmentPanel
      claim={{ ...CLAIM, assigned_to: "HND-01" }}
      handlerId="HND-01"
      onChanged={onChanged}
    />,
  );
  await screen.findByRole("option", { name: "Marcus Oyelaran" });
  fireEvent.change(screen.getByRole("combobox", { name: "Assigned to" }), {
    target: { value: "HND-02" },
  });
  await waitFor(() => {
    expect(onChanged).toHaveBeenCalled();
  });
  expect(fetchMock).toHaveBeenCalledWith(
    "/api/claims/CLM-1001/assignment",
    expect.objectContaining({
      body: JSON.stringify({ handler_id: "HND-02", by_handler_id: "HND-01" }),
    }),
  );
});

it("says when a reassignment fails, and needs to know who you are", async () => {
  stubApi({ "/api/handlers": HANDLERS });
  const { rerender } = render(
    <AssignmentPanel claim={CLAIM} handlerId="" onChanged={vi.fn()} />,
  );
  expect(
    screen.getByText("Choose who you are to reassign the claim."),
  ).toBeDefined();
  expect(
    screen
      .getByRole("combobox", { name: "Assigned to" })
      .hasAttribute("disabled"),
  ).toBe(true);
  rerender(
    <AssignmentPanel claim={CLAIM} handlerId="HND-01" onChanged={vi.fn()} />,
  );
  await screen.findByRole("option", { name: "Dana Whitfield" });
  fireEvent.change(screen.getByRole("combobox", { name: "Assigned to" }), {
    target: { value: "HND-01" },
  });
  expect(await screen.findByRole("alert")).toBeDefined();
});
