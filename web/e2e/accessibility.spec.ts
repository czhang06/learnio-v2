import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { signIn } from "./helpers";

const pages = [
  "/",
  "/c/MIT-6.006",
  "/c/MIT-6.006?topic=sorting",
  "/c/MIT-6.006/practice",
  "/c/MIT-6.006/upload",
  "/c/MIT-18.06",
  "/c/MIT-18.06/practice",
  "/signin",
  "/guide",
  "/c/NOPE-101",
];

for (const scheme of ["light", "dark"] as const) {
  test.describe(`${scheme} mode`, () => {
    test.use({ colorScheme: scheme });
    for (const path of pages) {
      test(`no axe violations on ${path}`, async ({ page }) => {
        await page.goto(path, { waitUntil: "networkidle" });
        expect(await violations(page)).toEqual([]);
      });
    }

    test("no axe violations on a marked and handed-in practice exam", async ({
      page,
    }) => {
      await page.goto("/c/MIT-18.06/practice");
      await signIn(page);
      await page.locator("#ex-num").fill("2");
      await page.getByRole("button", { name: /Generate/ }).click();
      await page.waitForURL(/attempt=\d+/);
      const saved = page.waitForResponse((r) =>
        /\/answers\/\d+$/.test(r.url()),
      );
      await page
        .getByRole("group", { name: "How did question 1 go?" })
        .getByRole("button", { name: "Missed it" })
        .click();
      await saved;
      // Marked, not yet handed in: the marking controls are on screen.
      expect(await violations(page)).toEqual([]);
      // Question 2 is unmarked, so handing in asks first.
      await page.getByRole("button", { name: "Hand it in" }).click();
      await expect(page.locator("#handin-confirm-text")).toBeFocused();
      expect(await violations(page)).toEqual([]);
      await page.getByRole("button", { name: "Hand it in anyway" }).click();
      await expect(
        page.getByRole("heading", { name: "Results" }),
      ).toBeFocused();
      expect(await violations(page)).toEqual([]);
    });
  });
}

test.describe("question image viewer", () => {
  for (const scheme of ["light", "dark"] as const) {
    test(`no axe violations with the viewer open (${scheme})`, async ({
      page,
    }) => {
      await page.emulateMedia({ colorScheme: scheme });
      await page.goto("/c/MIT-18.06", { waitUntil: "networkidle" });
      await page
        .getByRole("button", { name: "Enlarge question 1", exact: true })
        .click();
      await expect(page.getByRole("dialog", { name: "Question 1" })).toBeVisible();
      expect(await violations(page)).toEqual([]);
    });
  }
});

async function violations(page: Page): Promise<string[]> {
  // Let entrance animations finish: text caught mid-fade is reported as low
  // contrast though nobody reads it then.
  await page.evaluate(() =>
    Promise.all(
      document
        .getAnimations()
        .filter((a) => a.effect?.getComputedTiming().iterations !== Infinity)
        .map((a) => a.finished.catch(() => null)),
    ),
  );
  const { violations } = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa", "best-practice"])
    .analyze();
  return violations.map(
    (v) => `${v.impact} ${v.id}: ${v.nodes.length} node(s)`,
  );
}
