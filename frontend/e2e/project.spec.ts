import { expect, test } from "@playwright/test";
import { execFileSync } from "node:child_process";

const apiKey = process.env.P34_OPERATOR_KEY || process.env.P34_API_KEY || process.env.P34_E2E_KEY || "";

async function connect(page: import("@playwright/test").Page) {
  await page.goto("/");
  await page.getByLabel("API key").fill(apiKey);
  await page.getByRole("button", { name: "Connect" }).click();
  await expect(page.getByRole("button", { name: "Allowed: Python snippet" })).toBeVisible();
}

test.beforeAll(() => {
  if (!apiKey) throw new Error("P34_OPERATOR_KEY is required for operator browser scenarios");
});

test.afterAll(() => {
  execFileSync(process.execPath, ["scripts/screenshots.mjs"], { stdio: "pipe", env: process.env });
});

test("an allowed Python run completes and shows its captured output", async ({ page }) => {
  await connect(page);
  await page.getByRole("button", { name: "Allowed: Python snippet" }).click();
  await expect(page.locator(".evidence-panel .status-completed")).toBeVisible();
  await expect(page.getByText("Completed in 1 attempt")).toBeVisible();
  await expect(page.getByLabel("Captured stdout")).toContainText("45");
});

test("an unlisted command is refused before any process starts", async ({ page }) => {
  await connect(page);
  await page.getByRole("button", { name: "Denied: unlisted command" }).click();
  await expect(page.getByText("Refused before any process started")).toBeVisible();
  await expect(page.getByText("COMMAND_NOT_ALLOWED").first()).toBeVisible();
});

test("a fork bomb is contained and the run is reported as killed", async ({ page }) => {
  await connect(page);
  await page.getByRole("button", { name: "Contained: fork bomb" }).click();
  await expect(page.getByText("Killed by the sandbox")).toBeVisible();
  await expect(page.getByText("SANDBOX_POLICY_VIOLATION").first()).toBeVisible();
});

test("a lost result is shown as unknown outcome, not success", async ({ page }) => {
  await connect(page);
  await page.getByRole("button", { name: "Unknown outcome: result lost" }).click();
  await expect(page.getByText("Do not rerun untrusted code blindly").first()).toBeVisible();
});

test("the run journey shows the phases and the resource limits", async ({ page }) => {
  await connect(page);
  await page.getByRole("button", { name: "Allowed: Python snippet" }).click();
  await expect(page.getByRole("list", { name: "Run journey" })).toBeVisible();
  await expect(page.getByText("network none").first()).toBeVisible();
  await expect(page.getByText("output cap 4096 bytes").first()).toBeVisible();
});

test("knowledge base menus follow the standard order and quiz sits at the bottom", async ({ page }) => {
  await connect(page);
  const labels = await page.locator(".nav-item").allInnerTexts();
  const order = ["About this Project", "Code Explained", "Tools & Frameworks", "Term Glossary", "API Explorer", "Check My Understanding"];
  let cursor = 0;
  for (const label of order) {
    const found = labels.findIndex((text, index) => index >= cursor && text.includes(label));
    expect(found, label).toBeGreaterThanOrEqual(0);
    cursor = found + 1;
  }
  await page.getByRole("button", { name: "Check My Understanding" }).click();
  await expect(page.getByRole("heading", { name: "Check My Understanding" })).toBeVisible();
});

test("API explorer lists operations from the live OpenAPI schema", async ({ page }) => {
  await connect(page);
  await page.getByRole("button", { name: "API Explorer" }).click();
  await expect(page.getByText("/api/v1/executions").first()).toBeVisible();
});

test("audit trail shows the events from a run", async ({ page }) => {
  await connect(page);
  await page.getByRole("button", { name: "Allowed: Python snippet" }).click();
  await page.getByRole("button", { name: "Audit Trail" }).click();
  await expect(page.getByText("execution.completed").first()).toBeVisible();
});

test("the layout has no horizontal scroll at phone width", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await connect(page);
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(1);
});
