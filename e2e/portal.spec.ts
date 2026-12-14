import {
  type APIRequestContext,
  expect,
  type Page,
  test,
} from "@playwright/test";

// The whole journey of a claim filed online. The test plays the agent's part
// through the API, so it never calls a model, and reads the customer's emails
// from the outbox.

const EMAIL = "maya.patel@example.com";

function pdf(name: string) {
  return {
    name,
    mimeType: "application/pdf",
    buffer: Buffer.from(`%PDF-1.4 ${name}`),
  };
}

async function latestCode(request: APIRequestContext): Promise<string> {
  const emails = (await (await request.get("/api/outbox")).json()) as {
    body: string;
  }[];
  return /Your code is (\d{6})/.exec(emails[0].body)?.[1] ?? "";
}

async function openMyClaim(page: Page, request: APIRequestContext) {
  await page.goto("/#/my-claim/CLM-1026");
  await page.getByLabel("Email on the policy").fill(EMAIL);
  await page.getByRole("button", { name: "Email me a code" }).click();
  await expect(
    page.getByRole("heading", { name: "Enter your code" }),
  ).toBeVisible();
  await page
    .getByLabel("Code", { exact: true })
    .fill(await latestCode(request));
  await page.getByRole("button", { name: "Open my claim" }).click();
}

async function fileTheClaim(page: Page) {
  await page.goto("/#/file-a-claim");
  await page.getByLabel("Policy number").fill("POL-2001");
  await page.getByLabel("Email on the policy").fill(EMAIL);
  await page.getByLabel("Date it happened").fill("2026-06-18");
  await page.getByLabel("Where it happened").fill("Rome, Italy");
  await page
    .getByLabel("In one line, what happened")
    .fill("Flight home canceled, stayed at an airport hotel");
  await page
    .getByLabel("What happened", { exact: true })
    .fill("My flight home was canceled, so I stayed at an airport hotel.");
  await page
    .getByLabel("Item", { exact: true })
    .fill("Airport hotel, one night");
  await page.getByLabel("Category").selectOption({ label: "Accommodation" });
  await page.getByLabel("Amount in US dollars").fill("245");
  await page
    .getByLabel(/^Receipts and documents/)
    .setInputFiles(pdf("hotel-receipt.pdf"));
  await page.getByRole("button", { name: "Send the claim" }).click();
  await expect(page.getByText("CLM-1026", { exact: true })).toBeVisible();
}

test("a claim filed online is referred, discussed with the customer and paid", async ({
  page,
  request,
}) => {
  await fileTheClaim(page);

  // The agent can't read the receipt, so it refers the claim to a handler.
  expect((await request.post("/api/claims/CLM-1026/start")).ok()).toBe(true);
  const referral = await request.post("/api/claims/CLM-1026/decision", {
    data: {
      decision: "refer",
      payout: 0,
      reasons: "The receipt is a file the agent can't read.",
      policy_section: "3. Trip Delay",
    },
  });
  expect(referral.ok()).toBe(true);

  // The handler it was assigned to asks the customer for a document.
  await page.goto("/#/claims/CLM-1026");
  await page.getByLabel("You are").selectOption({ label: "Dana Whitfield" });
  await expect(page.getByRole("combobox", { name: "Assigned to" })).toHaveValue(
    "HND-01",
  );
  await page
    .getByLabel("New note")
    .fill("Please send the airline's cancellation notice.");
  await page.getByLabel("Send to the customer").check();
  await page.getByRole("button", { name: "Add the note" }).click();
  await expect(
    page.getByText("To the customer", { exact: true }),
  ).toBeVisible();

  // The customer opens the claim with a code and replies with the document.
  await openMyClaim(page, request);
  await expect(page.getByText("With our claims team")).toBeVisible();
  await expect(
    page.getByText("Please send the airline's cancellation notice."),
  ).toBeVisible();
  await expect(page.getByText("Dana")).toHaveCount(0);
  await page.getByLabel("Your reply").fill("Here is the notice.");
  await page.getByRole("button", { name: "Send the reply" }).click();
  await expect(page.getByText("Here is the notice.")).toBeVisible();
  await page
    .getByLabel("More documents (PDF, JPG or PNG)")
    .setInputFiles(pdf("cancellation-notice.pdf"));
  await page.getByRole("button", { name: "Upload" }).click();
  await expect(
    page.getByText("Your files: hotel-receipt.pdf, cancellation-notice.pdf"),
  ).toBeVisible();

  // The handler sees the reply and the file, and approves the claim.
  await page.goto("/#/claims/CLM-1026");
  await expect(
    page.getByText("From the customer", { exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("link", { name: "cancellation-notice.pdf" }),
  ).toBeVisible();
  await page.getByLabel("Payout in US dollars").fill("245");
  await page
    .getByLabel("Reasons")
    .fill("The notice confirms the cancellation, and the hotel is covered.");
  await page.getByLabel("Policy section").fill("3. Trip Delay");
  await page.getByRole("button", { name: "Record the decision" }).click();
  await expect(page.getByText(/^Paid \$245\.00 on /)).toBeVisible();
  await expect(
    page.getByRole("cell", { name: "Paid $245.00", exact: true }),
  ).toBeVisible();

  // The customer sees the claim paid.
  await openMyClaim(page, request);
  await expect(page.getByText("Paid", { exact: true })).toBeVisible();
  await expect(page.getByText("$245.00")).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Send the reply" }),
  ).toHaveCount(0);
});
