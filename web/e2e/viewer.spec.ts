import { expect, test } from "@playwright/test";

// MIT 18.06's questions are printed maths, shown as images.

test("Enlarge opens the question full screen; Escape closes it and returns focus", async ({
  page,
}) => {
  await page.goto("/c/MIT-18.06");
  const first = page.locator(".question").first();
  const enlarge = first.getByRole("button", { name: "Enlarge question 1", exact: true });
  await expect(enlarge).toHaveAttribute("aria-haspopup", "dialog");
  await enlarge.click();

  const dialog = page.getByRole("dialog", { name: "Question 1" });
  await expect(dialog).toBeVisible();
  // The same image, with the same alt text, drawn larger than in the list.
  const big = dialog.locator("img");
  await expect(big).toHaveAttribute("alt", /^Question 1: /);
  const inline = await first.locator("img.question-image").boundingBox();
  const zoomed = await big.boundingBox();
  expect(zoomed!.width).toBeGreaterThan(inline!.width);
  // Focus starts inside, on Close, and the page behind is inert.
  await expect(dialog.getByRole("button", { name: "Close" })).toBeFocused();
  await expect(dialog.getByRole("link", { name: "Open image" })).toHaveAttribute(
    "href",
    /\/q-images\//,
  );

  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
  await expect(enlarge).toBeFocused();
});

test("focus stays in the viewer, and Close closes it", async ({ page }) => {
  await page.goto("/c/MIT-18.06");
  const enlarge = page.getByRole("button", { name: "Enlarge question 2", exact: true });
  await enlarge.click();
  const dialog = page.getByRole("dialog", { name: "Question 2" });
  await expect(dialog).toBeVisible();
  // Tab through every control twice: focus never lands on the page behind.
  for (let i = 0; i < 8; i++) {
    await page.keyboard.press("Tab");
    const inside = await page.evaluate(
      () =>
        document.activeElement === document.body ||
        !!document.activeElement?.closest("dialog[open]"),
    );
    expect(inside).toBe(true);
  }
  // Fit to screen is a toggle.
  const fit = dialog.getByRole("button", { name: /^Fit/ });
  await fit.click();
  await expect(fit).toHaveAttribute("aria-pressed", "true");
  await dialog.getByRole("button", { name: "Close" }).click();
  await expect(dialog).toHaveCount(0);
  await expect(enlarge).toBeFocused();
});

test("a tap on the printed question opens the viewer too", async ({ page }) => {
  await page.goto("/c/MIT-18.06");
  await page.locator(".question").first().locator("img.question-image").click();
  await expect(page.getByRole("dialog", { name: "Question 1" })).toBeVisible();
});
