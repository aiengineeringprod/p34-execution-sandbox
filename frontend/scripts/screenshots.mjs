// Capture screenshots of the running console into docs/screenshots/.
// Usage (from frontend/, with the API on 8234 and the UI on 5234 running):  node scripts/screenshots.mjs
// The operator key must be supplied through the process environment.
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium, expect } from "@playwright/test";

const here = dirname(fileURLToPath(import.meta.url));
const projectRoot = resolve(here, "..", "..");
const outDir = process.env.P34_SCREENSHOT_DIR || resolve(projectRoot, "docs", "screenshots");
const baseURL = process.env.P34_BASE_URL || "http://127.0.0.1:5234";

const apiKey = process.env.P34_OPERATOR_KEY || process.env.P34_API_KEY || process.env.P34_E2E_KEY;
if (!apiKey) throw new Error("P34_OPERATOR_KEY is required");

const browser = await chromium.launch();
const context = await browser.newContext({ viewport: { width: 1440, height: 1100 }, reducedMotion: "reduce" });
const page = await context.newPage();
const consoleErrors = [];
page.on("pageerror", (error) => consoleErrors.push(error.message));

let captured = 0;
async function shot(name, fullPage = true) {
  await expect(page.locator("main h1")).toBeVisible();
  await page.screenshot({ path: resolve(outDir, name), fullPage });
  captured += 1;
  console.log(`captured ${name}`);
}

await page.goto(baseURL);
await page.getByLabel("API key").fill(apiKey);
await page.getByRole("button", { name: "Connect" }).click();
await page.getByText("Connected as operator").waitFor();

await page.getByRole("button", { name: "Allowed: Python snippet" }).click();
await page.getByText("Completed in 1 attempt").waitFor();
await shot("sandbox-console-completed.png");

await page.getByRole("button", { name: "Denied: unlisted command" }).click();
await page.getByText("Refused before any process started").waitFor();
await shot("sandbox-console-denied.png");

await page.getByRole("button", { name: "Contained: fork bomb" }).click();
await page.getByText("Killed by the sandbox").waitFor();
await shot("sandbox-console-contained.png");

await page.getByRole("button", { name: "Unknown outcome: result lost" }).click();
await page.getByText("Do not rerun untrusted code blindly").first().waitFor();
await shot("sandbox-console-unknown-outcome.png");

await page.getByRole("button", { name: "Audit Trail" }).click();
await page.getByText("execution.completed").first().waitFor();
await shot("audit-trail.png");

await page.getByRole("button", { name: "About this Project" }).click();
await page.getByRole("heading", { name: "About this Project" }).waitFor();
await shot("knowledge-about.png");

await page.getByRole("button", { name: "Code Explained" }).click();
await expect(page.locator(".source-code")).toContainText("def ");
await shot("knowledge-code-explained.png");

await page.getByRole("button", { name: "Tools & Frameworks" }).click();
await shot("knowledge-tools.png");

await page.getByRole("button", { name: "Term Glossary" }).click();
await shot("knowledge-glossary.png");

await page.getByRole("button", { name: "API Explorer" }).click();
await page.getByText("/api/v1/executions").first().waitFor();
await shot("api-explorer.png");

await page.getByRole("button", { name: "Check My Understanding" }).click();
await page.getByRole("heading", { name: "Check My Understanding" }).waitFor();
const questions = page.locator("article.question");
await expect(questions.nth(6)).toBeVisible();
const count = await questions.count();
expect(count).toBeGreaterThanOrEqual(7);
for (let index = 0; index < count; index += 1) await questions.nth(index).getByRole("button").first().click();
await page.getByRole("button", { name: `Check all ${count} answers` }).click();
await expect(page.locator(".quiz-score[role='status']")).toContainText(`/ ${count} correct`);
await shot("check-my-understanding.png");

const mobile = await browser.newContext({ viewport: { width: 390, height: 844 }, reducedMotion: "reduce" });
const phone = await mobile.newPage();
await phone.goto(baseURL);
await phone.getByLabel("API key").fill(apiKey);
await phone.getByRole("button", { name: "Connect" }).click();
await phone.getByRole("button", { name: "Allowed: Python snippet" }).waitFor();
await phone.getByRole("button", { name: "Allowed: Python snippet" }).click();
await phone.getByText("Completed in 1 attempt").waitFor();
expect(await phone.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(1);
await phone.screenshot({ path: resolve(outDir, "mobile-sandbox.png"), fullPage: true });
captured += 1;
console.log("captured mobile-sandbox.png");

await browser.close();
console.log(`done: ${captured} screenshots, ${consoleErrors.length} console errors`);
if (consoleErrors.length) throw new Error(`Screenshot browser reported ${consoleErrors.length} console errors`);
