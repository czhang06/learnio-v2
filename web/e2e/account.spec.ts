import { expect, test } from "@playwright/test";
import { signIn } from "./helpers";

test("signing in returns to the page you were on", async ({ page }) => {
  await page.goto("/c/MIT-18.06");
  await signIn(page);
  expect(new URL(page.url()).pathname).toBe("/c/MIT-18.06");
});

test("a failed sign-in explains itself on the sign-in page", async ({
  page,
}) => {
  await page.goto("/signin?error=AccessDenied");
  await expect(page.locator(".notice-error")).toHaveText(
    "Sign-in was cancelled or refused.",
  );
});

test("Following says Unfollow when pointed at, and unfollowing works", async ({
  page,
}) => {
  await page.goto("/c/MIT-6.006");
  await signIn(page);
  const follow = page.locator(".follow-button");
  await follow.click();
  await expect(follow).toHaveAttribute("aria-pressed", "true");
  await page.mouse.move(0, 0);
  await expect(follow).toHaveText(/Following/i);
  await follow.hover();
  await expect(follow).toHaveText(/Unfollow/i);
  await follow.click();
  await expect(follow).toHaveAttribute("aria-pressed", "false");
});

test("a followed course is in the top bar and first on the home page", async ({
  page,
}) => {
  await page.goto("/c/MIT-18.06");
  await signIn(page);
  await page.locator(".follow-button").click();
  await expect(page.locator(".follow-button")).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await page.goto("/c/MIT-6.006");
  await expect(page.locator(".course-list .course-link")).toHaveText([
    /18\.06/,
    /6\.006/,
  ]);
  await page.goto("/");
  await expect(page.locator("#your-courses")).toBeVisible();
});

test("saved questions have their own view, kept in the URL", async ({
  page,
}) => {
  await page.goto("/c/MIT-6.006");
  await signIn(page);
  // Wait for the save to reach the server: the Saved view reads it back.
  const stored = page.waitForResponse(
    (r) =>
      r.request().method() === "PUT" && /\/api\/me\/saved\/\d+$/.test(r.url()),
  );
  await page
    .getByRole("button", { name: /Save for later/ })
    .first()
    .click();
  expect((await stored).status()).toBe(204);
  const saved = page.getByRole("radio", { name: "Saved" });
  await saved.click();
  await page.waitForURL(/saved=1/);
  await expect(page.locator(".question")).toHaveCount(1);
  await page.reload();
  await expect(page.getByRole("radio", { name: "Saved" })).toHaveAttribute(
    "aria-checked",
    "true",
  );
  await expect(page.locator(".question")).toHaveCount(1);
});
