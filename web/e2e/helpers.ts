import { expect, type Page } from "@playwright/test";

/** A fresh test account each time, so tests never share follows or marks. */
export function testUser(prefix: string): string {
  return `${prefix}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}`;
}

/** Sign in through the top bar with the development test account, and
 * wait to be back on the page we started from. */
export async function signIn(
  page: Page,
  name = testUser("e2e"),
): Promise<string> {
  const from = new URL(page.url()).pathname;
  await page.getByRole("button", { name: "Sign in" }).first().click();
  await page.waitForURL(/\/signin/);
  await page.locator('input[name="username"]').fill(name);
  await page.getByRole("button", { name: /test account/i }).click();
  await page.waitForURL((u) => u.pathname === from);
  await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible();
  return name;
}

/** The browser abandons a view transition when another navigation starts
 * before it finishes (going back quickly, say) and reports it as an error.
 * Nothing breaks, so it is not counted. */
const HARMLESS = [/Transition was skipped/];

/** Collect uncaught errors and console errors on a page. */
export function watchErrors(page: Page): string[] {
  const errors: string[] = [];
  const add = (text: string) => {
    if (!HARMLESS.some((re) => re.test(text))) errors.push(text);
  };
  page.on("pageerror", (e) => add(String(e)));
  page.on("console", (m) => {
    if (m.type() === "error") add(m.text());
  });
  return errors;
}
