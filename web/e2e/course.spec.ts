import { expect, test } from "@playwright/test";
import { watchErrors } from "./helpers";

// MIT 18.06 (linear algebra): printed maths, so questions come as images.

test("the 18.06 page shows its topics and questions as printed", async ({
  page,
}) => {
  const errors = watchErrors(page);
  await page.goto("/c/MIT-18.06");
  await expect(page).toHaveTitle(/18\.06/);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("MIT 18.06");
  const topics = page.getByRole("radiogroup", { name: "Topic" });
  await expect(
    topics.getByRole("radio", { name: "All topics" }),
  ).toHaveAttribute("aria-checked", "true");
  await expect(
    topics.getByRole("radio", { name: "eigenvalues" }),
  ).toBeVisible();

  const first = page.locator(".question").first();
  const image = first.locator("img.question-image");
  await expect(image).toBeVisible();
  await expect(image).toHaveAttribute("alt", /^Question 1: /);
  // Images load (a broken image has no natural width).
  await expect
    .poll(() => image.evaluate((img: HTMLImageElement) => img.naturalWidth))
    .toBeGreaterThan(0);
  // The text version is one click away.
  await first.getByText("Show as text").click();
  await expect(first.locator(".question-as-text")).toHaveAttribute("open", "");
  expect(errors).toEqual([]);
});

test("Show more loads the rest of the course, then goes away", async ({
  page,
}) => {
  await page.goto("/c/MIT-18.06");
  const questions = page.locator(".question");
  await expect(questions).toHaveCount(20);
  const more = page.getByRole("button", { name: "Show more questions" });
  let count = 20;
  for (let i = 0; i < 10 && (await more.isVisible()); i++) {
    await more.click();
    await expect.poll(() => questions.count()).toBeGreaterThan(count);
    count = await questions.count();
    // Wait for the button to settle (it hides while loading).
    await expect(page.getByText("Loading more questions…")).toHaveCount(0);
  }
  await expect(more).toHaveCount(0);
  expect(count).toBeGreaterThan(20);
  // Numbering continues across pages, with no repeats.
  await expect(questions.last().locator(".question-number")).toHaveText(
    String(count).padStart(2, "0"),
  );
});

test("arrow keys move through the topics and the URL follows", async ({
  page,
}) => {
  await page.goto("/c/MIT-18.06");
  const all = page.getByRole("radio", { name: "All topics" });
  await all.focus();
  await page.keyboard.press("ArrowRight");
  const second = page.getByRole("radio").nth(1);
  await expect(second).toBeFocused();
  await expect(second).toHaveAttribute("aria-checked", "true");
  const name = (await second.textContent())!.trim();
  await page.waitForURL((u) => u.searchParams.get("topic") === name);
  await page.keyboard.press("End");
  await expect(page.getByRole("radio").last()).toHaveAttribute(
    "aria-checked",
    "true",
  );
  await page.keyboard.press("Home");
  await expect(all).toBeFocused();
  await expect(all).toHaveAttribute("aria-checked", "true");
  await page.waitForURL((u) => !u.searchParams.has("topic"));
});

test("a topic link for 18.06 shows only that topic", async ({ page }) => {
  await page.goto("/c/MIT-18.06?topic=determinants");
  await expect(
    page.getByRole("radio", { name: "determinants" }),
  ).toHaveAttribute("aria-checked", "true");
  const questions = page.locator(".question");
  await expect(questions.first()).toBeVisible();
  const n = await questions.count();
  for (let i = 0; i < n; i++) {
    await expect(questions.nth(i).locator(".question-topics")).toContainText(
      "determinants",
    );
  }
});

test("a topic the course does not have shows a way back", async ({ page }) => {
  await page.goto("/c/MIT-18.06?topic=no-such-topic");
  await expect(page.getByText("No questions on this topic yet")).toBeVisible();
  await page.getByRole("button", { name: "Show all topics" }).click();
  await expect(page.locator(".question").first()).toBeVisible();
  await expect(page.getByRole("radio", { name: "All topics" })).toHaveAttribute(
    "aria-checked",
    "true",
  );
});

test("18.06's practice page offers 18.06's topics", async ({ page }) => {
  await page.goto("/c/MIT-18.06/practice");
  for (const t of ["eigenvalues", "determinants", "least squares"]) {
    await expect(
      page.getByRole("button", { name: t, exact: true }),
    ).toBeVisible();
  }
  await expect(
    page.getByRole("button", { name: "sorting", exact: true }),
  ).toHaveCount(0);
});
