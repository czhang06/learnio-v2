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
  // Saved only is its own toggle, not one of the topics.
  const saved = page.getByRole("button", { name: "Saved only" });
  await expect(saved).toHaveAttribute("aria-pressed", "false");
  await saved.click();
  await page.waitForURL(/saved=1/);
  await expect(saved).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator(".question")).toHaveCount(1);
  await expect(page.getByRole("radio", { name: "All topics" })).toHaveAttribute(
    "aria-checked",
    "true",
  );
  await page.reload();
  await expect(
    page.getByRole("button", { name: "Saved only" }),
  ).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator(".question")).toHaveCount(1);
});

test("Saved only narrows by topic too, and turns off again", async ({
  page,
}) => {
  await page.goto("/c/MIT-6.006");
  await signIn(page);
  // Save the first question, and note one of its topics.
  const first = page
    .locator(".question", { has: page.locator(".question-topics") })
    .first();
  const topicsText = (await first.locator(".question-topics").textContent()) ?? "";
  const topic = topicsText.replace(/^On /, "").split(",")[0].trim();
  expect(topic).not.toBe("");
  const stored = page.waitForResponse(
    (r) =>
      r.request().method() === "PUT" && /\/api\/me\/saved\/\d+$/.test(r.url()),
  );
  await first.getByRole("button", { name: /Save for later/ }).click();
  expect((await stored).status()).toBe(204);

  const saved = page.getByRole("button", { name: "Saved only" });
  await saved.click();
  await expect(page.locator(".question")).toHaveCount(1);

  // A topic the saved question is on keeps it; the URL carries both.
  await page.getByRole("radio", { name: topic, exact: true }).click();
  await page.waitForURL(
    (u) => u.searchParams.get("saved") === "1" && u.searchParams.get("topic") === topic,
  );
  await expect(page.locator(".question")).toHaveCount(1);

  // Off again: the topic's whole bank, not just the saved question.
  await saved.click();
  await expect(saved).toHaveAttribute("aria-pressed", "false");
  await page.waitForURL((u) => !u.searchParams.has("saved"));
  await expect.poll(() => page.locator(".question").count()).toBeGreaterThan(1);
  for (const q of await page.locator(".question-topics").all())
    await expect(q).toContainText(topic);

  // The topic radios are still one tab stop; Saved only is a separate one.
  await saved.focus();
  await page.keyboard.press("Tab");
  await expect(page.getByRole("radio", { name: topic, exact: true })).toBeFocused();
});
