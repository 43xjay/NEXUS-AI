import { test, expect } from "@playwright/test";

// UI fixtures only. Every private route terminates here, including unexpected calls.
test("view-only access and reconciliation cannot dispatch orders", async ({
  page,
}) => {
  const calls: string[] = [];
  const row = {
    venue: "Coinbase",
    symbol: "SOL",
    side: "BUY",
    id: "22b78298-f5b1-49fa-a283-b636f54c1328",
    time: 1700000000,
    qty: "1",
    price: "50",
    status: "Dispatching",
    maxFee: "0.5",
  };
  await page.route("**/api/paper/state", async (route) => {
    const res = await route.fetch();
    const state = await res.json();
    state.live.recovery.Coinbase = true;
    state.live.orders = [row];
    state.live.unresolved = [row];
    await route.fulfill({ json: state });
  });
  await page.route("**/api/live/**", async (route) => {
    const action = route.request().url().split("/").pop()!;
    calls.push(action);
    const request = route.request().postDataJSON();
    if (action === "reconcile") {
      expect(request).toEqual({ id: row.id });
      return route.fulfill({
        status: 409,
        json: { detail: "No unique Coinbase order found" },
      });
    }
    if (action === "account") {
      expect(request).toEqual({ venue: "Coinbase", symbol: "SOL" });
      return route.fulfill({
        json: {
          ...request,
          time: row.time,
          cash: "33",
          base: "0",
          permissions: "View only",
        },
      });
    }
    await route.abort();
  });
  await page.goto("/");
  await page.getByText(/Live order awaiting verification/).click();
  await expect(page.getByText(row.id, { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Check exchange records" }).click();
  await expect(page.getByRole("alert")).toContainText(
    "No unique Coinbase order found",
  );
  await expect(page.getByText("Trading locked")).toBeVisible();
  await page.getByRole("button", { name: "Check account access" }).click();
  await expect(page.getByText("View only", { exact: true })).toBeVisible();
  await expect(page.getByText("Verify account and review")).toBeDisabled();
  expect(calls).toEqual(["reconcile", "account"]);
});

test("live avatar uses only the selected session decision", async ({
  page,
}) => {
  const calls: string[] = [];
  await page.route("**/api/live/**", async (route) => {
    calls.push(route.request().url());
    await route.abort();
  });
  await page.route("**/api/paper/state", async (route) => {
    const state = await (await route.fetch()).json();
    Object.assign(state, { fresh: true, emergency: false, error: null });
    const sample = await (await page.request.get("/api/demo/state")).json();
    state.quotes = sample.quotes;
    state.signals = sample.signals;
    Object.assign(state.signals.DOT, {
      decision: "BUY",
      reason: "Paper fixture",
    });
    state.live.running = true;
    state.live.session = {
      venue: "Kraken",
      symbol: "DOT",
      decision: "SELL",
      reason: "Stop trigger",
      base: "1",
      cash: "33",
      until: state.time + 60,
    };
    await route.fulfill({ json: state });
  });
  await page.goto("/");
  await page.getByText(/LIVE SESSION ACTIVE/).click();
  await expect(page.locator(".thought")).toContainText(
    "SELL · DOT/USD · Stop trigger",
  );
  await expect(page.locator(".orb")).toHaveClass(/red/);
  await expect(page.getByLabel("Inspect DOT")).toHaveClass(/held/);
  await expect(page.getByText("Stop live session")).toBeVisible();
  expect(calls).toEqual([]);
});
