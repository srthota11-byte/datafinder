import Link from "next/link";
import evidence from "./evidence.json";

const names: Record<string, string> = {
  fts: "Full-text",
  substring: "Literal substring",
  semantic: "Exact semantic",
  hybrid: "Hybrid",
};
const number = new Intl.NumberFormat("en-US", {maximumFractionDigits: 3});

export default function BenchmarksPage() {
  const { frozen, product, demo, profiles, service, http, machine } = evidence;
  return <main id="main" className="frame detail workspace-page">
    <Link href="/">← Back to search</Link>
    <header className="detail-head">
      <h1>Benchmarks and system statistics</h1>
      <p>Human relevance is pending. Full-text is the default search mode.</p>
    </header>
    <section className="sheet read-panel stats-panel" aria-labelledby="catalog-evidence">
      <h2 id="catalog-evidence">Catalog snapshots</h2>
      <div className="stats-grid">
        <div>
          <h3>Frozen Phase 2B relevance corpus</h3>
          <p><strong>{number.format(frozen.count)}</strong> records</p>
          <p>{frozen.queries} held-out queries · {frozen.judged} of {frozen.candidates} candidates judged</p>
          <p>All four rankers returned the expected record for both exact ID or DOI queries. These are lookup checks.</p>
          <details><summary>Catalog SHA-256</summary><code>{frozen.fingerprint}</code></details>
        </div>
        <div>
          <h3>Phase 4A product catalog</h3>
          <p><strong>{number.format(product.count)}</strong> records</p>
          <p>{product.zenodo} Zenodo · {product.figshare} Figshare</p>
          <p>{profiles.fullCsv} full CSV scans and {profiles.prefixParquet} Parquet prefixes. All measured files are from Zenodo.</p>
          <details><summary>Catalog SHA-256</summary><code>{product.fingerprint}</code></details>
        </div>
        <div>
          <h3>Reviewed demo subset</h3>
          <p><strong>{demo.count}</strong> records</p>
          <p>{demo.zenodo} Zenodo · {demo.figshare} Figshare</p>
          <p>The demo uses six precomputed file summaries. Live ingestion, on-demand profiling, and semantic search are disabled in the demo.</p>
          <details><summary>Catalog SHA-256</summary><code>{demo.fingerprint}</code></details>
        </div>
      </div>
    </section>
    <section className="sheet read-panel stats-panel" aria-labelledby="service-measurement">
      <h2 id="service-measurement">Phase 2B local service measurements</h2>
      <p>Warm service calls on the frozen catalog. Timings include database work and encoding when used.</p>
      <div className="overflow-x-auto"><table>
        <caption className="sr-only">Frozen local service performance by ranker and concurrency</caption>
        <thead><tr><th scope="col">Ranker</th><th scope="col">Workers</th><th scope="col">Calls</th><th scope="col">p50 (ms)</th><th scope="col">p95 (ms)</th><th scope="col">Calls/s</th></tr></thead>
        <tbody>{service.map((row) => <tr key={`${row.ranker}-${row.workers}`}>
          <th scope="row">{names[row.ranker]}</th><td>{row.workers}</td><td>{row.requests}</td>
          <td>{number.format(row.p50_ms)}</td><td>{number.format(row.p95_ms)}</td><td>{number.format(row.queries_per_second)}</td>
        </tr>)}</tbody>
      </table></div>
    </section>
    <section className="sheet read-panel stats-panel" aria-labelledby="http-measurement">
      <h2 id="http-measurement">Phase 4A local HTTP smoke</h2>
      <p>{machine}. Warm loopback requests on the product copy with semantic search disabled. The mix covers search, filtering, exact lookup, details, profiles and comparison JSON.</p>
      <div className="overflow-x-auto"><table>
        <caption className="sr-only">Release candidate loopback HTTP performance</caption>
        <thead><tr><th scope="col">Clients</th><th scope="col">Requests</th><th scope="col">p50 (ms)</th><th scope="col">p95 (ms)</th><th scope="col">Requests/s</th><th scope="col">Errors</th></tr></thead>
        <tbody>{http.map((row) => <tr key={row.workers}>
          <th scope="row">{row.workers}</th><td>{row.requests}</td><td>{number.format(row.p50_ms)}</td>
          <td>{number.format(row.p95_ms)}</td><td>{number.format(row.successful_requests_per_second)}</td><td>{row.errors}</td>
        </tr>)}</tbody>
      </table></div>
    </section>
  </main>;
}
