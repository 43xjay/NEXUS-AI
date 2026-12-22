import { test, expect } from "@playwright/test";
test("terminal, controls, virtual ledger and emergency lock", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("dialog", (dialog) => dialog.accept());
  await page.goto("/");
  await expect(page.getByText(/Offline · select/)).toBeVisible();
  await expect(page.getByText("Start bot")).toBeDisabled();
  await page.getByLabel("Trading mode").selectOption("demo");
  await expect(page.locator(".orb")).toBeVisible();
  await expect(page.locator(".chart canvas").first()).toBeVisible();
  await page.getByLabel("Inspect BTC").click();
  await expect(page.locator(".pair")).toContainText("BTC");
  await page.getByText("5m", { exact: true }).click();
  await expect(page.getByText("5m", { exact: true })).toHaveClass("on");
  await page.locator("header [title=Settings]").click();
  await page.getByText("$33", { exact: true }).click();
  await page.getByText("Reset account").click();
  await page.locator("nav [title=Dashboard]").click();
  await expect(page.locator(".total strong")).toHaveText("$33.00");
  await page.locator('nav [title="Token explorer"]').click();
  const current = await (await page.request.get("/api/demo/state")).json();
  await page.request.post("/api/demo/command", {
    headers: { "X-Nexus": "1" },
    data: {
      action: "config",
      config: { rules: current.config.rules, strategies: {} },
    },
  });
  await page.getByText("Start bot").click();
  await page.getByPlaceholder("Risk sized").fill("10");
  await page.locator("form button.primary").click();
  await expect(page.getByRole("alert")).toContainText("allocation");
  await page.getByPlaceholder("Risk sized").fill("1");
  await page.locator("form button.primary").click();
  await expect(page.getByText("Sell position")).toBeVisible({ timeout: 12000 });
  await page.getByText("Sell position").click();
  await expect(page.getByText("Buy BTC")).toBeVisible({ timeout: 12000 });
  await page.getByRole("button", { name: "Emergency stop" }).click();
  await expect(page.getByText("Unlock")).toBeVisible();
  await page.getByText("Unlock").click();
  await expect(page.getByText("Start bot")).toBeVisible();
  await page.locator('nav [title="Trade history"]').click();
  await expect(page.locator("tbody tr")).toHaveCount(2);
  await page.locator("nav [title=Backtesting]").click();
  await page.getByText("Run backtest").click();
  await expect(page.getByText("Replay results")).toBeVisible({
    timeout: 12000,
  });
  expect(errors).toEqual([]);
});
test("responsive navigation, scanner search and watchlist", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByLabel("Trading mode").selectOption("demo");
  for (const width of [1440, 1120, 768, 390, 360]) {
    await page.setViewportSize({ width, height: 860 });
    await expect(page.locator(".orb")).toBeVisible();
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBeLessThanOrEqual(width);
  }
  await page.getByTitle("Navigation").click();
  await page.getByTitle("Market scanner", { exact: true }).first().click();
  await page.getByPlaceholder("Search assets or addresses").fill("solana");
  await expect(page.locator(".bubble")).toHaveCount(1);
  await page.getByTitle("Toggle watchlist").click();
  await page.getByPlaceholder("Search assets or addresses").clear();
  await page.getByLabel("Watchlist").check();
  await expect(page.locator(".bubble")).toHaveCount(1);
  await page.locator(".bubble").click();
  await expect(
    page.getByRole("heading", { name: "Token explorer" }),
  ).toBeVisible();
});
test("both real-money venues stay locked without account configuration", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByLabel("Trading mode").selectOption("live");
  for (const name of ["Kraken spot", "Coinbase Advanced Trade"]) {
    await page.getByRole("button", { name }).click();
    await expect(page.getByText("Locked on this host")).toBeVisible();
    await expect(page.getByText("Verify account and review")).toBeDisabled();
    await expect(page.getByText("Check account access")).toBeDisabled();
  }
});
test("size calculator shares market selection with the account checker", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByLabel("Trading mode").selectOption("live");
  await page.getByLabel("Starting balance").fill("85");
  await page
    .getByRole("combobox", { name: "Pair", exact: true })
    .selectOption("BTC");
  await expect(page.getByRole("combobox", { name: "Spot market" })).toHaveValue(
    "BTC",
  );
  await expect(page.getByLabel("Starting balance")).toHaveValue("85");
  await page.getByRole("combobox", { name: "Spot market" }).selectOption("ETH");
  await expect(
    page.getByRole("combobox", { name: "Pair", exact: true }),
  ).toHaveValue("ETH");
  await expect(page.getByText("Compare venues")).toBeDisabled();
  await page.setViewportSize({ width: 360, height: 760 });
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(360);
});
test("inbox keeps emergency notices across reload and marks only existing alerts read", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Emergency stop" }).click();
  await expect(page.getByText(/Emergency stop active/)).toBeVisible();
  await page.reload();
  await page.locator("header [title=Notifications]").click();
  await expect(page.locator(".alertRow").first()).toContainText("Emergency");
  await page.getByText("Mark all as read").click();
  await expect(page.getByText("Unread (0)")).toBeVisible();
  await page.reload();
  await page.locator("header [title=Notifications]").click();
  await expect(page.getByText("Unread (0)")).toBeVisible();
  await expect(page.locator(".alertRow").first()).toContainText("Emergency");
});
