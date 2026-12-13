import { test, expect } from "@playwright/test";
test("Read-only paper desk and historical detail", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto(process.env.DESK_URL || "http://127.0.0.1:8042");
  await page.getByLabel("Access token").fill(process.env.APEX_VIEW!);
  await page.getByText("Open workspace", { exact: false }).click();
  await expect(page.getByText("Paper equity")).toBeVisible();
  await expect(page.getByText("Stop paper trading")).toHaveCount(0);
  await page.getByText("Backtest lab").click();
  await expect(page.getByText("Stress results")).toBeVisible();
  await expect(page.locator("svg.recharts-surface").first()).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByText("Model registry").click();
  await expect(
    page.getByRole("heading", { name: "Model registry" }),
  ).toBeVisible();
  expect(
    await page.evaluate(() => document.body.scrollWidth <= innerWidth),
  ).toBeTruthy();
  expect(errors).toEqual([]);
});
