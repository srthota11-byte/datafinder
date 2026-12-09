import { readFile } from "node:fs/promises";
import { expect, test, type Locator, type Page } from "@playwright/test";

const reviewed = process.env.DATAFINDER_DEMO_SMOKE === "1";
const fixtures = process.env.DATAFINDER_WORKSPACE_SMOKE === "1";
const soil = "8341366";
const arctic = "15388336";
const iarc = "2d66dada-e9f4-4443-9396-2debdfce3af9";

async function reachByTab(page: Page, target: Locator) {
  for (let step = 0; step < 80; step++) {
    if (await target.evaluate((node) => node === document.activeElement)) {
      const focus = await target.evaluate((node) => {
        const style = getComputedStyle(node);
        return node.matches(":focus-visible") && style.outlineStyle !== "none" && parseFloat(style.outlineWidth) >= 2;
      });
      expect(focus).toBe(true);
      return;
    }
    await page.keyboard.press("Tab");
  }
  throw new Error("Control was not reachable in the keyboard tab order.");
}

for (const input of ["mouse", "keyboard"] as const) {
  test(`reviewed evidence workflow using ${input}`, async ({ page }) => {
    test.skip(!reviewed, "This flow uses the reviewed read-only demo.");
    const keyboard = input === "keyboard";
    if (keyboard) await page.setViewportSize({width: 390, height: 844});
    const action = async (target: Locator) => {
      if (keyboard) {
        await reachByTab(page, target);
        await page.keyboard.press("Enter");
      } else {
        await target.click();
      }
    };
    const search = async (id: string) => {
      const field = page.getByRole("searchbox", {name: "Search datasets"});
      const submit = page.getByRole("button", {name: "Search", exact: true});
      if (keyboard) {
        await reachByTab(page, field);
        await page.keyboard.press("ControlOrMeta+A");
        await page.keyboard.type(id);
      } else await field.fill(id);
      await action(submit);
      await expect(page).toHaveURL(new RegExp(`q=${id}`));
    };

    await page.goto("/");
    await search(soil);
    const source = page.getByRole("combobox", {name: "Source", exact: true});
    if (keyboard) {
      await reachByTab(page, source);
      await page.keyboard.press("z");
    } else await source.selectOption("zenodo");
    await expect(source).toHaveValue("zenodo");
    await action(page.getByRole("button", {name: "Apply filters"}));
    await expect(page).toHaveURL(/source=zenodo/);
    await expect(page.getByRole("list", {name: "Active filters"})).toContainText("Source: Zenodo");
    await expect(page.getByRole("heading", {name: "Filters", exact: true})).toBeVisible();
    const result = page.locator(".record").first();
    await expect(result.getByText("Mapped source declaration")).toBeVisible();
    await action(result.getByRole("link"));
    const evidence = page.getByRole("complementary", {name: "Source record"});
    await expect(evidence.getByText("Source-reported file access")).toBeVisible();
    await expect(evidence.getByText("Declared file license")).toBeVisible();
    await expect(evidence.getByText("Full file", {exact: true})).toBeVisible();
    await action(page.getByRole("button", {name: "Add to comparison"}));
    await expect(page.getByRole("button", {name: "Remove from comparison"})).toBeVisible();
    await action(page.getByRole("link", {name: "Back to search"}));
    await expect(page).toHaveURL(/source=zenodo/);
    await expect(page.getByRole("searchbox")).toHaveValue(soil);
    await search(arctic);
    await action(result.getByRole("button", {name: "Add to comparison"}));
    await action(page.getByRole("link", {name: "Compare selected datasets"}));
    await expect(page).toHaveURL(/left=zenodo%3A8341366&right=zenodo%3A15388336/);
    const file = page.getByRole("combobox", {name: "Second profile file"});
    const nmi = "28d73b0d-3554-4211-9721-eb3e3bf2a109";
    if (keyboard) await reachByTab(page, file);
    else await file.selectOption(iarc);
    const selectedFile = keyboard ? nmi : iarc;
    await expect(file).toHaveValue(selectedFile);
    await action(page.getByRole("button", {name: "Apply file choices"}));
    await expect(page).toHaveURL(new RegExp(`right_file=${selectedFile}`));
    const table = page.getByRole("table", {name: "File measurements and source record evidence"});
    await expect(table.getByRole("row", {name: /Scan scope/})).toContainText(/Full file.*Prefix sample/);
    await expect(table.getByRole("row", {name: /Observed rows/})).toContainText(/36.*10,000/);
    await expect(table.getByRole("row", {name: /Rows declared in Parquet footer/})).toContainText(keyboard ? "412,774" : "29,846");
    await expect(table.getByRole("row", {name: /Profiled file bytes/})).toContainText(keyboard ? "3,413,022 B" : "531,736 B");
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(keyboard ? 390 : 1280);
    const attachment = page.waitForEvent("download");
    await action(page.getByRole("link", {name: "Export JSON", exact: true}));
    const fileDownload = await attachment;
    expect(fileDownload.suggestedFilename()).toBe("datafinder-comparison-v1.json");
    const exported = JSON.parse(await readFile(await fileDownload.path(), "utf8"));
    expect(exported.schema_version).toBe(1);
    expect(exported.records.map((record: {profile: {loader: {kind: string}}}) => record.profile.loader.kind))
      .toEqual(["verified_local_file", "verified_local_file"]);
  });
}

test("reviewed unprofiled and unavailable sides preserve the other file evidence", async ({ page }) => {
  test.skip(!reviewed, "This flow uses the reviewed read-only demo.");
  await page.setViewportSize({width: 390, height: 844});
  await page.goto("/datasets/figshare/33459775");
  const evidence = page.getByRole("complementary", {name: "Source record"});
  await expect(evidence.getByText("No profile", {exact: true})).toBeVisible();
  for (const [id, status] of [["33459775", "No profile"], ["9999999999", "Dataset unavailable"]]) {
    await page.goto(`/compare?left=zenodo%3A8341366&right=figshare%3A${id}`);
    const table = page.getByRole("table", {name: "File measurements and source record evidence"});
    await expect(table.getByText(status, {exact: true})).toBeVisible();
    await expect(table.getByText("Full file", {exact: true})).toBeVisible();
    await expect(page.getByText("Python loading snippet")).toBeVisible();
    await expect(page.getByRole("link", {name: "Export JSON", exact: true})).toBeVisible();
  }
});

test("strict empty results can include unknown evidence without clearing the query", async ({ page }) => {
  test.skip(!fixtures, "This flow uses the deterministic fixture catalog.");
  await page.setViewportSize({width: 390, height: 844});
  await page.goto("/?q=101&source=figshare&license=CC-BY-4.0");
  await expect(page.getByRole("heading", {name: "No datasets found"})).toBeVisible();
  await expect(page.getByRole("link", {name: "Retry", exact: true})).toHaveCount(0);
  await page.getByRole("link", {name: "Include records with unknown evidence"}).click();
  await expect(page).toHaveURL(/include_unknown=license/);
  await expect(page.getByRole("searchbox")).toHaveValue("101");
  await expect(page.locator(".record").first().getByText("Included with unknown file license")).toBeVisible();
  await page.getByRole("link", {name: "Remove filter: Include unknown file license"}).click();
  await expect(page.getByRole("heading", {name: "No datasets found"})).toBeVisible();
  await page.goto("/?max_bytes=invalid");
  await expect(page.getByRole("main").getByRole("alert")).toContainText("Check your search filters");
});

test("backend outage Retry retains search and comparison URLs", async ({ page, request }) => {
  const outageOrigin = process.env.DATAFINDER_ERROR_ORIGIN;
  test.skip(!outageOrigin, "This run has no isolated server configured with an unavailable API.");

  const catalogError = page.getByRole("main").getByRole("alert");
  const search = new URL("/?q=weather&source=zenodo&license=CC-BY-4.0&include_unknown=license&ranker=fts&sort=size_desc&page=2", outageOrigin);
  const compare = new URL(`/compare?left=zenodo%3A${soil}&right=zenodo%3A${arctic}&left_file=9907f441-bffb-499d-839c-71f20a079655&right_file=${iarc}`, outageOrigin);
  for (const url of [search, compare]) {
    await page.goto(url.href);
    await expect(catalogError).toContainText("Catalog temporarily unavailable");
    await expect(page.getByRole("heading", {name: "No datasets found"})).toHaveCount(0);
    const retry = catalogError.getByRole("link", {name: "Retry", exact: true});
    const target = new URL((await retry.getAttribute("href"))!, outageOrigin);
    expect([...target.searchParams].sort()).toEqual([...url.searchParams].sort());
    await Promise.all([page.waitForEvent("domcontentloaded"), retry.press("Enter")]);
    expect([...new URL(page.url()).searchParams].sort()).toEqual([...url.searchParams].sort());
    await expect(catalogError).toBeVisible();
    if (url === search) {
      await expect(page.getByRole("searchbox")).toHaveValue("weather");
      await expect(catalogError.getByRole("link", {name: "Clear search"})).toHaveAttribute("href", "/");
    }
  }
  const unavailable = await request.get(new URL(`/export${compare.search}`, outageOrigin).href);
  expect(unavailable.status()).toBe(503);
  expect(unavailable.headers()["content-disposition"]).toBeUndefined();
  expect(await unavailable.json()).toEqual({detail: "The export is temporarily unavailable. Try again in a moment."});
  const invalid = await request.get(new URL("/export?left=invalid", outageOrigin).href);
  expect(invalid.status()).toBe(422);
});

const noaa = "8f177007-2ebc-4622-a0ca-f5ecd4392018";

for (const width of [1440, 390]) {
  test(`comparison exports only applied file choices at ${width}px`, async ({page}) => {
    test.skip(!reviewed, "This flow uses the reviewed read-only demo.");
    const keyboard = width === 390;
    await page.setViewportSize({width, height: 844});
    await page.goto(`/compare?left=zenodo%3A${soil}&right=zenodo%3A${arctic}&right_file=${iarc}`);
    const right = page.getByRole("combobox", {name: "Second profile file"});
    const left = page.getByRole("combobox", {name: "First profile file"});
    const leftFile = await left.inputValue();
    const exportLink = page.getByRole("link", {name: "Export JSON", exact: true});
    const exportButton = page.getByRole("button", {name: "Export JSON", exact: true});
    const toolbar = page.locator(".comparison-toolbar");
    const displayedFiles = page.getByRole("row", {name: /^Profiled file (?!bytes)/});
    await expect(displayedFiles).toContainText("df_IARC_NGEE.parquet");

    for (const value of [noaa, iarc, noaa]) {
      if (keyboard) await reachByTab(page, right);
      await right.selectOption(value);
      if (value === iarc) {
        await expect(exportLink).toBeVisible();
      } else {
        await expect(exportButton).toBeDisabled();
        await expect(exportButton).toHaveAccessibleDescription("Apply file choices before exporting.");
        await expect(toolbar.getByRole("status")).toHaveText("Apply file choices before exporting.");
        await expect(exportLink).toHaveCount(0);
        await expect(displayedFiles).toContainText("df_IARC_NGEE.parquet");
      }
    }

    const apply = page.getByRole("button", {name: "Apply file choices"});
    if (keyboard) {
      await reachByTab(page, apply);
      await page.keyboard.press("Enter");
    } else await apply.click();

    await expect(page).toHaveURL(new RegExp(`right_file=${noaa}`));
    const share = new URL(page.url()).searchParams;
    expect(share.get("left")).toBe(`zenodo:${soil}`);
    expect(share.get("right")).toBe(`zenodo:${arctic}`);
    expect(share.get("left_file")).toBe(leftFile);
    await expect(displayedFiles).toContainText("df_NOAA.parquet");
    await expect(displayedFiles).not.toContainText("df_IARC_NGEE.parquet");
    await expect(exportLink).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
    const pending = page.waitForEvent("download");
    if (keyboard) {
      await reachByTab(page, exportLink);
      await page.keyboard.press("Enter");
    } else await exportLink.click();
    const attachment = await pending;
    const exported = JSON.parse(await readFile(await attachment.path(), "utf8"));
    expect(exported.schema_version).toBe(1);
    expect(exported.records[0].profile.selected_file_id).toBe(leftFile);
    expect(exported.records[1].profile.selected_file_id).toBe(noaa);
    expect(exported.records[1].profile.report.file_name).toBe("df_NOAA.parquet");
  });
}
