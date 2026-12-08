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
  await page.getByRole("link", {name: "Include records with unknown evidence"}).click();
  await expect(page).toHaveURL(/include_unknown=license/);
  await expect(page.getByRole("searchbox")).toHaveValue("101");
  await expect(page.locator(".record").first().getByText("Included with unknown file license")).toBeVisible();
  await page.getByRole("link", {name: "Remove filter: Include unknown file license"}).click();
  await expect(page.getByRole("heading", {name: "No datasets found"})).toBeVisible();
  await page.goto("/?max_bytes=invalid");
  await expect(page.getByRole("main").getByRole("alert")).toContainText("Check your search filters");
});

test("backend outage keeps search recovery and comparison guidance visible", async ({ page }) => {
  const outageOrigin = process.env.DATAFINDER_ERROR_ORIGIN;
  test.skip(!outageOrigin, "This run has no isolated server configured with an unavailable API.");
  await page.goto(`${outageOrigin}/?q=weather&source=zenodo`);
  await expect(page.getByRole("main").getByRole("alert")).toContainText("Catalog unavailable");
  await expect(page.getByRole("searchbox")).toHaveValue("weather");
  await expect(page.getByRole("link", {name: "Reset search"})).toBeVisible();
  await page.goto(`${outageOrigin}/compare?left=zenodo%3A8341366&right=zenodo%3A15388336`);
  await expect(page.getByRole("heading", {name: "Comparison temporarily unavailable"})).toBeVisible();
  await expect(page.getByRole("link", {name: "Open collections"})).toBeVisible();
});
