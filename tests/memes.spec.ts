import { test, expect } from "@playwright/test";

test("paper market selection, Auto-pick persistence and global research isolation", async ({
  page,
}) => {
  const state = async () => (await page.request.get("/api/paper/state")).json();
  const original = await state();
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const nav = async (name: string) =>
    page.locator('nav [title="' + name + '"]').click();
  const command = async (action: string, payload = {}) => {
    const response = await page.request.post("/api/paper/command", {
      headers: { "X-Nexus": "1" },
      data: { action, ...payload },
    });
    expect(response.ok(), await response.text()).toBeTruthy();
  };
  try {
    await page.goto("/");
    await expect(
      page.getByRole("region", { name: "Coin selection" }),
    ).toContainText("Bot chooses");
    await expect(
      page.getByRole("list", { name: "Bot slots" }).getByRole("listitem"),
    ).toHaveCount(8);
    await expect(page.getByText("0 / 8 slots used")).toBeVisible();
    await nav("Strategies");
    await expect(
      page.getByRole("button", { name: "Bot chooses" }),
    ).toHaveAttribute("aria-pressed", "true");
    await expect(page.locator(".coinGrid")).toHaveCount(0);
    await page.getByRole("button", { name: "Custom list" }).click();
    const pick = page.getByLabel("Auto-pick", { exact: true });
    await expect(pick).toBeChecked();
    await expect(page.locator(".coinGrid button")).toHaveCount(
      Object.keys(original.markets).length,
    );
    expect(original.memeCoins.length).toBeGreaterThan(50);
    await page.getByLabel("Filter coins").fill("fartcoin");
    await expect(page.locator(".coinGrid button")).toHaveCount(1);
    await page.getByRole("button", { name: "Meme coins only" }).click();
    await pick.uncheck();
    await page.getByText("Save configuration").click();
    await expect(page.getByText(/Saved at/)).toBeVisible();
    await nav("Dashboard");
    await nav("Strategies");
    await expect(pick).not.toBeChecked();
    expect((await state()).config.markets).toEqual(original.memeCoins);
    await pick.check();
    await page.getByText("Save configuration").click();
    await expect(page.getByText(/Saved at/)).toBeVisible();
    expect((await state()).config.autoPick).toBe(true);
    await page.setViewportSize({ width: 360, height: 780 });
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBeLessThanOrEqual(360);
    await page.setViewportSize({ width: 1440, height: 900 });
    await nav("Dashboard");
    await page.getByRole("button", { name: "Let bot choose" }).click();
    const choice = page.getByRole("region", { name: "Coin selection" });
    await expect(choice).toContainText("Bot chooses");
    await expect(choice).toContainText(
      "All " + Object.keys(original.markets).length + " markets",
    );
    await page.reload();
    await expect(choice).toContainText("Bot chooses");
    const saved = await state();
    expect(saved.running).toBe(false);
    expect(saved.config.markets).toEqual(original.memeCoins);
    expect(saved.config.rules).toEqual(original.config.rules);
    await choice.getByText("View scan").click();
    await expect(page.locator(".picks")).toContainText("Auto-pick");
    await page.getByText("Global meme lab").click();
    await expect(page.getByRole("alert")).toContainText("Offline");
    await page.route("**/api/memes?page=*", (route) =>
      route.fulfill({
        json: {
          time: original.time,
          more: false,
          items: [
            {
              id: "unrelated",
              name: "Unrelated",
              symbol: "DOGE",
              time: original.time,
              price: 1e-7,
              change: -2,
              volume: 200000,
              kraken: null,
            },
          ],
        },
      }),
    );
    await page.getByRole("button", { name: "Retry" }).click();
    await expect(page.getByText("unrelated", { exact: true })).toBeVisible();
    await expect(
      page.getByRole("button", { name: "Simulate", exact: true }),
    ).toBeDisabled();
    await expect(page.getByRole("button", { name: "DOGE/USD" })).toHaveCount(0);
    await page.setViewportSize({ width: 360, height: 780 });
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBeLessThanOrEqual(360);
    expect(errors).toEqual([]);
  } finally {
    await command("config", { config: original.config });
  }
});

test("dashboard keeps the chart mounted when market history arrives after startup", async ({
  page,
}) => {
  const sample = await (await page.request.get("/api/demo/bars/SOL")).json();
  expect(sample.bars.length).toBeGreaterThan(60);
  let ready = false;
  await page.route("**/api/paper/bars/SOL", (route) =>
    route.fulfill({ json: ready ? sample : { bars: [] } }),
  );
  await page.goto("/");
  await expect(page.locator(".chart")).toContainText("Waiting for candles");
  ready = true;
  await expect(page.locator(".chart small")).toHaveCount(0, { timeout: 10000 });
  await expect(page.locator(".chart canvas").first()).toBeVisible({
    timeout: 2500,
  });
});

test("an existing paper account can opt into eight slots without changing its budget", async ({
  page,
}) => {
  const state = async () => (await page.request.get("/api/paper/state")).json();
  const original = (await state()).config;
  const configure = async (config: unknown) => {
    const res = await page.request.post("/api/paper/command", {
      headers: { "X-Nexus": "1" },
      data: { action: "config", config },
    });
    expect(res.ok(), await res.text()).toBeTruthy();
  };
  try {
    await configure({
      ...original,
      rules: { ...original.rules, slots: 1, exposure: 12, memeSlots: 0 },
    });
    await page.goto("/");
    await page.getByRole("button", { name: "Use 8 slots" }).click();
    await expect(page.getByText("0 / 8 slots used")).toBeVisible();
    await page.reload();
    await expect(page.locator(".coinSlots > div")).toHaveCount(8);
    const saved = await state();
    expect(saved.running).toBe(false);
    expect(saved.config.rules).toEqual({
      ...original.rules,
      slots: 8,
      exposure: 12,
      memeSlots: 0,
    });
    await page.setViewportSize({ width: 360, height: 800 });
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBeLessThanOrEqual(360);
  } finally {
    await configure(original);
  }
});

test("paper trials are opt-in, reversible and keep saved limits", async ({
  page,
}) => {
  const getState = async () =>
    (await page.request.get("/api/paper/state")).json();
  const original = await getState();
  expect(original.config.paperTrials).toBe(false);
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  try {
    await page.goto("/");
    await page.getByRole("button", { name: "Enable paper trials" }).click();
    await expect(page.locator(".trialNote")).toContainText("quarter-size");
    await page.reload();
    await expect(
      page.getByRole("button", { name: "Use strict mode" }),
    ).toBeVisible();
    const saved = await getState();
    expect(saved.config).toEqual({ ...original.config, paperTrials: true });
    expect(saved.running).toBe(false);
    expect(saved.live.running).toBe(false);
    await page.locator('nav [title="Strategies"]').click();
    await expect(
      page.getByRole("checkbox", { name: "Enable paper trials" }),
    ).toBeChecked();
    await page.locator('nav [title="Dashboard"]').click();
    await page.setViewportSize({ width: 360, height: 800 });
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBeLessThanOrEqual(360);
    await page.getByRole("button", { name: "Use strict mode" }).click();
    await expect(
      page.getByRole("button", { name: "Enable paper trials" }),
    ).toBeVisible();
    expect((await getState()).config).toEqual(original.config);
    await page.getByLabel("Trading mode").selectOption("demo");
    await expect(page.locator(".core .pill")).toHaveText("Paused");
    await expect(
      page.getByRole("button", { name: "Enable paper trials" }),
    ).toHaveCount(0);
    await page.locator(".scopeActions").getByText("View scan").click();
    const groups = page.getByRole("group", { name: "Scan results" });
    await expect(groups).toBeVisible();
    await groups.locator("button").first().click();
    await expect(page.locator(".scanList button").first()).toBeVisible();
    await page.locator(".scanList button").first().click();
    await expect(page.locator(".scanReasons")).toHaveCount(0);
    expect(errors).toEqual([]);
  } finally {
    await page.request.post("/api/paper/command", {
      headers: { "X-Nexus": "1" },
      data: { action: "config", config: original.config },
    });
  }
});
