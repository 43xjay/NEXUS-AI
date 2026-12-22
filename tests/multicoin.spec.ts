import { test, expect } from "@playwright/test";

test("select meme markets, queue multiple buys and close them together", async ({
  page,
}) => {
  test.setTimeout(65000);
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("dialog", (dialog) => dialog.accept());
  const state = async () => (await page.request.get("/api/demo/state")).json();
  const original = await state();
  const command = async (action: string, payload = {}) => {
    const response = await page.request.post("/api/demo/command", {
      headers: { "X-Nexus": "1" },
      data: { action, ...payload },
    });
    expect(response.ok(), await response.text()).toBeTruthy();
  };
  const nav = async (name: string) =>
    page.locator('nav [title="' + name + '"]').click();
  await command("pause");
  if (original.emergency) await command("unlock");
  await command("reset", { balance: 100, confirm: true });
  try {
    await page.goto("/");
    await page.getByLabel("Trading mode").selectOption("demo");
    await page.getByRole("button", { name: "Show meme coins only" }).click();
    await expect(page.locator("button.radarRow")).toHaveCount(7);
    await page.locator("button.radarRow").filter({ hasText: "PEPE" }).click();
    await expect(page.locator(".pair")).toContainText("PEPE");
    await expect(page.getByLabel("Inspect PEPE")).toBeVisible();
    await nav("Strategies");
    await page.getByRole("button", { name: "Meme coins only" }).click();
    await expect(page.locator(".coinGrid [aria-pressed=true]")).toHaveCount(7);
    await page.getByRole("button", { name: "WIF", exact: true }).click();
    await page.getByText("Save configuration").click();
    await expect(page.getByText(/Saved at/)).toBeVisible();
    await nav("Dashboard");
    await nav("Strategies");
    await expect(page.getByText("6 of 18 coins")).toBeVisible();
    await page.setViewportSize({ width: 375, height: 812 });
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBeLessThanOrEqual(375);
    await page.setViewportSize({ width: 1400, height: 900 });
    await command("config", {
      config: { ...(await state()).config, strategies: {} },
    });
    await nav("Market scanner");
    await page.getByLabel("Meme coins", { exact: true }).check();
    await expect(page.locator(".bubble")).toHaveCount(7);
    await page
      .locator("summary")
      .filter({ hasText: "Buy multiple coins" })
      .click();
    for (const sym of ["SOL", "SHIB", "DOGE"])
      await page
        .locator(".basket")
        .getByRole("button", { name: sym, exact: true })
        .click();
    await page.getByLabel("USD per coin").fill("1");
    const queue = page.getByText("Queue 3 demo buys");
    await expect(queue).toBeDisabled();
    await page.getByText("Start bot").click();
    await queue.click();
    await expect(
      page.getByRole("heading", { name: "Positions", exact: true }),
    ).toBeVisible();
    await expect
      .poll(async () => Object.keys((await state()).account.positions).sort(), {
        timeout: 14000,
      })
      .toEqual(["DOGE", "SHIB", "SOL"]);
    await page.getByText("Close all positions").click();
    await expect
      .poll(async () => Object.keys((await state()).account.positions), {
        timeout: 14000,
      })
      .toHaveLength(0);
    expect((await state()).trades.length).toBe(6);
    expect(errors).toEqual([]);
  } finally {
    await command("pause");
    await command("reset", {
      balance: Number(original.account.start),
      confirm: true,
    });
    await command("config", { config: original.config });
    if (original.emergency) await command("stop");
  }
});
