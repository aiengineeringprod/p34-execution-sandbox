// Capture screenshots of the running console into docs/screenshots/.
// Usage (from frontend/, with the API on 8234 and the UI on 5234 running):  node scripts/screenshots.mjs
// The operator key is read from ../.env locally and is never printed.
import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const here = dirname(fileURLToPath(import.meta.url));
const projectRoot = resolve(here, "..", "..");
const outDir = resolve(projectRoot, "docs", "screenshots");
const baseURL = process.env.P34_BASE_URL || "http://127.0.0.1:5234";

const env = Object.fromEntries(
  readFileSync(resolve(projectRoot, ".env"), "utf8")
    .split("\n")
    .filter((line) => line.includes("="))
    .map((line) => {
      const index = line.indexOf("=");
      return [line.slice(0, index).trim(), line.slice(index + 1).trim()];
    }),
);
const apiKey = env.P34_API_KEY;
if (!apiKey) throw new Error("P34_API_KEY missing from .env");

const browser = await chromium.launch();
const context = await browser.newContext({ viewport: { width: 1440, height: 1100 }, reducedMotion: "reduce" });
const page = await context.newPage();
const consoleErrors = [];
page.on("console", (message) => {
  if (message.type() === "error") consoleErrors.push(message.text());
});

let captured = 0;
async function shot(name, fullPage = true) {
  await page.waitForTimeout(400);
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
await page.getByText("def ", { exact: false }).first().waitFor();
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
await shot("check-my-understanding.png");

const mobile = await browser.newContext({ viewport: { width: 390, height: 844 }, reducedMotion: "reduce" });
const phone = await mobile.newPage();
await phone.goto(baseURL);
await phone.getByLabel("API key").fill(apiKey);
await phone.getByRole("button", { name: "Connect" }).click();
await phone.getByRole("button", { name: "Allowed: Python snippet" }).waitFor();
await phone.getByRole("button", { name: "Allowed: Python snippet" }).click();
await phone.getByText("Completed in 1 attempt").waitFor();
await phone.waitForTimeout(400);
await phone.screenshot({ path: resolve(outDir, "mobile-sandbox.png"), fullPage: true });
captured += 1;
console.log("captured mobile-sandbox.png");

await browser.close();
console.log(`done: ${captured} screenshots, ${consoleErrors.length} console errors`);
