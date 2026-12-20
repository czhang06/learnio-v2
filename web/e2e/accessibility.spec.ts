import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

const pages = [
  "/",
  "/c/MIT-6.006",
  "/c/MIT-6.006?topic=sorting",
  "/c/MIT-6.006/practice",
  "/c/MIT-6.006/upload",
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
        const { violations } = await new AxeBuilder({ page })
          .withTags([
            "wcag2a",
            "wcag2aa",
            "wcag21aa",
            "wcag22aa",
            "best-practice",
          ])
          .analyze();
        expect(
          violations.map(
            (v) => `${v.impact} ${v.id}: ${v.nodes.length} node(s)`,
          ),
        ).toEqual([]);
      });
    }
  });
}
