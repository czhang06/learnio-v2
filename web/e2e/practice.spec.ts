import { expect, test, type Page } from "@playwright/test";
import { signIn, watchErrors } from "./helpers";

/** Generate an exam of `count` questions on the practice page. */
async function generate(page: Page, count: number) {
  await page.locator("#ex-num").fill(String(count));
  await page.getByRole("button", { name: /Generate/ }).click();
}

function marks(page: Page, n: number) {
  return page.getByRole("group", { name: `How did question ${n} go?` });
}

/** Click a mark and wait for the server to store it. Marks are saved in the
 * background; handing in or reloading straight after could overtake them. */
async function markAs(page: Page, n: number, name: string) {
  const saved = page.waitForResponse(
    (r) => r.request().method() === "PUT" && /\/answers\/\d+$/.test(r.url()),
  );
  await marks(page, n).getByRole("button", { name }).click();
  expect((await saved).status()).toBe(204);
}

test("a practice exam from start to results, then a retry of the misses", async ({
  page,
}) => {
  const errors = watchErrors(page);
  await page.goto("/c/MIT-18.06/practice");
  await signIn(page);
  // One topic, so every question has a topic and the results have a table.
  await page.getByRole("button", { name: "eigenvalues", exact: true }).click();
  await generate(page, 3);
  await page.waitForURL(/attempt=\d+/);
  const firstAttempt = new URL(page.url()).searchParams.get("attempt");
  await expect(page.locator(".sheet .question")).toHaveCount(3);
  await expect(page.locator(".sheet-facts")).toContainText("3 questions");
  await expect(page.locator(".sheet-score-value")).toHaveText("0 of 3");

  await markAs(page, 1, "Got it");
  await markAs(page, 2, "Missed it");
  await markAs(page, 3, "Skipped");
  await expect(page.locator(".sheet-score-value")).toHaveText("1 of 3");
  await expect(page.locator(".sheet-foot")).toContainText("3 of 3 marked");
  // The margin says how it went in words, not by colour alone.
  await expect(page.locator(".question-margin").nth(1)).toHaveAttribute(
    "data-mark",
    "wrong",
  );

  await page.getByRole("button", { name: "Hand it in" }).click();
  const results = page.getByRole("region", { name: "Results" });
  await expect(results.getByRole("heading", { name: "Results" })).toBeFocused();
  await expect(results.locator(".results-score")).toHaveText(
    "1 of 2 right, 1 skipped",
  );
  const row = results.getByRole("row", { name: /eigenvalues/ });
  await expect(row.getByRole("cell")).toHaveText(["1", "1"]); // right, wrong: all three are on it, the skip does not count
  // Handed in: the marks can no longer be changed.
  await expect(page.locator(".sheet .marks")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Hand it in" })).toHaveCount(0);

  await results
    .getByRole("button", { name: "Retry the 2 you got wrong or skipped" })
    .click();
  await page.waitForURL(
    (u) =>
      !!u.searchParams.get("attempt") &&
      u.searchParams.get("attempt") !== firstAttempt,
  );
  await expect(
    page.getByRole("heading", { name: "Practice exam", level: 2 }).last(),
  ).toBeFocused();
  await expect(page.locator(".sheet .question")).toHaveCount(2);
  await expect(page.locator(".sheet-score-value")).toHaveText("0 of 2");

  // Both attempts are in the history; reopening the first shows its results.
  const history = page.getByRole("region", { name: "Past attempts" });
  await expect(history.locator("li")).toHaveCount(2);
  await expect(history).toContainText("1 right, 1 wrong, 1 skipped");
  await history
    .locator("li", { hasText: "1 right, 1 wrong, 1 skipped" })
    .getByRole("button")
    .click();
  await page.waitForURL(new RegExp(`attempt=${firstAttempt}$`));
  await expect(page.locator(".results-score")).toHaveText(
    "1 of 2 right, 1 skipped",
  );
  expect(errors).toEqual([]);
});

test("pressing a mark again clears it", async ({ page }) => {
  await page.goto("/c/MIT-18.06/practice");
  await signIn(page);
  await generate(page, 2);
  await page.waitForURL(/attempt=\d+/);
  const gotIt = marks(page, 1).getByRole("button", { name: "Got it" });
  await markAs(page, 1, "Got it");
  await expect(gotIt).toHaveAttribute("aria-pressed", "true");
  await markAs(page, 1, "Got it");
  await expect(gotIt).toHaveAttribute("aria-pressed", "false");
  await expect(page.locator(".sheet-foot")).toContainText("0 of 2 marked");
  // And the server agrees after a reload.
  await page.reload();
  await expect(
    marks(page, 1).getByRole("button", { name: "Got it" }),
  ).toHaveAttribute("aria-pressed", "false");
});

test("a visitor's exam has no marks and invites them to sign in", async ({
  page,
}) => {
  await page.goto("/c/MIT-18.06/practice");
  await expect(page.locator(".guest-hint")).toContainText(
    "to mark your answers",
  );
  await generate(page, 4);
  await expect(page.locator(".sheet .question")).toHaveCount(4);
  await expect(page.locator(".sheet .marks")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Hand it in" })).toHaveCount(0);
  expect(new URL(page.url()).searchParams.get("attempt")).toBeNull();
  await expect(
    page.getByRole("button", { name: "Generate another exam" }),
  ).toBeVisible();
});

test("an exam on one topic only asks about that topic", async ({ page }) => {
  await page.goto("/c/MIT-18.06/practice");
  const topic = page.getByRole("button", { name: "eigenvalues", exact: true });
  await topic.click();
  await expect(topic).toHaveAttribute("aria-pressed", "true");
  await generate(page, 5);
  const questions = page.locator(".sheet .question");
  await expect(questions.first()).toBeVisible();
  const n = await questions.count();
  expect(n).toBeGreaterThan(0);
  for (let i = 0; i < n; i++) {
    await expect(questions.nth(i).locator(".question-topics")).toContainText(
      "eigenvalues",
    );
  }
  // The syllabus shows which topics this exam covers.
  await expect(
    page.locator('.syllabus-topic[data-state="open"]', {
      hasText: "eigenvalues",
    }),
  ).toBeVisible();
});

test("another course's practice page does not show this course's exam", async ({
  page,
}) => {
  await page.goto("/c/MIT-18.06/practice");
  await generate(page, 2);
  await expect(page.locator(".sheet .question")).toHaveCount(2);
  await page.getByRole("button", { name: "Courses" }).click();
  await page
    .locator("#course-menu")
    .getByRole("link", { name: /6\.006/ })
    .click();
  await page.waitForURL(/\/c\/MIT-6\.006$/);
  await page.getByRole("link", { name: "Practice exam" }).click();
  await page.waitForURL(/MIT-6\.006\/practice/);
  await expect(page.locator(".sheet")).toHaveCount(0);
});

test("handing in with unmarked questions asks first", async ({ page }) => {
  await page.goto("/c/MIT-18.06/practice");
  await signIn(page);
  await generate(page, 3);
  await page.waitForURL(/attempt=\d+/);
  await markAs(page, 1, "Got it");

  const handIn = page.getByRole("button", { name: "Hand it in" });
  await handIn.click();
  // Not handed in yet: an inline question, with focus on it.
  const question = page.locator("#handin-confirm-text");
  await expect(question).toBeFocused();
  await expect(question).toContainText("2 questions aren't marked yet");
  await expect(page.getByRole("heading", { name: "Results" })).toHaveCount(0);

  // Escape backs out, and focus returns to Hand it in.
  await page.keyboard.press("Escape");
  await expect(question).toHaveCount(0);
  await expect(handIn).toBeFocused();

  // Go to question 2 takes you to the first unmarked question's marks.
  await handIn.click();
  await page.getByRole("button", { name: "Go to question 2" }).click();
  await expect(
    marks(page, 2).getByRole("button", { name: "Got it" }),
  ).toBeFocused();

  // Marking the rest drops the question; then handing in goes straight through.
  await markAs(page, 2, "Missed it");
  await handIn.click();
  await expect(page.locator("#handin-confirm-text")).toContainText(
    "1 question isn't marked yet",
  );
  await markAs(page, 3, "Skipped");
  await expect(page.locator("#handin-confirm-text")).toHaveCount(0);
  await handIn.click();
  await expect(page.getByRole("heading", { name: "Results" })).toBeFocused();
});

test("Hand it in anyway hands in with the blanks as not marked", async ({
  page,
}) => {
  await page.goto("/c/MIT-18.06/practice");
  await signIn(page);
  await generate(page, 2);
  await page.waitForURL(/attempt=\d+/);
  await markAs(page, 1, "Got it");
  await page.getByRole("button", { name: "Hand it in" }).click();
  await page.getByRole("button", { name: "Hand it in anyway" }).click();
  await expect(page.getByRole("heading", { name: "Results" })).toBeFocused();
  await expect(page.locator(".results-score")).toHaveText(
    "1 of 1 right, 1 not marked",
  );
});
