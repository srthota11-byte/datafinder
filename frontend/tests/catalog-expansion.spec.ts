import { readFile } from "node:fs/promises";
import { expect, test } from "@playwright/test";

const expansion = process.env.DATAFINDER_EXPANSION_SMOKE === "1";
const sources = [
  ["dryad", "Dryad", /^https:\/\/datadryad\.org\/dataset\/doi:/],
  ["openml", "OpenML", /^https:\/\/www\.openml\.org\/d\//],
  ["worldbank", "World Bank Indicator", /^https:\/\/data\.worldbank\.org\/indicator\//],
  ["nasa", "NASA Earthdata Collection", /^https:\/\/search\.earthdata\.nasa\.gov\/search\/granules\?p=/],
  ["gbif", "GBIF", /^https:\/\/www\.gbif\.org\/dataset\//],
] as const;

for (const [source, label, url] of sources) {
  test(`find and open ${label} in the expanded catalog`, async ({page}) => {
    test.skip(!expansion, "This flow uses the live-imported disposable local catalog.");
    await page.goto("/");
    await expect(page.getByRole("combobox", {name: "Ranker"})).toHaveValue("fts");
    await page.getByRole("combobox", {name: "Source", exact: true}).selectOption(source);
    await page.getByRole("button", {name: "Apply filters"}).click();
    await expect(page).toHaveURL(new RegExp(`source=${source}`));
    const record = page.locator(".record").first();
    await expect(record.getByText(label, {exact: true})).toBeVisible();
    const recordId = await record.locator(".figures").textContent();
    const query = page.getByRole("searchbox", {name: "Search datasets"});
    await query.fill(recordId ?? "");
    await query.press("Enter");
    await expect(record.getByText(recordId ?? "", {exact: true})).toBeVisible();
    await record.getByRole("heading").getByRole("link").click();
    await expect(page).toHaveURL(new RegExp(`/datasets/${source}/`));
    await expect(page.getByRole("link", {name: `View on ${label}`})).toHaveAttribute("href", url);
    await expect(page.getByText("Public metadata", {exact: true})).toBeVisible();
    await expect(page.getByText("Dataset license", {exact: true})).toBeVisible();
    await expect(page.getByText("Declared file license", {exact: true})).toBeVisible();
  });
}

test("unknown file license and metadata-only comparison stay usable on mobile", async ({page}) => {
  test.skip(!expansion, "This flow uses the live-imported disposable local catalog.");
  await page.setViewportSize({width: 390, height: 844});
  await page.goto("/?source=worldbank&license=CC-BY-4.0");
  await expect(page.getByRole("heading", {name: "No datasets found"})).toBeVisible();
  await page.getByRole("checkbox", {name: "Include unknown file license"}).check();
  await page.getByRole("button", {name: "Apply filters"}).click();
  await expect(page).toHaveURL(/include_unknown=license/);
  const first = page.locator(".record").first();
  await expect(first.getByText("Included with unknown file license")).toBeVisible();
  const left = await first.locator(".figures").textContent();
  await first.getByRole("button", {name: "Add to comparison"}).click();

  await page.goto("/?source=gbif");
  await expect(first.getByText("GBIF", {exact: true})).toBeVisible();
  const right = await first.locator(".figures").textContent();
  await first.getByRole("button", {name: "Add to comparison"}).click();
  await page.getByRole("link", {name: "Compare selected datasets"}).click();
  await expect(page.getByRole("heading", {name: "Compare datasets"})).toBeVisible();
  expect(new URL(page.url()).searchParams.get("left")).toBe(`worldbank:${left}`);
  expect(new URL(page.url()).searchParams.get("right")).toBe(`gbif:${right}`);
  await expect(page.getByText("No file profile available.", {exact: true})).toHaveCount(2);

  const pending = page.waitForEvent("download");
  await page.getByRole("link", {name: "Export JSON", exact: true}).click();
  const download = await pending;
  const exported = JSON.parse(await readFile(await download.path(), "utf8"));
  expect(exported.schema_version).toBe(1);
  expect(exported.records.map((record: {ref: unknown; profile: {status: string}}) =>
    [record.ref, record.profile.status])).toEqual([
    [{source: "worldbank", source_record_id: left}, "missing"],
    [{source: "gbif", source_record_id: right}, "missing"],
  ]);
});
