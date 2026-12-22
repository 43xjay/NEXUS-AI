import { test, expect } from "@playwright/test";
import { createHash, createHmac, randomBytes } from "node:crypto";
test("local read-only signer never transmits the API secret", async ({
  page,
}) => {
  const apiKey = randomBytes(42).toString("base64");
  const secret = randomBytes(64).toString("base64");
  const calls: string[] = [];
  const state = await (await page.request.get("/api/paper/state")).json();
  await page.route("**/api/paper/state", (route) =>
    route.fulfill({ json: { ...state, desktop: true } }),
  );
  await page.route("**/api/desktop/kraken", async (route) => {
    const body = route.request().postDataJSON();
    calls.push(route.request().url());
    expect(JSON.stringify(body)).not.toContain(secret);
    expect(Object.keys(body).sort()).toEqual([
      "balance",
      "info",
      "key",
      "nonce",
    ]);
    expect(body.key).toBe(apiKey);
    const sign = (path: string, n: number) => {
      const message = createHash("sha256")
        .update(n + "nonce=" + n)
        .digest();
      return createHmac("sha512", Buffer.from(secret, "base64"))
        .update("/0/private/" + path)
        .update(message)
        .digest("base64");
    };
    expect(body.info).toBe(sign("GetApiKeyInfo", +body.nonce));
    expect(body.balance).toBe(sign("Balance", +body.nonce + 1));
    await route.fulfill({
      json: {
        time: 1700000000,
        balances: [{ asset: "ZUSD", amount: "25.01" }],
      },
    });
  });
  await page.goto("/#account");
  await page.getByPlaceholder("Kraken API key").fill(apiKey);
  await page.getByPlaceholder("Kraken API secret").fill(secret);
  await page.getByRole("button", { name: "Connect Kraken" }).click();
  await expect(page.getByText("25.01")).toBeVisible();
  expect(
    await page.evaluate(() => JSON.stringify([localStorage, sessionStorage])),
  ).not.toContain(secret);
  await page.getByRole("button", { name: "Disconnect" }).click();
  await expect(page.getByPlaceholder("Kraken API secret")).toHaveValue("");
  await expect(page.getByText("25.01")).not.toBeVisible();
  expect(calls).toHaveLength(1);
});
test("hosted paper UI keeps credentials out and shows trained model reports", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByTitle("Connections", { exact: true }).first().click();
  await expect(page.getByPlaceholder("Kraken API secret")).toHaveCount(0);
  await page.getByTitle("Model lab", { exact: true }).first().click();
  await expect(page.getByText("6,997")).toBeVisible();
  await page.getByRole("button", { name: "D1 · DOGE" }).click();
  await expect(page.getByText("28 → 5")).toBeVisible();
  await page.getByRole("button", { name: "Validation" }).click();
  await expect(page.getByText("28 → 5")).not.toBeVisible();
});
