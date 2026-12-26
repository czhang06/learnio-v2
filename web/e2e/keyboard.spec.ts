import { expect, test, type Locator, type Page } from "@playwright/test";
import { signIn } from "./helpers";

/** Press Tab until `target` has focus; fail if it takes more than `max` presses. */
async function tabTo(page: Page, target: Locator, max = 60) {
  for (let i = 0; i < max; i++) {
    await page.keyboard.press("Tab");
    if (await target.evaluate((el) => el === document.activeElement)) return;
  }
  throw new Error(`never reached ${target} by Tab`);
}

/** A short description of each of the first `n` tab stops, in order, with
 * whether a focus indicator is drawn on it. */
async function tabStops(page: Page, n: number) {
  const stops: { name: string; indicator: boolean }[] = [];
  for (let i = 0; i < n; i++) {
    await page.keyboard.press("Tab");
    stops.push(
      await page.evaluate(() => {
        const el = document.activeElement as HTMLElement;
        const style = getComputedStyle(el);
        const outline =
          style.outlineStyle !== "none" && parseFloat(style.outlineWidth) >= 1;
        const shadow = style.boxShadow !== "none";
        const label =
          el.getAttribute("aria-label") ||
          el.textContent?.replace(/\s+/g, " ").trim() ||
          el.getAttribute("name") ||
          el.tagName;
        return { name: label.slice(0, 40), indicator: outline || shadow };
      }),
    );
  }
  return stops;
}

test("the first tab stop skips to the questions", async ({ page }) => {
  await page.goto("/c/MIT-18.06");
  await page.keyboard.press("Tab");
  const skip = page.getByRole("link", { name: "Skip to questions" });
  await expect(skip).toBeFocused();
  await expect(skip).toBeInViewport();
  await page.keyboard.press("Enter");
  await expect(page.locator("#question-list")).toBeFocused();
  // The next Tab continues from the questions, not from the top bar.
  await page.keyboard.press("Tab");
  const inList = await page.evaluate(
    () =>
      !!document.activeElement?.closest(".questions, .below-sheet, .question"),
  );
  expect(inList).toBe(true);
});

test("outside a question bank the skip link goes to the content", async ({
  page,
}) => {
  await page.goto("/");
  await page.keyboard.press("Tab");
  await expect(
    page.getByRole("link", { name: "Skip to content" }),
  ).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.locator("#main")).toBeFocused();
});

test("tab order follows the page, every stop shows focus, and topics are one stop", async ({
  page,
}) => {
  await page.goto("/c/MIT-18.06");
  await expect(page.locator(".question").first()).toBeVisible();
  // The account controls render once the session is known.
  await expect(
    page.getByRole("button", { name: "Sign in" }).first(),
  ).toBeVisible();
  const stops = await tabStops(page, 14);
  const names = stops.map((s) => s.name);
  const at = (re: RegExp) => names.findIndex((n) => re.test(n));
  const order = [
    at(/^Skip to questions$/),
    at(/^LearnIO home$/),
    at(/^Courses$/),
    at(/How it works/),
    at(/^Sign in$/),
    at(/^Questions$/),
    at(/^Practice exam$/),
    at(/^All topics$/),
  ];
  expect(order, names.join(" | ")).not.toContain(-1);
  expect([...order].sort((a, b) => a - b)).toEqual(order);
  // The topic radiogroup is a single tab stop: after All topics comes the
  // list, not the next topic.
  expect(names).not.toContain("eigenvalues");
  expect(
    stops.filter((s) => !s.indicator).map((s) => s.name),
    "tab stops without a visible focus indicator",
  ).toEqual([]);
});

test("the Courses menu works from the keyboard alone", async ({ page }) => {
  await page.goto("/c/MIT-18.06");
  const button = page.getByRole("button", { name: "Courses" });
  await tabTo(page, button);
  await page.keyboard.press("Enter");
  await expect(button).toHaveAttribute("aria-expanded", "true");
  const menu = page.locator("#course-menu");
  await page.keyboard.press("Tab");
  const firstLink = menu.getByRole("link").first();
  await expect(firstLink).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(menu).toHaveCount(0);
  await expect(button).toBeFocused();

  await page.keyboard.press("Space");
  await expect(button).toHaveAttribute("aria-expanded", "true");
  const target = menu.getByRole("link", { name: /6\.006/ });
  await tabTo(page, target, 10);
  await page.keyboard.press("Enter");
  await page.waitForURL(/\/c\/MIT-6\.006$/);
  await expect(menu).toHaveCount(0);
});

test("a practice exam can be taken with the keyboard alone", async ({
  page,
}) => {
  await page.goto("/c/MIT-18.06/practice");
  await signIn(page);
  const count = page.locator("#ex-num");
  await tabTo(page, count);
  await page.keyboard.press("ControlOrMeta+a");
  await page.keyboard.type("2");
  await page.keyboard.press("Enter"); // submits the form
  await page.waitForURL(/attempt=\d+/);
  await expect(page.locator(".sheet .question")).toHaveCount(2);

  for (const [n, name] of [
    [1, "Got it"],
    [2, "Missed it"],
  ] as const) {
    const mark = page
      .getByRole("group", { name: `How did question ${n} go?` })
      .getByRole("button", { name });
    await tabTo(page, mark);
    const saved = page.waitForResponse((r) => /\/answers\/\d+$/.test(r.url()));
    await page.keyboard.press("Space");
    await saved;
    await expect(mark).toHaveAttribute("aria-pressed", "true");
  }

  await tabTo(page, page.getByRole("button", { name: "Hand it in" }));
  await page.keyboard.press("Enter");
  // Handing in removes the button; focus moves to the results, not the page top.
  await expect(page.getByRole("heading", { name: "Results" })).toBeFocused();
  await expect(page.locator(".results-score")).toHaveText("1 of 2 right");

  const retry = page.getByRole("button", { name: /^Retry the 1 / });
  await tabTo(page, retry, 10);
  await page.keyboard.press("Enter");
  await expect(
    page.getByRole("heading", { name: "Practice exam", level: 2 }).last(),
  ).toBeFocused();
  await expect(page.locator(".sheet .question")).toHaveCount(1);
});

test("sign-in and sign-out are reachable by keyboard", async ({ page }) => {
  await page.goto("/c/MIT-18.06");
  const signInButton = page.getByRole("button", { name: "Sign in" }).first();
  await tabTo(page, signInButton);
  await page.keyboard.press("Enter");
  await page.waitForURL(/\/signin/);
  const username = page.locator('input[name="username"]');
  await tabTo(page, username);
  await page.keyboard.type(`kb-${Date.now().toString(36)}`);
  await page.keyboard.press("Enter");
  await page.waitForURL((u) => u.pathname === "/c/MIT-18.06");
  const signOut = page.getByRole("button", { name: "Sign out" });
  await tabTo(page, signOut);
  await expect(signOut).toBeFocused();
});

// BUG: the Courses menu closes on a click outside it, but not when keyboard
// focus leaves it. Tabbing past the last course leaves the panel open over
// the page while focus moves on underneath it (WCAG 2.4.11, focus not
// obscured). Expected to fail until CourseMenu closes on focusout.
test.fail(
  "the Courses menu closes when Tab moves focus out of it",
  async ({ page }) => {
    await page.goto("/c/MIT-18.06");
    const button = page.getByRole("button", { name: "Courses" });
    await tabTo(page, button);
    await page.keyboard.press("Enter");
    const menu = page.locator("#course-menu");
    const links = await menu.getByRole("link").count();
    for (let i = 0; i <= links; i++) await page.keyboard.press("Tab");
    // Focus is now past the last course link.
    expect(
      await menu.evaluate((el) => el.contains(document.activeElement)),
    ).toBe(false);
    await expect(menu).toHaveCount(0, { timeout: 3_000 });
  },
);
