import { expect, test } from "@playwright/test";

const real = process.env.DATAFINDER_REAL_SMOKE === "1";
const topic = real ? "climate" : "coastal";
const expanded = process.env.DATAFINDER_PHASE2B_SMOKE === "1";

test("search, filter, and open a public source record", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Find a public dataset" })).toBeVisible();
  const query = page.getByRole("searchbox", { name: "Search datasets" });
  await query.fill(topic);
  await query.press("Enter");
  await expect(page).toHaveURL(new RegExp(`q=${topic}`));
  await expect(page.locator(".record")).not.toHaveCount(0);

  await page.getByRole("combobox", { name: "Source", exact: true }).selectOption("figshare");
  await page.getByRole("button", { name: "Apply filters" }).click();
  await expect(page).toHaveURL(/source=figshare/);
  const records = page.locator(".record:visible");
  await expect(records.first().getByText("Figshare", { exact: true })).toBeVisible();
  await expect(records.getByText("Zenodo", { exact: true })).toHaveCount(0);
  const link = records.first().getByRole("link");
  const title = await link.textContent();
  await link.click();
  await expect(page).toHaveURL(/\/datasets\/figshare\/[0-9]+/);
  await expect(page.getByRole("heading", { name: title ?? "" })).toBeVisible();
  await expect(page.getByRole("link", { name: "View on Figshare" }))
    .toHaveAttribute("href", /^https:\/\/figshare\.com\/articles\/.+/);
  if (real) console.log("Verified real repository link for", new URL(page.url()).pathname);
  const sourceRecord = page.getByRole("complementary", { name: "Source record" });
  await expect(sourceRecord.getByText("Metadata reuse", { exact: true })).toBeVisible();
  await expect(sourceRecord.getByText("Declared file license", { exact: true })).toBeVisible();
  await expect(sourceRecord.getByText("Source-reported file access", { exact: true })).toBeVisible();
  await page.getByRole("link", { name: "Back to search" }).click();
  await expect(page).toHaveURL(/source=figshare/);
  await expect(query).toHaveValue(topic);
});

test("empty search and strict versus include-unknown license", async ({ page }) => {
  await page.goto("/?q=qzxvlexicalfixtureprobe");
  await expect(page.getByRole("heading", { name: "No datasets found" })).toBeVisible();

  await page.goto("/");
  await page.getByRole("combobox", { name: "Source", exact: true }).selectOption("figshare");
  if (real && expanded) await page.getByRole("searchbox", { name: "Search datasets" }).fill("33459775");
  await page.getByRole("combobox", { name: "Declared file license", exact: true }).selectOption("CC-BY-4.0");
  await page.getByRole("button", { name: "Apply filters" }).click();
  await expect(page).toHaveURL(/license=CC-BY-4.0/);
  if (real) {
    await expect(page.getByRole("heading", { name: "No datasets found" })).toBeVisible();
  } else {
    await expect(page.getByText("2 results", { exact: true })).toBeVisible();
  }

  await page.getByRole("checkbox", { name: "Include unknown file license" }).check();
  await page.getByRole("button", { name: "Apply filters" }).click();
  await expect(page).toHaveURL(/include_unknown=license/);
  await expect(page.getByText(real ? (expanded ? "1 result" : "49 results") : "4 results", { exact: true })).toBeVisible();
  await expect(page.getByText("Included with unknown file license").first()).toBeVisible();
  if (!real) {
    await expect(page.getByText("Apache 2.0", { exact: true })).toHaveCount(0);
  }
});

test("experimental semantic mode runs through the real API contract", async ({ page }) => {
  test.skip(process.env.DATAFINDER_EXPERIMENTAL_SMOKE !== "1", "This run uses the default lexical service.");
  await page.goto("/");
  const ranker = page.getByRole("combobox", { name: "Ranker", exact: true });
  await expect(ranker.getByRole("option", { name: "Semantic (experimental)", exact: true })).toBeAttached();
  await ranker.selectOption("semantic");
  await page.getByRole("searchbox", { name: "Search datasets" }).fill(real ? "rising temperatures" : "coastal");
  await page.getByRole("button", { name: "Search", exact: true }).click();
  await expect(page).toHaveURL(/ranker=semantic/);
  await expect(page.locator(".record:visible").first().getByText("Matched semantic similarity")).toBeVisible();
  await ranker.selectOption("hybrid");
  await page.getByRole("button", { name: "Update", exact: true }).click();
  await expect(page).toHaveURL(/ranker=hybrid/);
  await expect(page.locator(".record:visible").first()).toBeVisible();
});

test("search through a profile report and a dataset without one", async ({ page }) => {
  test.skip(process.env.DATAFINDER_PROFILE_SMOKE !== "1", "This run has no seeded file profiles.");
  const profiled = real ? "8341366" : "103";
  const missing = real ? "33459775" : "105";
  await page.goto("/");
  const query = page.getByRole("searchbox", { name: "Search datasets" });
  await query.fill(profiled);
  await query.press("Enter");
  const record = page.locator(".record:visible").first();
  await expect(record.getByText(profiled, { exact: true })).toBeVisible();
  await record.getByRole("link").click();
  const profiles = page.getByRole("region", { name: "File profiles", exact: true });
  await expect(profiles.getByText("Full-file scan completed")).toBeVisible();
  await expect(profiles.getByRole("heading", { name: real ? "soilMoistureCPC_data.csv" : "synthetic-profile.csv", exact: true })).toBeVisible();
  await expect(profiles.getByRole("table")).toBeVisible();

  await page.getByRole("link", { name: "Back to search" }).click();
  await query.fill(missing);
  await query.press("Enter");
  await expect(record.getByText(missing, { exact: true })).toBeVisible();
  await record.getByRole("link").click();
  await expect(profiles.getByText("No file profile available for this dataset.")).toBeVisible();
});

test("named collections persist, comparison is shareable, and export round-trips", async ({ page }) => {
  test.skip(process.env.DATAFINDER_WORKSPACE_SMOKE !== "1", "This run does not exercise the Phase 3B workspace.");
  const firstKey = real ? "zenodo:8341366" : "figshare:103";
  const secondKey = real ? "zenodo:15388336" : "figshare:105";
  await page.goto("/collections");
  await page.evaluate(() => localStorage.setItem("datafinder-workspace-v1", '{"version":0,"records":[null,"bad"]}'));
  await page.reload();
  await expect(page.getByRole("combobox", {name:"Active collection"})).toHaveValue("saved");
  await page.getByRole("textbox", {name:"New collection name"}).fill("Field review");
  await page.getByRole("button", {name:"Create collection"}).click();
  await expect(page.getByRole("heading", {name:"Field review"})).toBeVisible();
  await page.getByRole("link", {name:"Back to search"}).click();

  for (const reference of [firstKey, secondKey]) {
    const id = reference.split(":")[1];
    const search = page.getByRole("searchbox", {name:"Search datasets"});
    await search.fill(id);
    await search.press("Enter");
    const result = page.locator(".record:visible").first();
    await expect(result.getByText(id, {exact:true})).toBeVisible();
    await result.getByRole("button", {name:"Save to collection"}).click();
    await expect(result.getByRole("button", {name:"Remove from collection"})).toBeVisible();
    if (reference === secondKey) {
      await result.getByRole("link").click();
      await expect(page).toHaveURL(new RegExp(`/datasets/[^/]+/${id}`));
      await page.getByRole("button", {name:"Add to comparison"}).press("Enter");
    } else {
      await result.getByRole("button", {name:"Add to comparison"}).press("Enter");
    }
  }
  await page.getByRole("link", {name:"Collections", exact:true}).click();
  await expect(page).toHaveURL(/\/collections$/);
  await page.reload();
  await expect(page.getByRole("heading", {name:"Field review"})).toBeVisible();
  await expect(page.locator("main .records .record")).toHaveCount(2);
  await page.getByRole("link", {name:"Open comparison"}).click();
  await expect(page.getByRole("heading", {name:"Compare datasets"})).toBeVisible();
  const origin = new URL(page.url()).origin;
  const url = new URL(page.url());
  expect(url.searchParams.get("left")).toBe(firstKey);
  expect(url.searchParams.get("right")).toBe(secondKey);
  await page.reload();
  await expect(page.locator(".compare-side")).toHaveCount(2);
  await expect(page.getByText("Full-file scan completed").first()).toBeVisible();
  if (real) {
    await page.getByRole("combobox", {name:"Second profile file"}).selectOption("2d66dada-e9f4-4443-9396-2debdfce3af9");
    await page.getByRole("button", {name:"Apply file choices"}).click();
    await expect(page.getByText("Prefix sample completed")).toBeVisible();
    await expect(page.getByText(/different scopes, denominators, or parser methods/)).toBeVisible();
    await expect(page.getByText("Python loading snippet")).toHaveCount(2);
  } else {
    await expect(page.getByText("No file profile available.", {exact:true})).toBeVisible();
  }

  const [download] = await Promise.all([
    page.waitForEvent("download"), page.getByRole("link", {name:"Export JSON", exact:true}).click(),
  ]);
  expect(download.suggestedFilename()).toBe("datafinder-comparison-v1.json");
  const bytes = await download.path();
  const {readFile} = await import("node:fs/promises");
  const json = JSON.parse(await readFile(bytes, "utf8"));
  expect(json.schema_version).toBe(1);
  expect(json.records.map((r: {ref: {source: string; source_record_id: string}}) => `${r.ref.source}:${r.ref.source_record_id}`)).toEqual([firstKey, secondKey]);
  await page.setViewportSize({width:390, height:844});
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);

  const missing = real ? "figshare:33459775" : "figshare:101";
  await page.goto(`${origin}/compare?${new URLSearchParams({left:firstKey, right:missing})}`);
  await expect(page.getByText("No file profile available.", {exact:true})).toBeVisible();
  await page.goto(`${origin}/compare?${new URLSearchParams({left:firstKey, right:"zenodo:99999999999999999999"})}`);
  await expect(page.getByRole("heading", {name:"Dataset unavailable"})).toBeVisible();
  await expect(page.getByText("Full-file scan completed")).toBeVisible();
  await page.goto(`${origin}/compare?${new URLSearchParams({left:firstKey, right:firstKey})}`);
  await expect(page.getByRole("heading", {name:"Select two distinct catalog records"})).toBeVisible();
  await page.getByRole("link", {name:"Open collections"}).click();
  await expect(page).toHaveURL(/\/collections$/);
  await page.locator("main .records .record").first().getByRole("button", {name:"Remove from collection"}).click();
  await page.reload();
  await expect(page.locator("main .records .record")).toHaveCount(1);
});

test("benchmarks distinguish the frozen corpus, product, demo, and local timing", async ({ page }) => {
  test.skip(process.env.DATAFINDER_STATS_SMOKE !== "1", "This run does not exercise Phase 4A evidence.");
  await page.goto("/");
  await page.getByRole("link", {name:"Benchmarks", exact:true}).click();
  await expect(page.getByRole("heading", {name:"Benchmarks and system statistics"})).toBeVisible();
  await expect(page.getByText("Human relevance is pending.", {exact:false})).toBeVisible();
  await expect(page.getByText("1,021", {exact:true})).toBeVisible();
  await expect(page.getByText("1,022", {exact:true})).toBeVisible();
  await expect(page.getByRole("heading", {name:"Reviewed demo subset"})).toBeVisible();
  await expect(page.getByRole("table")).toHaveCount(2);
  await page.setViewportSize({width:390, height:844});
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
});

test("reviewed read-only demo compares and exports its approved summaries", async ({ page }) => {
  test.skip(process.env.DATAFINDER_DEMO_SMOKE !== "1", "This run does not use the reviewed demo database.");
  await page.goto("/");
  const ranker = page.getByRole("combobox", {name:"Ranker", exact:true});
  await expect(ranker).toHaveValue("fts");
  await expect(ranker.getByRole("option", {name:/Semantic/})).toHaveCount(0);
  for (const id of ["8341366", "15388336"]) {
    await page.getByRole("searchbox", {name:"Search datasets"}).fill(id);
    await page.getByRole("button", {name:"Search", exact:true}).click();
    const result = page.locator(".record").first();
    await expect(result.getByText(id, {exact:true})).toBeVisible();
    await result.getByRole("button", {name:"Save to collection"}).click();
    await result.getByRole("button", {name:"Add to comparison"}).click();
  }
  await page.getByRole("link", {name:"Compare selected datasets"}).click();
  await expect(page.getByText("Full-file scan completed")).toBeVisible();
  await expect(page.getByText("Prefix sample completed")).toBeVisible();
  await expect(page.getByText("The reviewed demo includes file-level aggregates.", {exact:false})).toHaveCount(2);
  const downloaded = page.waitForEvent("download");
  await page.getByRole("link", {name:"Export JSON", exact:true}).click();
  const {readFile} = await import("node:fs/promises");
  const json = JSON.parse(await readFile(await (await downloaded).path(), "utf8"));
  expect(json.records.map((record: {profile: {loader: {kind: string}; report: {report: {metrics: {columns: unknown[]}}}}}) =>
    [record.profile.loader.kind, record.profile.report.report.metrics.columns])).toEqual([
    ["verified_local_file", []], ["verified_local_file", []],
  ]);
});
