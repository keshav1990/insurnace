import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { OutboxPage } from "./OutboxPage";
import { stubApi } from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("lists the emails", async () => {
  stubApi({
    "/api/outbox": [
      {
        email_id: 1,
        to_address: "maya.patel@example.com",
        subject: "We've received your claim CLM-1026",
        body: "Your claim code is CLM-1026.",
        created_at: "2026-12-14T10:00:00+00:00",
      },
    ],
  });
  render(<OutboxPage />);
  expect(
    await screen.findByRole("heading", {
      name: "We've received your claim CLM-1026",
    }),
  ).toBeDefined();
  expect(screen.getByText("maya.patel@example.com")).toBeDefined();
});

it("says when there are no emails", async () => {
  stubApi({ "/api/outbox": [] });
  render(<OutboxPage />);
  expect(await screen.findByText("No emails yet")).toBeDefined();
});
