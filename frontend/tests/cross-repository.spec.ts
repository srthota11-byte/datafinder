import { readFile } from "node:fs/promises";
import { expect, test } from "@playwright/test";
import { comparisonExamples } from "../app/comparison-examples";

test.skip(process.env.DATAFINDER_CROSS_RELEASE_SMOKE !== "1", "Requires the disposable release rehearsal.");

test("the staged catalog exposes each reviewed source", async ({ page, request }) => {
  const health = await request.get("/health");
  expect(health.status()).toBe(200);
  for (const [source, count] of [["uci", 25], ["harvard", 17], ["cern", 25], ["census", 28], ["pangaea", 26], ["hydroshare", 27]]) {
    await page.goto("/");
    await page.getByRole("combobox", { name: "Source", exact: true }).selectOption(String(source));
    await page.getByRole("button", { name: "Apply filters" }).click();
    await expect(page).toHaveURL(new RegExp(`source=${source}`));
    await expect(page.locator("main .results-head:visible")).toContainText(`${count} results`);
    await expect(page.locator(".search-records .record").first().getByRole("link")).toHaveAttribute("href", new RegExp(`^/datasets/${source}/`));
  }
});

for (const width of [1440, 390]) {
  test(`featured examples compare and export exact files at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    const expectations = [
      { rows: [517, 929], scopes: ["full", "full"], columns: ["rain", "rainfall_mm"] },
      { rows: [1000, 146], scopes: ["prefix", "full"], columns: ["Appliances", "mean_holly_1"] },
    ];
    for (const [index, example] of comparisonExamples.entries()) {
      await page.goto("/");
      await page.getByRole("link", { name: example.question, exact: true }).click();
      await expect(page.getByText(example.note, { exact: true })).toBeVisible();
      await expect(page.getByRole("link", { name: "Original repository record" })).toHaveCount(2);
      await expect(page.getByRole("row", { name: /Reviewed named-file license/ })).toContainText("CC-BY-4.0");
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
      const pending = page.waitForEvent("download");
      await page.getByRole("link", { name: "Export JSON", exact: true }).click();
      const file = await pending;
      const payload = JSON.parse(await readFile(await file.path(), "utf8"));
      expect(payload.schema_version).toBe(1);
      const selected = new URL(example.href, "http://localhost").searchParams;
      const expected = expectations[index];
      for (const [position, side] of payload.records.entries()) {
        const key = position === 0 ? "left" : "right";
        expect(`${side.ref.source}:${side.ref.source_record_id}`).toBe(selected.get(key));
        expect(side.profile.selected_file_id).toBe(selected.get(`${key}_file`));
        expect(side.profile.loader.source_landing).toBe(side.dataset.canonical_url);
        expect(side.profile.loader.license_id).toBe("CC-BY-4.0");
        expect(side.dataset.file_license_evidence).toBeNull();
        const metrics = side.profile.report.report.metrics;
        expect(metrics.scope).toBe(expected.scopes[position]);
        expect(metrics.observed_rows).toBe(expected.rows[position]);
        expect(metrics.columns.map((column: { label: string }) => column.label)).toContain(expected.columns[position]);
      }
    }
  });
}
