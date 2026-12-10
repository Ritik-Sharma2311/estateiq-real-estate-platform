// Captures the README screenshots from a running stack (frontend on :5173 by default).
// Usage: CHROMIUM_PATH=/path/to/chromium node scripts/screenshots.mjs
import { chromium } from "@playwright/test";
import { mkdirSync } from "node:fs";

const base = process.env.E2E_BASE_URL ?? "http://localhost:5173";
const out = new URL("../../docs/screenshots/", import.meta.url).pathname;
mkdirSync(out, { recursive: true });

const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH, args: ["--no-sandbox"] });
const ctx = await browser.newContext({ viewport: { width: 1360, height: 860 }, deviceScaleFactor: 2 });
const page = await ctx.newPage();
const shot = async (name, full = false) => {
  await page.waitForTimeout(900);
  await page.screenshot({ path: `${out}${name}.png`, fullPage: full });
  console.log("saved", name);
};
const login = async (email) => {
  await page.goto(`${base}/login`);
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill("Demo@12345");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.waitForURL(/dashboard|admin/);
};

await page.goto(base);
await shot("home");
await page.goto(`${base}/properties?listing_type=SALE&bedrooms=3`);
await page.locator("#results-h").waitFor();
await shot("listings");
await page.getByTestId("results").getByRole("link").first().click();
await page.getByRole("heading", { level: 1 }).waitFor();
await shot("property-detail");
await login("consumer1@estateiq.demo");
await page.goto(`${base}/dashboard`);
await shot("consumer-dashboard");
await page.getByRole("button", { name: "Account menu" }).click();
await page.getByRole("menuitem", { name: /sign out/i }).click();
await login("admin@estateiq.demo");
await page.goto(`${base}/admin`);
await page.getByTestId("llm-usage").waitFor();
await shot("admin-overview", true);
await page.goto(`${base}/admin/properties`);
await page.getByTestId("property-row").first().waitFor();
await shot("admin-properties");
await page.goto(`${base}/admin/listing-status`);
await shot("admin-listing-status");
await browser.close();
