import { expect, test } from "@playwright/test";

test("on a phone the Courses menu opens below the bar and fits the screen", async ({
  page,
}) => {
  await page.goto("/c/MIT-6.006");
  await page.getByRole("button", { name: "Courses" }).click();
  const menu = page.locator("#course-menu");
  await expect(menu).toBeVisible();
  const bar = await page.locator(".topbar").boundingBox();
  const box = await menu.boundingBox();
  const width = page.viewportSize()!.width;
  expect(box!.y).toBeGreaterThanOrEqual(bar!.y + bar!.height - 1);
  expect(box!.x).toBeGreaterThanOrEqual(0);
  expect(box!.x + box!.width).toBeLessThanOrEqual(width);
});

test("pages do not scroll sideways on a phone", async ({ page }) => {
  for (const path of [
    "/",
    "/c/MIT-6.006",
    "/c/MIT-6.006/practice",
    "/signin",
  ]) {
    await page.goto(path, { waitUntil: "networkidle" });
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - window.innerWidth,
    );
    expect(overflow, path).toBeLessThanOrEqual(0);
  }
});
