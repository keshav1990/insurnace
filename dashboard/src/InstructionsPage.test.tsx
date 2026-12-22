import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { InstructionsPage } from "./InstructionsPage";
import { stubApi } from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("shows both queue runner and claim working headings", async () => {
  stubApi({
    "/api/queue-instructions": { text: "The queue runner creates a run." },
    "/api/instructions": { text: "You are the UnderCover Agent." },
  });
  render(<InstructionsPage />);
  expect(await screen.findByText("Queue runner")).toBeDefined();
  expect(screen.getByText("Claim working")).toBeDefined();
  expect(screen.getByText("The queue runner creates a run.")).toBeDefined();
  expect(screen.getByText("You are the UnderCover Agent.")).toBeDefined();
  expect(screen.queryByRole("textbox")).toBeNull();
  expect(screen.queryByRole("button")).toBeNull();
});
