import { expect, test, type Page } from "@playwright/test";

const cards = (page: Page) => page.getByTestId("results").getByRole("article");

async function allCardsHave(page: Page, text: RegExp) {
  await expect(cards(page).first()).toBeVisible();
  const n = await cards(page).count();
  for (let i = 0; i < n; i++) await expect(cards(page).nth(i)).toContainText(text);
}

test.describe("search and filters", () => {
  test("21. location + BHK apply together, chips stay in sync and clear one at a time", async ({ page }) => {
    await page.goto("/properties");
    const panel = page.getByRole("form", { name: "Property filters" });
    await panel.getByRole("button", { name: "Faridabad" }).click();
    await panel.getByRole("button", { name: "2", exact: true }).click();
    await expect(page).toHaveURL(/locality=faridabad/);
    await expect(page).toHaveURL(/bedrooms=2/);
    const chips = page.getByTestId("filter-chip");
    await expect(chips).toHaveCount(2);
    await allCardsHave(page, /Faridabad/);
    await allCardsHave(page, /2 BHK/);

    // adding a filter keeps the others
    await panel.getByRole("button", { name: "Buy" }).click().catch(() => undefined);
    await page.getByRole("button", { name: "Buy" }).first().click();
    await expect(page.getByTestId("filter-chip")).toHaveCount(3);

    // removing one chip keeps the rest
    await page.getByRole("button", { name: "Remove filter 2 BHK" }).click();
    await expect(page).not.toHaveURL(/bedrooms=/);
    await expect(page).toHaveURL(/locality=faridabad/);
    await expect(page).toHaveURL(/listing_type=SALE/);
    await allCardsHave(page, /Faridabad/);

    await page.getByTestId("clear-all").click();
    await expect(page.getByTestId("filter-chip")).toHaveCount(0);
  });

  test("22. several localities and several BHKs are OR-ed inside a field and AND-ed across fields", async ({ page }) => {
    await page.goto("/properties?locality=faridabad&locality=gurugram&bedrooms=2&bedrooms=3");
    await expect(page.getByTestId("filter-chip")).toHaveCount(4);
    await expect(cards(page).first()).toBeVisible();
    const n = await cards(page).count();
    for (let i = 0; i < n; i++) {
      const t = await cards(page).nth(i).innerText();
      expect(t).toMatch(/Faridabad|Gurugram/);
      expect(t).toMatch(/[23] BHK/);
    }
  });

  test("23. pagination and sorting keep the filters", async ({ page }) => {
    await page.goto("/properties?listing_type=SALE&sort=price_asc");
    await expect(page.getByTestId("result-count")).toContainText(/homes? found/);
    const total = Number((await page.getByTestId("result-count").innerText()).match(/\d+/)![0]);
    test.skip(total <= 12, "needs more than one page");
    await page.getByRole("button", { name: /next/i }).first().click();
    await expect(page).toHaveURL(/page=2/);
    await expect(page).toHaveURL(/listing_type=SALE/);
    await expect(page).toHaveURL(/sort=price_asc/);
    await allCardsHave(page, /For sale/i);
  });

  test("24. an unknown place says so instead of showing everything", async ({ page }) => {
    await page.goto("/properties?bedrooms=2&locality=Mumbai");
    await expect(page.getByTestId("unknown-place")).toContainText("Mumbai");
    await expect(page.getByTestId("result-count")).toContainText("0 homes");
    await expect(page.getByText("No homes match these filters")).toBeVisible();
  });

  test("25. smart search understands aliases and applies every part", async ({ page }) => {
    await page.goto("/");
    await page.getByLabel("Describe your ideal home").fill("2bhk in gurgaon");
    await page.getByRole("button", { name: "Search" }).click();
    await expect(page).toHaveURL(/locality=gurugram/);
    await expect(page).toHaveURL(/bedrooms=2/);
    await allCardsHave(page, /Gurugram/);
    await allCardsHave(page, /2 BHK/);
  });

  test("26. budget presets and an impossible budget", async ({ page }) => {
    await page.goto("/properties?listing_type=SALE&bedrooms=2&locality=faridabad&max_price=100000");
    await expect(page.getByText("No homes match these filters")).toBeVisible();
    await page.getByRole("button", { name: /Remove Up to/ }).click();
    await expect(page).not.toHaveURL(/max_price/);
    await allCardsHave(page, /Faridabad/);
  });
});
