import { readFile } from "node:fs/promises";
import { expect, test } from "@playwright/test";

test.skip(process.env.DATAFINDER_STUDY_SMOKE !== "1", "Requires the 75-record study preview.");

for (const width of [1440, 390]) {
  test(`moderator answer key works at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/");
    await expect(page.getByText("75 public records from 6 sources.", { exact: false })).toBeVisible();
    const query = page.getByRole("searchbox", { name: "Search datasets" });
    await query.fill("Baixada Santista");
    await page.getByRole("combobox", { name: "Declared file license" }).selectOption("CC-BY-4.0");
    await query.press("Enter");
    await expect(page).toHaveURL(/license=CC-BY-4.0/);
    const first = page.locator("main .record:visible").first();
    await expect(first.getByRole("heading").getByRole("link")).toHaveAttribute("href", /^\/datasets\/zenodo\/8341366/);
    await first.getByRole("heading").getByRole("link").click();
    await expect(page.getByRole("complementary", { name: "Source record" })).toContainText(/cc-by-4\.0/i);
    await page.getByRole("button", { name: "Add to comparison" }).click();

    await page.goto("/");
    await query.fill("Pan-Arctic weather");
    await query.press("Enter");
    await expect(first.getByRole("heading").getByRole("link")).toHaveAttribute("href", /^\/datasets\/zenodo\/15388336/);
    await first.getByRole("button", { name: "Add to comparison" }).click();
    await page.getByRole("link", { name: "Compare selected datasets" }).click();
    await expect(page.getByText("Full-file scan completed", { exact: true })).toBeVisible();
    await expect(page.getByText("Prefix sample completed", { exact: true })).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
    const exportLink = page.getByRole("link", { name: "Export JSON", exact: true });
    const exportAddress = new URL((await exportLink.getAttribute("href"))!, page.url()).searchParams;
    const pending = page.waitForEvent("download");
    await exportLink.click();
    const file = await pending;
    const body = JSON.parse(await readFile(await file.path(), "utf8"));
    expect(body.records.map((side: { ref: { source_record_id: string } }) => side.ref.source_record_id)).toEqual(["8341366", "15388336"]);
    expect(body.records.map((side: { profile: { selected_file_id: string } }) => side.profile.selected_file_id))
      .toEqual([exportAddress.get("left_file"), exportAddress.get("right_file")]);
    expect(body.records.map((side: { profile: { report: { report: { metrics: { scope: string } } } } }) => side.profile.report.report.metrics.scope))
      .toEqual(["full", "prefix"]);

    await page.goto("/datasets/figshare/33459775");
    const license = page.getByRole("complementary", { name: "Source record" })
      .getByText("Declared file license", { exact: true }).locator("..");
    await expect(license).toContainText("Unknown");
  });
}
