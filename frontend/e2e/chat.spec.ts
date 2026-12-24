import { expect, test, type Page } from "@playwright/test";

/** A one-page PDF, written by hand so the test needs no other tools. */
function makePdf(lines: string[]): Buffer {
  const text = lines.map((line, i) => `BT /F1 12 Tf 72 ${720 - i * 24} Td (${line}) Tj ET`).join("\n");
  const objects = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
    "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
    `<< /Length ${text.length} >>\nstream\n${text}\nendstream`,
    "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
  ];
  const body = objects.map((o, i) => `${i + 1} 0 obj\n${o}\nendobj\n`).join("");
  return Buffer.from(`%PDF-1.4\n${body}trailer << /Root 1 0 R >>\n`);
}

const pdf = {
  name: "warranty.pdf",
  mimeType: "application/pdf",
  buffer: makePdf(["Aurora warranty card", "The frame is covered for five years.", "The battery is covered for two years."]),
};
const text = { name: "holidays.md", mimeType: "text/markdown", buffer: Buffer.from("# Holidays\n\nEveryone gets 28 days off per year.") };

async function add(page: Page, file: typeof pdf) {
  await page.setInputFiles("input[type=file]", file);
  await expect(page.getByRole("checkbox", { name: file.name })).toBeChecked({ timeout: 30_000 });
}
async function ask(page: Page, question: string) {
  await page.getByLabel("Your question").fill(question);
  await page.keyboard.press("Enter");
}

test("an answer leads to the marked passage on the page", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("button", { name: "Ask" })).toBeDisabled();
  await add(page, pdf);
  await add(page, text);
  await ask(page, "How long is the battery covered?");
  await expect(page.locator(".answer")).toContainText("The battery is covered for two years.");

  await page.locator(".citation").first().click();
  const image = page.getByRole("img", { name: /Page 1 with the passage marked/ });
  await expect(image).toBeVisible();
  await expect.poll(() => image.evaluate((el: HTMLImageElement) => el.naturalWidth)).toBeGreaterThan(1000);
  await page.getByRole("button", { name: "Show as text" }).click();
  await expect(page.locator("mark")).toContainText("battery is covered");
  await page.keyboard.press("Escape");
  await expect(page.getByRole("region", { name: "Source" })).toBeHidden();
});

test("only ticked documents are searched, and everything is still there after a reload", async ({ page }) => {
  await page.goto("/");
  await add(page, pdf);
  await add(page, text);
  await page.getByRole("checkbox", { name: "warranty.pdf" }).uncheck();
  await ask(page, "How many days off does everyone get?");
  await expect(page.locator(".answer")).toContainText("28 days off");
  await page.reload();
  await expect(page.locator(".answer")).toContainText("28 days off");
  await expect(page.getByRole("checkbox")).toHaveCount(2);
  await page.getByRole("button", { name: "Delete holidays.md" }).click();
  await expect(page.getByRole("checkbox")).toHaveCount(1);
});

test("another visitor sees none of it", async ({ page, browser }) => {
  await page.goto("/");
  await add(page, pdf);
  const other = await (await browser.newContext()).newPage();
  await other.goto("/");
  await expect(other.getByText("Only this browser can see the files you add.")).toBeVisible();
});

test("a file that cannot be read gets an explanation", async ({ page }) => {
  await page.goto("/");
  await page.setInputFiles("input[type=file]", { name: "photo.pdf", mimeType: "application/pdf", buffer: Buffer.from("no pdf") });
  await expect(page.getByRole("alert").filter({ hasText: "photo.pdf" })).toContainText("not a readable PDF");
});
