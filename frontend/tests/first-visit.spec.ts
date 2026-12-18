import { readFile } from "node:fs/promises";
import { expect, test } from "@playwright/test";

for (const width of [1440, 390]) {
  test(`first visit reaches the sample comparison and recovers an empty source at ${width}px`, async ({ page }) => {
    test.skip(process.env.DATAFINDER_FIRST_VISIT_SMOKE !== "1", "Requires the 75-record public release rehearsal.");
    await page.setViewportSize({ width, height: width === 390 ? 844 : 1000 });
    await page.goto("/");
    await expect(page.getByText("75 public records from 6 sources.", { exact: false })).toBeVisible();
    const source = page.getByRole("combobox", { name: "Source", exact: true });
    await expect(source.locator("option")).toHaveCount(7);
    await expect(source.getByRole("option", { name: /OpenML/ })).toHaveCount(0);
    const example = page.getByRole("link", { name: "Try a dataset comparison" });
    await expect(example).toBeInViewport();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
    const screenshots = process.env.DATAFINDER_FIRST_VISIT_SCREENSHOTS;
    await expect(page.locator(".record").first()).toBeVisible();
    if (screenshots) await page.screenshot({ path: `${screenshots}/after-${width}.png`, animations: "disabled" });

    if (width === 390) await example.press("Enter");
    else await example.click();
    await expect(page.getByText("Full-file scan completed", { exact: true })).toBeVisible();
    await expect(page.getByText("Prefix sample completed", { exact: true })).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
    const pending = page.waitForEvent("download");
    await page.getByRole("link", { name: "Export JSON", exact: true }).click();
    const file = await pending;
    const exported = JSON.parse(await readFile(await file.path(), "utf8"));
    expect(exported.schema_version).toBe(1);
    expect(exported.records.map(({ ref, profile }: {
      ref: { source_record_id: string };
      profile: { selected_file_id: string; report: { report: { metrics: { scope: string } } } };
    }) => [ref.source_record_id, profile.selected_file_id, profile.report.report.metrics.scope])).toEqual([
      ["15388336", "8f177007-2ebc-4622-a0ca-f5ecd4392018", "prefix"],
      ["8341366", "9907f441-bffb-499d-839c-71f20a079655", "full"],
    ]);

    await page.goto("/?q=8341366&source=openml&sort=title&page=2");
    await expect(source).toHaveValue("openml");
    await expect(source.getByRole("option", { name: "OpenML (0 published)" })).toBeAttached();
    await expect(page.getByText("OpenML has no published records in this catalog.")).toBeVisible();
    await page.getByRole("link", { name: "Search all sources" }).click();
    await expect(page).toHaveURL(/\?q=8341366&sort=title$/);
    const profiled = page.locator(".record").first();
    await expect(profiled.getByText("Dataset", { exact: true })).toBeVisible();
    await expect(profiled.getByText("Profile available", { exact: true })).toBeVisible();

    for (const [provider, kind] of [["worldbank", "Indicator"], ["nasa", "Collection"]]) {
      await page.goto(`/?source=${provider}`);
      const record = page.locator(".record").first();
      await expect(record.getByText(kind, { exact: true })).toBeVisible();
      await expect(record.getByText("No current profile", { exact: true })).toBeVisible();
      await expect(record.getByText("Unknown", { exact: true }).first()).toBeVisible();
    }
  });
}
