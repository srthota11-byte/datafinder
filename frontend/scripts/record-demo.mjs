import assert from "node:assert/strict";
import { mkdir, readFile, rename, writeFile } from "node:fs/promises";
import { chromium } from "@playwright/test";

const origin = new URL(process.env.DATAFINDER_DEMO_ORIGIN ?? "http://127.0.0.1:3460");
assert.equal(origin.hostname, "127.0.0.1");
assert.equal(origin.protocol, "http:");
assert.equal(origin.href, origin.origin + "/");
const output = process.env.DATAFINDER_RECORDING_DIR;
assert(output, "Set DATAFINDER_RECORDING_DIR to a private local directory.");
await mkdir(output, { recursive: true, mode: 0o700 });

const browser = await chromium.launch({ channel: process.env.DATAFINDER_CHROME_CHANNEL || "chrome" });
const viewport = { width: 1440, height: 1000 };
const context = await browser.newContext({
  viewport, reducedMotion: "reduce", permissions: ["clipboard-read", "clipboard-write"],
  recordVideo: { dir: output, size: viewport },
});
await context.route("**/*", (route) => {
  const target = new URL(route.request().url());
  return target.origin === origin.origin || target.protocol === "data:" ? route.continue() : route.abort();
});
const page = await context.newPage();
const video = page.video();
assert(video);
const recordingPath = await video.path();
const chapters = [];
const started = performance.now();
const iarc = "2d66dada-e9f4-4443-9396-2debdfce3af9";

async function caption(text, hold = 4500, exhibit = "") {
  chapters.push({ seconds: (performance.now() - started) / 1000, text });
  await page.evaluate(({text, exhibit}) => {
    document.getElementById("recording-commentary")?.remove();
    const frame = document.createElement("aside");
    frame.id = "recording-commentary";
    Object.assign(frame.style, {
      position: "fixed", zIndex: "10000", inset: "auto 0 0", padding: "18px 36px",
      background: "#101e31", color: "#fff", borderTop: "3px solid #72bcd6",
      font: "24px/1.35 system-ui", textAlign: "center", pointerEvents: "none",
    });
    frame.textContent = text;
    if (exhibit) {
      const pre = document.createElement("pre");
      pre.textContent = exhibit;
      Object.assign(pre.style, {
        whiteSpace: "pre-wrap", overflowWrap: "anywhere", padding: "16px",
        background: "#edf5f7", color: "#152336", maxWidth: "1080px", margin: "0 auto 18px",
        textAlign: "left", font: "21px/1.4 ui-monospace, monospace",
      });
      frame.prepend(pre);
    }
    document.body.append(frame);
  }, {text, exhibit});
  await page.waitForTimeout(hold);
}

async function center(locator, block = "center") {
  await locator.waitFor({state: "visible"});
  await locator.evaluate((node, block) => node.scrollIntoView({block}), block);
}

async function search(term) {
  await page.getByRole("searchbox", {name:"Search datasets"}).fill(term);
  await page.getByRole("button", {name:"Search", exact:true}).click();
  await page.waitForURL((url) => url.searchParams.get("q") === term);
}

async function compare(params) {
  await page.goto(new URL(`/compare?${new URLSearchParams(params)}`, origin).href);
  await page.getByRole("heading", {name:"Compare datasets"}).waitFor();
}

try {
  await page.goto(new URL("/benchmarks", origin).href);
  await page.getByRole("heading", {name:"Benchmarks and system statistics"}).waitFor();
  await caption("The read-only demo has 4 records. The product has 1,022, and the frozen retrieval corpus has 1,021.");
  await caption("All six measured files come from Zenodo. Human relevance review is pending. Full-text remains the default.", 4800);
  await page.getByRole("link", {name:"Dataset catalog", exact:true}).click();
  await search("weather");
  await page.getByRole("combobox", {name:"Source", exact:true}).selectOption("zenodo");
  await page.getByRole("combobox", {name:"Declared file license", exact:true}).selectOption("CC-BY-4.0");
  await page.getByRole("button", {name:"Apply filters"}).click();
  await page.waitForURL((url) => url.searchParams.get("license") === "CC-BY-4.0");
  await caption("Search for weather, then narrow the results to Zenodo and a declared CC BY 4.0 file license.", 4800);
  await page.getByRole("link", {name:/Pan-Arctic weather data set/}).click();
  await center(page.getByRole("heading", {name:"df_IARC_NGEE.parquet", exact:true}), "start");
  await page.getByText("Prefix sample completed").first().waitFor();
  await caption("The IARC/NGEE report observed 10,000 rows. The Parquet footer declares 29,846 rows.", 5200);

  await page.getByRole("link", {name:"Collections", exact:true}).click();
  await page.getByRole("textbox", {name:"New collection name"}).fill("Weather review");
  await page.getByRole("button", {name:"Create collection"}).click();
  await page.getByRole("heading", {name:"Weather review", exact:true}).waitFor();
  await caption("Create a named collection in this browser.", 3100);
  await page.getByRole("link", {name:"Back to search"}).click();
  for (const id of ["8341366", "15388336"]) {
    await search(id);
    const result = page.locator(".record").first();
    await result.getByText(id, {exact:true}).waitFor();
    await result.getByRole("button", {name:"Save to collection"}).click();
    await result.getByRole("button", {name:"Add to comparison"}).click();
  }
  await page.getByRole("link", {name:"Collections", exact:true}).click();
  await page.waitForURL("**/collections");
  await page.reload();
  await page.getByRole("heading", {name:"Weather review", exact:true}).waitFor();
  assert.equal(await page.locator("main .records .record").count(), 2);
  await caption("Both saved records survive a page reload. Open their shareable comparison.", 4500);

  await page.getByRole("link", {name:"Open comparison", exact:true}).click();
  await page.waitForURL("**/compare?*");
  await page.getByRole("combobox", {name:"Second profile file"}).selectOption(iarc);
  await page.getByRole("button", {name:"Apply file choices"}).click();
  await page.waitForURL((url) => url.searchParams.get("right_file") === iarc);
  await center(page.getByText("These file reports have different scopes", {exact:false}), "start");
  await caption("The comparison separates provider-reported access, declared file licensing, and measured profile evidence.", 4700);
  await center(page.getByText("Full-file scan completed", {exact:true}));
  await page.getByText("Prefix sample completed", {exact:true}).waitFor();
  await caption("The soil CSV scan covered the full file, 36 rows. The Parquet profile covered a 10,000-row prefix.", 5600);

  const profiled = {left:"zenodo:8341366", right:"zenodo:15388336", right_file:iarc};
  await compare({left:profiled.left, right:"figshare:33459775"});
  await center(page.getByText("No file profile available.", {exact:true}));
  await caption("The Figshare record has public metadata, an unknown file license, and no measured profile.", 5000);

  await compare(profiled);
  const pending = page.waitForEvent("download");
  await page.getByRole("link", {name:"Export JSON", exact:true}).click();
  const attachment = await pending;
  assert.equal(attachment.suggestedFilename(), "datafinder-comparison-v1.json");
  const data = JSON.parse(await readFile(await attachment.path(), "utf8"));
  assert.equal(data.schema_version, 1);
  const exhibit = {
    schema_version: data.schema_version,
    records: data.records.map((side) => ({
      record: `${side.ref.source}:${side.ref.source_record_id}`,
      scope: side.profile.report.report.metrics.scope,
      observed_rows: side.profile.report.report.metrics.observed_rows,
      sha256: side.profile.report.file_sha256,
    })),
  };
  assert.deepEqual(exhibit.records.map((row) => row.scope), ["full", "prefix"]);
  await caption("The downloaded versioned JSON preserves the selected records, scan scopes, and file checksums.", 6000, JSON.stringify(exhibit, null, 2));

  const loader = page.locator("main .loader-card").first();
  await loader.getByText("Python loading snippet", {exact:true}).click();
  await loader.getByRole("button", {name:"Copy Python snippet"}).click();
  await loader.getByText("Loading snippet copied.", {exact:true}).waitFor();
  assert.equal(await page.evaluate(() => navigator.clipboard.readText()), data.records[0].profile.loader.python);
  const checksumCheck = data.records[0].profile.loader.python.split("\n").find((line) => line.includes("sha256(content).hexdigest()"));
  assert(checksumCheck);
  await center(loader.getByRole("textbox", {name:"Python code"}));
  await caption("Copy the local loader. Use the named file from its version landing page. The loader checks size and SHA-256 before parsing.", 6100, checksumCheck.trim());
  await caption("The server uses precomputed profiles. The earlier bounded loader verification returned 36 × 3 for the CSV and 10,000 × 41 for the Parquet.", 5400);

  await page.getByRole("link", {name:"Benchmarks", exact:true}).click();
  await page.getByRole("heading", {name:"Benchmarks and system statistics"}).waitFor();
  await caption("The benchmark page separates local performance from pending human relevance.", 4600);
} finally {
  await context.close();
  await browser.close();
}
await rename(recordingPath, `${output}/phase4b-screen.webm`);
await writeFile(`${output}/phase4b-caption-timeline.json`, JSON.stringify(chapters, null, 2) + "\n", {mode: 0o600});
