import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { App } from "./App";
import { CLAIM, claimRoutes, HANDLERS, stubApi, SUMMARIES } from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

it("shows that the backend is up, and the queue", async () => {
  stubApi({ "/api/health": { status: "ok" }, "/api/claims": SUMMARIES });
  render(<App />);
  expect(await screen.findByText("Backend: up")).toBeDefined();
  expect(
    await screen.findByRole("heading", { name: "Claims queue" }),
  ).toBeDefined();
});

it("shows that the backend is down", async () => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("offline")));
  render(<App />);
  expect(await screen.findByText("Backend: down")).toBeDefined();
});

it("follows the hash to a claim and to the instructions", async () => {
  stubApi({
    ...claimRoutes(CLAIM),
    "/api/claims": SUMMARIES,
    "/api/instructions": { text: "Decide by the wording." },
  });
  window.location.hash = "#/claims/CLM-1001";
  render(<App />);
  expect(await screen.findByText(CLAIM.story)).toBeDefined();

  act(() => {
    window.location.hash = "#/instructions";
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  });
  expect(await screen.findByText("Decide by the wording.")).toBeDefined();
  expect(
    screen
      .getByRole("link", { name: "Instructions" })
      .getAttribute("aria-current"),
  ).toBe("page");
});

it("shows customers the claim form without the team's menu", async () => {
  stubApi({ "/api/outbox": [] });
  window.location.hash = "#/file-a-claim";
  render(<App />);
  expect(
    await screen.findByRole("heading", { name: "File a claim" }),
  ).toBeDefined();
  expect(screen.queryByRole("link", { name: "Queue" })).toBeNull();

  act(() => {
    window.location.hash = "#/outbox";
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  });
  expect(await screen.findByText("No emails yet")).toBeDefined();
});

it("remembers who you are", async () => {
  stubApi({
    "/api/health": { status: "ok" },
    "/api/claims": SUMMARIES,
    "/api/handlers": HANDLERS,
  });
  localStorage.clear();
  render(<App />);
  await screen.findByRole("option", { name: "Marcus Oyelaran" });
  fireEvent.change(screen.getByLabelText("You are"), {
    target: { value: "HND-02" },
  });
  expect(localStorage.getItem("undercover.handler")).toBe("HND-02");
  cleanup();
  render(<App />);
  await screen.findByRole("option", { name: "Marcus Oyelaran" });
  expect(screen.getByLabelText<HTMLSelectElement>("You are").value).toBe(
    "HND-02",
  );
  localStorage.clear();
});
