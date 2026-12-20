import { expect, test } from "@playwright/test";
import { signIn, watchErrors } from "./helpers";

test("home lists the courses and links into one", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto("/");
  await expect(page.locator(".course-card").first()).toBeVisible();
  await page
    .getByRole("link", { name: /6\.006/ })
    .first()
    .click();
  await page.waitForURL(/\/c\/MIT-6\.006$/);
  await expect(page.locator(".question").first()).toBeVisible();
  await expect(page).toHaveTitle(/6\.006/);
  await expect(page.locator('.course-link[aria-current="page"]')).toHaveCount(
    1,
  );
  expect(errors).toEqual([]);
});

test("the topic filter is in the URL and survives a refresh", async ({
  page,
}) => {
  await page.goto("/c/MIT-6.006");
  const sorting = page.getByRole("radio", { name: "sorting" });
  await sorting.click();
  await page.waitForURL(/topic=sorting/);
  await expect(sorting).toHaveAttribute("aria-checked", "true");
  await expect(page.locator(".question").first()).toBeVisible();
  const count = await page.locator(".question").count();
  expect(count).toBeGreaterThan(0);

  await page.reload();
  await expect(page.getByRole("radio", { name: "sorting" })).toHaveAttribute(
    "aria-checked",
    "true",
  );
  await expect(page.locator(".question")).toHaveCount(count);
});

test("a practice exam keeps its marks across tabs and a refresh", async ({
  page,
}) => {
  const errors = watchErrors(page);
  await page.goto("/c/MIT-6.006");
  await signIn(page);
  await page.getByRole("link", { name: "Practice exam" }).click();
  await page.waitForURL(/\/practice/);
  await page.locator("#ex-num").fill("3");
  await page.getByRole("button", { name: /Generate/ }).click();
  await page.waitForURL(/attempt=\d+/);
  const attempt = page.url();
  const gotIt = () =>
    page
      .locator(".marks")
      .first()
      .getByRole("button", { name: "Got it", exact: true });
  await gotIt().click();
  await expect(gotIt()).toHaveAttribute("aria-pressed", "true");

  // To the question bank and back: the exam is still there, with its mark.
  await page.getByRole("link", { name: "Questions", exact: true }).click();
  await page.waitForURL(/\/c\/MIT-6\.006(\?|$)/);
  await expect(page.locator(".question").first()).toBeVisible();
  await page.goBack();
  await expect(gotIt()).toHaveAttribute("aria-pressed", "true");

  // The attempt's own URL reloads it from the server.
  await page.reload();
  expect(page.url()).toBe(attempt);
  await expect(page.locator(".marks")).toHaveCount(3);
  await expect(gotIt()).toHaveAttribute("aria-pressed", "true");
  expect(errors).toEqual([]);
});

test("visitors are not offered uploads, though the page still explains them", async ({
  page,
}) => {
  await page.goto("/c/MIT-6.006");
  await expect(page.getByRole("link", { name: "Practice exam" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Upload" })).toHaveCount(0);
  await page.goto("/c/MIT-6.006/upload");
  // Reached by URL, the tab shows so the page is not orphaned, and it asks
  // for the admin key rather than offering an upload form.
  await expect(page.getByRole("link", { name: "Upload" })).toHaveAttribute(
    "aria-current",
    "page",
  );
  await expect(page.locator("main")).toContainText(/admin/i);
});

test("the Courses menu lists every course and switches to one", async ({
  page,
}) => {
  await page.goto("/c/MIT-6.006");
  const button = page.getByRole("button", { name: "Courses" });
  await button.click();
  await expect(button).toHaveAttribute("aria-expanded", "true");
  const menu = page.locator("#course-menu");
  await page.keyboard.press("Escape");
  await expect(menu).toHaveCount(0);
  await expect(button).toBeFocused();

  await button.click();
  await menu.getByRole("link", { name: /18\.06/ }).click();
  await page.waitForURL(/\/c\/MIT-18\.06$/);
  await expect(menu).toHaveCount(0);
  await expect(page.locator(".question").first()).toBeVisible();
});

test("the wordmark goes home", async ({ page }) => {
  await page.goto("/c/MIT-6.006");
  await page.getByRole("link", { name: "LearnIO home" }).click();
  await page.waitForURL((u) => u.pathname === "/");
  await expect(page.locator(".course-card").first()).toBeVisible();
});

test("an unknown course is a 404", async ({ page }) => {
  const response = await page.goto("/c/NOPE-101");
  expect(response?.status()).toBe(404);
  await expect(page.getByRole("heading", { name: "Not found" })).toBeVisible();
});
