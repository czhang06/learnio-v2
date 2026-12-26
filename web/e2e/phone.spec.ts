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

test("on a phone the top bar is one row, and still reaches every course, help and sign-in", async ({
  page,
}) => {
  await page.goto("/c/MIT-18.06");
  const bar = await page.locator(".topbar").boundingBox();
  expect(bar!.height).toBeLessThan(64);
  // The Courses button names the course you're on.
  const courses = page.getByRole("button", { name: /Courses/ });
  await expect(courses).toContainText("MIT 18.06");
  await expect(page.getByRole("link", { name: "Help" })).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Sign in" }).first(),
  ).toBeVisible();
});

test("on a phone a printed question can be read full screen", async ({
  page,
}) => {
  await page.goto("/c/MIT-18.06");
  const first = page.locator(".question").first();
  const inline = await first.locator("img.question-image").boundingBox();
  await first.getByRole("button", { name: "Enlarge question 1", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "Question 1" });
  const big = await dialog.locator("img").boundingBox();
  // At reading size it is wider than the screen, and pans.
  expect(big!.width).toBeGreaterThan(page.viewportSize()!.width);
  expect(big!.width).toBeGreaterThan(inline!.width * 1.5);
  await expect(dialog.getByText(/Drag sideways/)).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
});
