import { readFile } from "node:fs/promises";
import { expect, test } from "@playwright/test";

const broad = process.env.DATAFINDER_BROAD_SMOKE === "1";
const sources = [
  ["uci", "UCI Machine Learning Repository", "archive.ics.uci.edu"],
  ["harvard", "Harvard Dataverse", "dataverse.harvard.edu"],
  ["cern", "CERN Open Data", "opendata.cern.ch"],
  ["census", "U.S. Census Bureau", "api.census.gov"],
  ["pangaea", "PANGAEA", "doi.pangaea.de"],
  ["hydroshare", "HydroShare", "www.hydroshare.org"],
] as const;

for (const [source, label, host] of sources) {
  test(`find and inspect reviewed ${label} metadata`, async ({ page }) => {
    test.skip(!broad, "Requires the reviewed disposable local catalog.");
    await page.goto("/");
    await expect(page.getByRole("combobox", { name: "Ranker" })).toHaveValue("fts");
    await page.getByRole("combobox", { name: "Source", exact: true }).selectOption(source);
    await page.getByRole("button", { name: "Apply filters" }).click();
    await expect(page).toHaveURL(new RegExp(`source=${source}`));
    const first = page.locator(".record:visible").filter({
      has: page.getByText("No current profile", { exact: true }),
    }).first();
    await expect(first.getByText(label, { exact: true })).toBeVisible();
    await first.getByRole("heading").getByRole("link").click();
    await expect(page).toHaveURL(new RegExp(`/datasets/${source}/`));
    const link = page.getByRole("link", { name: `View on ${label}`, exact: true });
    const href = await link.getAttribute("href");
    expect(new URL(href ?? "").hostname).toBe(host);
    const evidence = page.getByRole("complementary", { name: "Source record" });
    await expect(evidence.getByText("Public metadata", { exact: true })).toBeVisible();
    await expect(evidence.getByText("No profile", { exact: true })).toBeVisible();
    await expect(evidence.getByText("Unknown", { exact: false }).first()).toBeVisible();
  });
}

test("reviewed metadata compares with an existing measured profile at 390 px", async ({ page }) => {
  test.skip(!broad, "Requires the reviewed disposable local catalog.");
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/?source=census&license=CC-BY-4.0");
  await expect(page.getByRole("heading", { name: "No datasets found" })).toBeVisible();
  await page.getByRole("checkbox", { name: "Include unknown file license" }).check();
  await page.getByRole("button", { name: "Apply filters" }).click();
  await expect(page).toHaveURL(/include_unknown=license/);
  const record = page.locator(".record").first();
  await expect(record.getByText("Included with unknown file license")).toBeVisible();
  const sourceId = (await record.locator(".figures").textContent())?.trim();
  await record.getByRole("heading").getByRole("link").click();
  const href = await page.getByRole("link", { name: "View on U.S. Census Bureau" }).getAttribute("href");
  await page.getByRole("button", { name: "Add to comparison" }).click();

  await page.goto("/?q=8341366&source=zenodo");
  await page.locator(".record").first().getByRole("button", { name: "Add to comparison" }).click();
  await page.getByRole("link", { name: "Compare selected datasets" }).click();
  await expect(page).toHaveURL(/\/compare\?/);
  const url = new URL(page.url());
  expect(url.searchParams.get("left")).toBe(`census:${sourceId}`);
  expect(url.searchParams.get("right")).toBe("zenodo:8341366");
  await page.goto(url.href);
  await expect(page.getByText("No file profile available.", { exact: true })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);

  const pending = page.waitForEvent("download");
  await page.getByRole("link", { name: "Export JSON", exact: true }).focus();
  await page.keyboard.press("Enter");
  const download = await pending;
  const result = JSON.parse(await readFile(await download.path(), "utf8"));
  expect(result.schema_version).toBe(1);
  expect(result.records[0]).toMatchObject({
    ref: { source: "census", source_record_id: sourceId },
    dataset: { canonical_url: href, file_license_evidence: null, access: "unknown" },
    profile: { status: "missing", selected_file_id: null, report: null },
  });
  expect(result.records[1]).toMatchObject({
    ref: { source: "zenodo", source_record_id: "8341366" },
    profile: { status: "completed", report: { report: { metrics: { scope: "full" } } } },
  });
});
