import path from "node:path";
import { expect, test } from "@playwright/test";

/**
 * Uploading as an admin, through the site's own unlock: the admin key the
 * API was started with (ADMIN_KEY, set for both servers in CI). The PDF is
 * one the demo seed already loaded, so its questions are all known and the
 * bank the other tests read does not change.
 */
const adminKey = process.env.E2E_ADMIN_KEY ?? process.env.ADMIN_KEY;
const seededPdf = path.resolve(
  __dirname,
  "../../data/ocw/18-06-linear-algebra-spring-2010/exam1.pdf",
);

test.describe("upload as an admin", () => {
  test.skip(
    !adminKey,
    "needs ADMIN_KEY (or E2E_ADMIN_KEY): the API's admin key",
  );

  test("a wrong admin key is refused with an explanation", async ({ page }) => {
    await page.goto("/c/MIT-18.06/upload");
    await page.getByRole("button", { name: "I have an admin key" }).click();
    const field = page.getByLabel("Admin key");
    await expect(field).toBeFocused();
    await field.fill("not-the-key");
    await page.getByRole("button", { name: "Unlock" }).click();
    await expect(page.locator(".notice-error")).toHaveText(
      "That key isn't right. Check it and try again.",
    );
    await expect(page.locator("#up-file")).toHaveCount(0);
  });

  test("unlocking with the key, then uploading a PDF", async ({ page }) => {
    await page.goto("/c/MIT-18.06/upload");
    await expect(page.getByRole("button", { name: "Add course" })).toHaveCount(
      0,
    );
    await page.getByRole("button", { name: "I have an admin key" }).click();
    await page.getByLabel("Admin key").fill(adminKey!);
    await page.getByRole("button", { name: "Unlock" }).click();

    const submit = page.getByRole("button", { name: "Upload to MIT 18.06" });
    await expect(submit).toBeDisabled();

    // Something that is not a PDF is turned away before it is sent.
    await page.locator("#up-file").setInputFiles({
      name: "notes.txt",
      mimeType: "text/plain",
      buffer: Buffer.from("not a pdf"),
    });
    await expect(page.locator(".notice-error")).toHaveText(
      "notes.txt is not a PDF. Choose a file ending in .pdf.",
    );
    await expect(submit).toBeDisabled();

    await page.locator("#up-file").setInputFiles(seededPdf);
    await expect(page.locator(".dropzone-file")).toHaveText("exam1.pdf");
    const kind = page.getByRole("radio", { name: "Past exam" });
    await expect(kind).toHaveAttribute("aria-checked", "true");
    await submit.click();
    await expect(page.locator(".notice-ok")).toContainText(
      "Uploaded exam1.pdf. No new questions: everything in it is already in the bank.",
      { timeout: 60_000 },
    );

    // The key is remembered in this browser: after a reload the admin tools
    // are offered without asking again.
    await page.reload();
    await expect(
      page.getByRole("button", { name: "Add course" }),
    ).toBeVisible();
    await expect(page.getByRole("link", { name: "Upload" })).toBeVisible();
    await expect(page.locator("#up-file")).toHaveCount(1);

    await page
      .getByRole("button", { name: "View questions" })
      .or(page.getByRole("link", { name: "Questions", exact: true }))
      .first()
      .click();
    await page.waitForURL(/\/c\/MIT-18\.06$/);
    await expect(page.locator(".question").first()).toBeVisible();
  });
});
