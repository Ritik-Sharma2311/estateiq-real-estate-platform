import { expect, test } from "@playwright/test";
import { DEMO_PASSWORD, login, register, uniqueEmail } from "./helpers";

test.describe("public visitor", () => {
  test("11. checks the price verdict and asks a question about a listing", async ({ page }) => {
    await page.goto("/properties");
    await page.getByTestId("results").getByRole("link").first().click();
    await expect(page.getByTestId("price-check")).toBeVisible();
    await expect(page.getByTestId("price-verdict")).toBeVisible();

    const ask = page.getByTestId("ask-property");
    await ask.getByRole("button", { name: "What amenities are included?" }).click();
    await expect(ask.getByTestId("ask-answer").first()).not.toBeEmpty();
    await ask.getByLabel("Your question").fill("Are dogs allowed and is there a helipad?");
    await ask.getByRole("button", { name: "Ask" }).click();
    await expect(ask.getByTestId("ask-answer")).toHaveCount(2);
  });

  test("1. browses listings and narrows them with filters", async ({ page }) => {
    await page.goto("/properties");
    const heading = page.locator("#results-h");
    await expect(heading).toContainText(/\d+ homes? found/);
    const before = Number((await heading.innerText()).match(/\d+/)![0]);
    expect(before).toBeGreaterThan(20);

    await page.getByRole("button", { name: "3", exact: true }).first().click();
    await expect(page).toHaveURL(/bedrooms/);
    await expect(async () => {
      const after = Number((await heading.innerText()).match(/\d+/)![0]);
      expect(after).toBeLessThan(before);
      expect(after).toBeGreaterThan(0);
    }).toPass();
  });

  test("2. runs a natural-language Smart Search", async ({ page }) => {
    await page.goto("/");
    await page.getByLabel("Describe your ideal home").fill("2 BHK for rent in Dwarka under 40k");
    await page.getByRole("search", { name: "Smart search" }).getByRole("button").click();
    await expect(page).toHaveURL(/\/properties\?/);
    await expect(page).toHaveURL(/listing_type=RENT/);
    await expect(page.locator("#results-h")).toContainText(/found/);
  });

  test("3. opens a property and sees its details, gallery and location", async ({ page }) => {
    await page.goto("/properties");
    const first = page.getByTestId("results").getByRole("link").first();
    await first.click();
    await expect(page).toHaveURL(/\/properties\/[0-9a-f-]{36}/);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await expect(page.getByRole("heading", { name: "About this home", exact: true })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Location", exact: true })).toBeVisible();
    await expect(page.getByRole("img").first()).toBeVisible();
  });

  test("4. compares two properties side by side", async ({ page }) => {
    await page.goto("/properties");
    const buttons = page.getByRole("button", { name: /^Add .* to compare$/ });
    await buttons.nth(0).click();
    await buttons.nth(1).click();
    await page.getByRole("link", { name: /compare/i }).first().click();
    await expect(page).toHaveURL(/\/compare/);
    await expect(page.getByRole("heading", { name: "Compare properties" })).toBeVisible();
    await expect(page.getByRole("button", { name: /Remove .* from comparison/ })).toHaveCount(2);
  });

  test("5. is redirected to sign in when opening protected pages", async ({ page }) => {
    await page.goto("/dashboard");
    await expect(page).toHaveURL(/\/login/);
    await page.goto("/admin");
    await expect(page).toHaveURL(/\/login/);
  });
});

test.describe("consumer", () => {
  test("6. registers, saves a favourite and sends an enquiry", async ({ page }) => {
    await register(page);
    await page.goto("/properties");
    const card = page.getByTestId("results").getByRole("link").first();
    const label = (await card.getAttribute("aria-label")) ?? "";
    const title = label.replace(/,\s*₹.*$/, "");

    await page.getByRole("button", { name: /^Save .* to favourites$/ }).first().click();
    await expect(page.getByRole("button", { name: /^Remove .* from favourites$/ }).first()).toBeVisible();

    await card.click();
    await page.getByLabel("Message").fill("I would like to schedule a visit this weekend, please.");
    await page.getByRole("button", { name: "Send enquiry" }).click();
    await expect(page.getByText("Your enquiry is with the agent")).toBeVisible();

    await page.goto("/dashboard/favorites");
    await expect(page.getByText(title).first()).toBeVisible();
    await page.goto("/dashboard/enquiries");
    await expect(page.getByText(title).first()).toBeVisible();
    await expect(page.getByText("Pending", { exact: true }).locator("visible=true").first()).toBeVisible();
  });

  test("7. cannot reach the admin console and can sign out", async ({ page }) => {
    await login(page, "consumer1@estateiq.demo");
    await expect(page).toHaveURL(/\/dashboard/);
    await page.goto("/admin");
    await expect(page).toHaveURL(/\/dashboard/);
    await page.getByRole("button", { name: "Account menu" }).click();
    await page.getByRole("menuitem", { name: /sign out/i }).click();
    await page.goto("/dashboard");
    await expect(page).toHaveURL(/\/login/);
  });

  test("8. sees a clear error for wrong credentials", async ({ page }) => {
    await page.goto("/login");
    await page.getByLabel("Email").fill("consumer1@estateiq.demo");
    await page.getByLabel("Password").fill("not-the-password");
    await page.getByRole("button", { name: "Sign in", exact: true }).click();
    await expect(page.getByRole("alert")).toContainText(/incorrect|invalid/i);
  });
});

test.describe("admin console", () => {
  test("9. creates a listing, changes its status and reviews usage analytics", async ({ page }) => {
    await login(page, "admin@estateiq.demo");
    await expect(page).toHaveURL(/\/admin/);
    await expect(page.getByRole("heading", { name: "Overview" })).toBeVisible();
    await expect(page.getByText("Smart Search usage")).toBeVisible();
    await expect(page.getByTestId("llm-usage")).toContainText("Tokens used");

    await page.getByRole("navigation", { name: "Console" }).getByRole("link", { name: "Properties" }).click();
    await page.getByRole("button", { name: "New listing" }).first().click();
    const title = `E2E Residence ${Date.now()}`;
    await page.getByLabel("Title").fill(title);
    await page.getByLabel("Description").fill("A bright three bedroom apartment created by the automated end-to-end suite.");
    await page.getByLabel("Price (₹)").fill("9500000");
    await page.getByLabel("Area (sq ft)").fill("1400");
    await page.getByLabel("Locality").selectOption({ index: 1 });
    await page.getByLabel("Address").fill("Plot 12, Sector 21, Test Road");
    await page.getByLabel("Latitude").fill("28.5");
    await page.getByLabel("Longitude").fill("77.1");
    await page.getByRole("dialog").getByLabel("Status", { exact: true }).selectOption("ACTIVE");
    await page.getByRole("button", { name: "Create listing" }).click();
    await expect(page.getByText(/Listing created/)).toBeVisible();

    await page.getByLabel("Search listings").fill(title);
    const row = page.getByTestId("property-row").filter({ hasText: title });
    await expect(row).toHaveCount(1);
    await row.getByRole("combobox").selectOption("UNDER_OFFER");
    await expect(page.getByText("Listing status updated")).toBeVisible();

    await row.getByRole("button", { name: `Delete ${title}` }).click();
    await page.getByRole("button", { name: "Delete listing" }).click();
    await expect(page.getByText("Listing deleted")).toBeVisible();
    await expect(page.getByTestId("property-row").filter({ hasText: title })).toHaveCount(0);
  });

  test("10. an agent processes an enquiry and cannot see user management", async ({ page, request }) => {
    // Arrange: a brand-new consumer sends an enquiry about one of agent1's listings.
    const email = uniqueEmail("buyer");
    const agent = await (await request.post("/api/v1/auth/login", { data: { email: "agent1@estateiq.demo", password: DEMO_PASSWORD } })).json();
    const mine = await (await request.get("/api/v1/properties?manage=true&page_size=1", { headers: { Authorization: `Bearer ${agent.access_token}` } })).json();
    const consumer = await (await request.post("/api/v1/auth/register", { data: { full_name: "Neha Kapoor", email, password: "Passw0rd!23" } })).json();
    const created = await request.post("/api/v1/enquiries", {
      headers: { Authorization: `Bearer ${consumer.access_token}` },
      data: { property_id: mine.items[0].id, message: "Is this home still available for a viewing?", preferred_contact: "EMAIL" },
    });
    expect(created.ok()).toBeTruthy();

    await login(page, "agent1@estateiq.demo");
    await expect(page).toHaveURL(/\/admin/);
    const nav = page.getByRole("navigation", { name: "Console" });
    await expect(nav.getByRole("link", { name: "Users" })).toHaveCount(0);
    await page.goto("/admin/users");
    await expect(page).toHaveURL(/\/admin$/);

    await nav.getByRole("link", { name: "Enquiries" }).click();
    const row = page.getByTestId("enquiry-admin-row").filter({ hasText: email });
    await expect(row).toContainText("Pending");
    await row.getByRole("combobox").selectOption("CONTACTED");
    await expect(page.getByText(/Enquiry updated/)).toBeVisible();
    await expect(row).toContainText("Contacted");
  });

  test("12. an agent opens the AI copilot on an enquiry", async ({ page, request }) => {
    const email = uniqueEmail("lead");
    const agent = await (await request.post("/api/v1/auth/login", { data: { email: "agent2@estateiq.demo", password: DEMO_PASSWORD } })).json();
    const mine = await (await request.get("/api/v1/properties?manage=true&page_size=1", { headers: { Authorization: `Bearer ${agent.access_token}` } })).json();
    const consumer = await (await request.post("/api/v1/auth/register", { data: { full_name: "Aman Gupta", email, password: "Passw0rd!23" } })).json();
    const created = await request.post("/api/v1/enquiries", {
      headers: { Authorization: `Bearer ${consumer.access_token}` },
      data: { property_id: mine.items[0].id, message: "I would like to visit this weekend. My budget is 70 lakh and I can move in next month. Is parking included?", phone: "9876543210", preferred_contact: "PHONE" },
    });
    expect(created.ok()).toBeTruthy();

    await login(page, "agent2@estateiq.demo");
    await page.getByRole("navigation", { name: "Console" }).getByRole("link", { name: "Enquiries" }).click();
    const row = page.getByTestId("enquiry-admin-row").filter({ hasText: email });
    await row.getByRole("button", { name: "AI assist" }).click();
    const dialog = page.getByRole("dialog", { name: "Enquiry copilot" });
    await expect(dialog.getByTestId("copilot-result")).toContainText(/hot lead/i);
    await expect(dialog).toContainText("Asked to visit the property");
    await expect(dialog.getByTestId("copilot-reply")).not.toBeEmpty();
  });
});

test.describe("no sign-in needed", () => {
  test("13. a visitor enquires with just a name and phone, and the agent sees it", async ({ page }) => {
    await page.goto("/properties");
    await page.getByTestId("results").getByRole("link").first().click();
    await expect(page.getByTestId("guest-enquiry")).toBeVisible();
    const who = `Walter Visitor ${Date.now()}`;
    const digits = `9${String(Date.now()).slice(-9)}`;
    await page.getByLabel("Your name").fill(who);
    await page.getByLabel("Phone number").fill(digits);
    await page.getByRole("button", { name: "Request a call back" }).click();
    await expect(page.getByTestId("guest-enquiry-done")).toContainText("Walter");

    await login(page, "admin@estateiq.demo");
    await page.getByRole("navigation", { name: "Console" }).getByRole("link", { name: "Enquiries" }).click();
    const row = page.getByTestId("enquiry-admin-row").filter({ hasText: who }).first();
    await expect(row).toContainText(digits);
    await expect(row.getByTestId("enquiry-source")).toContainText("via web");
  });

  test("14. every listing has a WhatsApp enquiry link with the listing in the message", async ({ page }) => {
    await page.goto("/properties");
    await page.getByTestId("results").getByRole("link").first().click();
    const title = (await page.getByRole("heading", { level: 1 }).innerText()).trim();
    const href = await page.getByTestId("whatsapp-enquiry").getAttribute("href");
    expect(href).toMatch(/^https:\/\/wa\.me\/\d*\?text=/);
    expect(decodeURIComponent(href!)).toContain(title);
  });
});

test.describe("Maya, the AI sales assistant", () => {
  test("15. finds real flats, takes a lead without signup, hands over to a person, and the console shows it", async ({ page }) => {
    await page.goto("/");
    await page.getByTestId("maya-open").click();
    await page.getByTestId("maya-input").fill("3 BHK apartment in Gurugram under 3 crore");
    await page.getByTestId("maya-input").press("Enter");
    await expect(page.getByTestId("maya-listing").first()).toBeVisible();
    await expect(page.getByTestId("maya-meta").first()).toContainText(/open flats? match/);
    const link = page.getByTestId("maya-listing").first();
    expect(await link.getAttribute("href")).toMatch(/\/properties\/[0-9a-f-]{36}/);

    await page.getByTestId("maya-input").fill("I want to talk to a human");
    await page.getByTestId("maya-input").press("Enter");
    await expect(page.getByText("A teammate has been asked to call you back.")).toBeVisible();
    await page.getByTestId("maya-input").fill("my name is Ravi Kumar and my number is 98765 12345");
    await page.getByTestId("maya-input").press("Enter");
    await expect(page.getByTestId("maya-msg-maya").last()).toContainText("Ravi");
    await expect(page.getByTestId("maya-meta").last()).toContainText("lead saved");

    await login(page, "admin@estateiq.demo");
    await page.getByRole("navigation", { name: "Console" }).getByRole("link", { name: "Maya (AI calls)" }).click();
    await page.getByTestId("maya-tab-queue").click();
    const row = page.getByTestId("maya-call-row").filter({ hasText: "Ravi Kumar" }).first();
    await expect(row).toContainText("Needs a person");
    await row.getByRole("button", { name: "Transcript" }).click();
    const transcript = page.getByTestId("maya-transcript");
    await expect(transcript).toContainText("3 BHK apartment in Gurugram");
    await expect(transcript).toContainText("search_flats");
    await row.getByRole("button", { name: "Done" }).click();
    await expect(page.getByTestId("maya-call-row").filter({ hasText: "Ravi Kumar" })).toHaveCount(0);
  });

  test("16. unanswerable questions land in the knowledge gaps list", async ({ page }) => {
    await page.goto("/");
    await page.getByTestId("maya-open").click();
    const question = `a 9 BHK villa in Gurugram under 10 lakh number ${Date.now()}`;
    await page.getByTestId("maya-input").fill(question);
    await page.getByTestId("maya-input").press("Enter");
    await expect(page.getByTestId("maya-msg-maya").last()).toContainText(/couldn.t find|no (open )?listings?|don.t have|there (are|is) no|no \d+ BHK/i);
    await login(page, "admin@estateiq.demo");
    await page.getByRole("navigation", { name: "Console" }).getByRole("link", { name: "Maya (AI calls)" }).click();
    await page.getByTestId("maya-tab-gaps").click();
    await expect(page.getByTestId("maya-gap").filter({ hasText: "number" }).first()).toBeVisible();
  });
});
