// Operator-run, read-only check of a local reviewed metadata batch.
import { readFile, writeFile } from "node:fs/promises";
import { resolve } from "node:path";
import { setTimeout as pause } from "node:timers/promises";
import { chromium } from "playwright";

const hosts = {
  uci: "archive.ics.uci.edu", harvard: "dataverse.harvard.edu",
  cern: "opendata.cern.ch", census: "api.census.gov",
  pangaea: "doi.pangaea.de", hydroshare: "www.hydroshare.org",
};
const [input, output] = process.argv.slice(2).map((arg) => resolve(arg));
const local = resolve(".local") + "/";
if (!input?.startsWith(local) || !output?.startsWith(local) || input === output) {
  throw new Error("Use distinct input and output files under .local/");
}
const manifest = JSON.parse(await readFile(input, "utf8"));
const entries = manifest.decisions.filter(({ decision }) => decision === "approved");
if (entries.length > 150) throw new Error("This check accepts at most 150 reviewed records.");

const browser = await chromium.launch({ channel: process.env.DATAFINDER_CHROME_CHANNEL || "chrome" });
async function checkSource(source, targets) {
  const context = await browser.newContext({ acceptDownloads: false, serviceWorkers: "block" });
  const page = await context.newPage();
  await page.route("**/*", (route) => {
    const request = route.request();
    const url = new URL(request.url());
    if ((request.isNavigationRequest() && (url.protocol !== "https:" || url.host !== hosts[source])) ||
      /\.(?:zip|gz|csv|tsv|parquet|xlsx|root)(?:\/|$)|\/download\//i.test(url.pathname)) {
      return route.abort();
    }
    return route.continue();
  });
  const checked = [];
  let denied = 0;
  try {
    for (const { url, title, source_id } of targets) {
      const result = { source, source_id, url, checked_at: new Date().toISOString(), status: null, outcome: "manual_review" };
      checked.push(result);
      const address = new URL(url);
      if (!hosts[source] || address.protocol !== "https:" || address.host !== hosts[source] ||
          address.username || address.password || address.hash) {
        result.reason = "unsupported_source_url";
        continue;
      }
      if (denied >= 3) {
        result.reason = "provider_review_stopped_after_denials";
        continue;
      }
      await pause(2100);
      try {
        const response = await page.goto(url, { waitUntil: "domcontentloaded", timeout: 16000 });
        result.status = response?.status() ?? null;
        result.final_url = page.url();
        const documentTitle = await page.title();
        const text = (await page.locator("body").innerText()).replace(/\s+/g, " ");
        const gate = /page not found|access denied|enable javascript and cookies to continue|verify you are human|sign in to view/i;
        const blocked = gate.test(documentTitle) || gate.test(text.slice(0, 1200));
        denied = blocked || [403, 429].includes(result.status) ? denied + 1 : 0;
        const matched = text.normalize("NFKC").toLowerCase()
          .includes(title.replace(/\s+/g, " ").normalize("NFKC").toLowerCase());
        if (result.status === 200 && result.final_url === url && matched && !blocked) {
          result.outcome = "verified";
        } else {
          result.reason = blocked ? "error_or_challenge" : result.status !== 200
            ? "unexpected_http_status" : "identity_or_url_changed";
        }
      } catch {
        result.reason = "navigation_failed";
      }
    }
    return checked;
  } finally {
    await context.close();
  }
}
try {
  const groups = Map.groupBy(entries, ({ source }) => source);
  const findings = (await Promise.all([...groups].map(([source, targets]) => checkSource(source, targets)))).flat();
  const manual_review = findings.filter(({ outcome }) => outcome !== "verified");
  await writeFile(output, JSON.stringify({ checked: findings.length, manual_review, findings }, null, 2) + "\n", { mode: 0o600 });
  console.log(JSON.stringify({ checked: findings.length, manual_review: manual_review.length }));
} finally {
  await browser.close();
}
