import { readFile } from "node:fs/promises";
import { expect, test } from "@playwright/test";
import { comparisonExamples } from "../app/comparison-examples";

const environment = process.env.DATAFINDER_RC_CATALOG;
const staged = environment === "staged";
test.skip(!environment, "Requires the 75-record baseline or 223-record release rehearsal.");

const baselineCounts = { dryad: 20, figshare: 1, gbif: 11, nasa: 20, worldbank: 20, zenodo: 3 };
const stagedCounts = { uci: 25, harvard: 17, cern: 25, census: 28, pangaea: 26, hydroshare: 27 };
const counts = staged ? { ...baselineCounts, ...stagedCounts } : baselineCounts;
const zenodoFile = "9907f441-bffb-499d-839c-71f20a079655";
const arcticFile = "8f177007-2ebc-4622-a0ca-f5ecd4392018";

test("integrated catalog filters, record types, profile badges and saved URL recovery", async ({ page, request }) => {
  expect((await request.get("/health")).status()).toBe(200);
  await page.goto("/");
  await expect(page.getByText(`${staged ? 223 : 75} public records from ${Object.keys(counts).length} sources.`, { exact: false })).toBeVisible();
  const sourceSelect = page.getByRole("combobox", { name: "Source", exact: true });
  await expect(sourceSelect.locator("option")).toHaveCount(Object.keys(counts).length + 1);
  await expect(sourceSelect.getByRole("option", { name: /OpenML/ })).toHaveCount(0);
  for (const [source, count] of Object.entries(counts)) {
    await page.goto(`/?source=${source}`);
    await expect(page.getByRole("status").filter({ hasText: new RegExp(`^${count} results?$`) })).toBeVisible();
    const record = page.locator("main .record:visible").first();
    await expect(record.getByRole("heading").getByRole("link")).toHaveAttribute("href", new RegExp(`^/datasets/${source}/`));
    const kind = source === "worldbank" ? "Indicator" : source === "nasa" ? "Collection" : "Dataset";
    await expect(record.getByText(kind, { exact: true })).toBeVisible();
  }
  await page.goto("/?q=8341366&source=openml&sort=title&page=2");
  await expect(sourceSelect).toHaveValue("openml");
  await expect(page.getByText("OpenML has no published records in this catalog.")).toBeVisible();
  await page.getByRole("link", { name: "Search all sources" }).click();
  await expect(page).toHaveURL(/\?q=8341366&sort=title$/);
  await expect(page.locator("main .record:visible").getByText("Profile available", { exact: true })).toBeVisible();

  const profileCases = [
    ["zenodo", "8341366", "Profile available", "Full file"],
    ["figshare", "33459775", "No current profile", "No profile"],
  ];
  if (staged) profileCases.push(
    ["uci", "162", "Profile available", "Full file"],
    ["hydroshare", "46ebebdc958b4ce897feec97dc26d4c4", "Profile available", "Full file"],
  );
  for (const [source, id, badge, scope] of profileCases) {
    await page.goto(`/?source=${source}&q=${id}`);
    const record = page.locator("main .record:visible").first();
    await expect(record.getByText(badge, { exact: true })).toBeVisible();
    await record.getByRole("heading").getByRole("link").click();
    await expect(page.getByRole("complementary", { name: "Source record" }).getByText(scope, { exact: true })).toBeVisible();
  }
});

for (const width of [1440, 390]) {
  test(`available featured comparisons match their JSON exports at ${width}px`, async ({ page }, testInfo) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/");
    await expect(page.getByRole("link", { name: "Try a dataset comparison" })).toBeVisible();
    const examplesRegion = page.getByRole("region", { name: "Try a cross-repository comparison" });
    await expect(examplesRegion).toHaveCount(staged ? 1 : 0);
    const examples = [
      { label: "Try a dataset comparison", ids: ["zenodo:15388336", "zenodo:8341366"], files: [arcticFile, zenodoFile], scopes: ["prefix", "full"] },
      ...comparisonExamples.map(({question, href}, index) => {
        const params = new URL(href, "http://localhost").searchParams;
        return {
          label: question, ids: [params.get("left"), params.get("right")],
          files: [params.get("left_file"), params.get("right_file")],
          scopes: index === 0 ? ["full", "full"] : ["prefix", "full"],
        };
      }),
    ];
    for (const [index, example] of examples.slice(0, staged ? 3 : 1).entries()) {
      await page.goto("/");
      await page.getByRole("link", { name: example.label, exact: true }).click();
      await expect(page.getByRole("heading", { name: "Compare datasets", exact: true })).toBeVisible();
      const table = page.getByRole("table", { name: "File measurements and source record evidence" });
      const fileCells = table.getByRole("row", { name: /^Profiled file/ }).getByRole("cell");
      const scopeCells = table.getByRole("row", { name: /^Scan scope/ }).getByRole("cell");
      const recordLinks = table.locator("thead h2 a");
      await expect(scopeCells).toHaveText(example.scopes.map(scope => scope === "full" ? "Full file" : "Prefix sample"));
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
      const pending = page.waitForEvent("download");
      await page.getByRole("link", { name: "Export JSON", exact: true }).click();
      const download = await pending;
      const artifact = testInfo.outputPath(`comparison-${index}.json`);
      await download.saveAs(artifact);
      const bytes = await readFile(artifact);
      const payload = JSON.parse(bytes.toString("utf8"));
      expect(payload.schema_version).toBe(1);
      expect(payload.records).toHaveLength(2);
      for (const [position, side] of payload.records.entries()) {
        expect(`${side.ref.source}:${side.ref.source_record_id}`).toBe(example.ids[position]);
        expect(side.profile.selected_file_id).toBe(example.files[position]);
        expect(side.profile.report.report.metrics.scope).toBe(example.scopes[position]);
        await expect(recordLinks.nth(position)).toHaveText(side.dataset.title);
        await expect(fileCells.nth(position)).toHaveText(side.profile.report.file_name);
      }
      if (index === 0 && process.env.DATAFINDER_RC_ORIGINAL_EXPORT) {
        expect(bytes.equals(await readFile(process.env.DATAFINDER_RC_ORIGINAL_EXPORT))).toBeTruthy();
      }
    }
  });
}
