import { RecordActions } from "./workspace-client";
import { Suspense } from "react";
import Form from "next/form";
import Link from "next/link";
import { experimentalRankers, first, queryParams, searchCatalog, type Query } from "./catalog";
import { accessName, bytes, matchName, sourceName, unknownName } from "./labels";

const licenses = ["CC0-1.0", "CC-BY-4.0", "CC-BY-SA-4.0", "MIT", "Apache-2.0"];

function IncludeUnknown({field, values}: {field: string; values: Query}) {
  const selected = values.include_unknown;
  return <label className="check-option">
    <input type="checkbox" name="include_unknown" value={field}
      defaultChecked={Array.isArray(selected) ? selected.includes(field) : selected === field} />
    Include unknown {unknownName[field]}
  </label>;
}

function ResultLoading() {
  return <div className="state" role="status">Searching the catalog…</div>;
}

async function Results({params}: {params: URLSearchParams}) {
  let result;
  try {
    result = await searchCatalog(params);
  } catch (error) {
    if (error instanceof Error && error.message === "experimental_unavailable") {
      const lexical = new URLSearchParams(params);
      lexical.set("ranker", "fts");
      return <div className="state" role="alert"><h2>Experimental ranking unavailable</h2>
        <p>The local model or its current catalog embeddings are unavailable.</p><Link href={`/?${lexical}`}>Switch to full-text</Link>
      </div>;
    }
    return <div className="state" role="alert">
      <h2>{error instanceof Error && error.message === "invalid_query" ? "Check your search filters" : "Catalog unavailable"}</h2>
      <p>{error instanceof Error && error.message === "invalid_query"
        ? "Use a declared file format and a whole number of bytes."
        : "The local API could not be reached. Try this search again after it starts."}</p>
      <Link href="/">Reset search</Link>
    </div>;
  }
  const pageCount = Math.ceil(result.total / result.page_size);
  function pageLink(page: number) {
    const next = new URLSearchParams(params);
    next.set("page", String(page));
    return `/?${next}`;
  }
  return <section aria-labelledby="result-title">
    <div className="results-head">
      <h2 id="result-title">Datasets</h2>
      <span role="status" className="figures">{result.total} {result.total === 1 ? "result" : "results"}</span>
    </div>
    {result.items.length ? <ul className="records">
      {result.items.map((item) => <li className="record" key={`${item.source}:${item.source_record_id}`}>
        <div className="record-meta">
          <span className="source">{sourceName[item.source]}</span>
          <span className="figures">{item.source_record_id}</span>
          {item.published && <span>{item.published.value.split("T")[0]}</span>}
        </div>
        <h3><Link href={`/datasets/${item.source}/${item.source_record_id}?${params}`}>{item.title}</Link></h3>
        <p className="record-description">{item.description || "No description supplied."}</p>
        <dl className="record-facts">
          <div><dt>File access</dt><dd>{accessName[item.access]}</dd></div>
          <div><dt>File license</dt><dd>{item.file_license_evidence?.label ?? "Unknown"}</dd></div>
          <div><dt>Dataset size</dt><dd>{bytes(item.size_bytes)}</dd></div>
          <div><dt>Metadata reuse</dt><dd>{item.metadata_reuse}</dd></div>
        </dl>
        <RecordActions record={{source: item.source, source_record_id: item.source_record_id, title: item.title}} />
        {item.match_fields.length > 0 && <p className="match">Matched {item.match_fields.map((field) => matchName[field] ?? field).join(", ")}</p>}
        {item.unknown_filters.length > 0 && <p className="unknown">Included with unknown {item.unknown_filters.map((field) => unknownName[field]).join(", ")}</p>}
      </li>)}
    </ul> : <div className="state">
      <h3>{result.total ? "No datasets on this page" : "No datasets found"}</h3>
      <p>Change your search terms or clear a filter.</p>
      <Link href="/">Clear search and filters</Link>
    </div>}
    {pageCount > 1 && <nav aria-label="Pagination" className="pagination">
      {result.page > 1 && <Link href={pageLink(result.page - 1)}>Previous</Link>}
      <span className="figures">Page {result.page} of {pageCount}</span>
      {result.page < pageCount && <Link href={pageLink(result.page + 1)}>Next</Link>}
    </nav>}
  </section>;
}

export default async function Home({searchParams}: {searchParams: Promise<Query>}) {
  const values = await searchParams;
  const params = queryParams(values);
  const experimental = await experimentalRankers();
  return (
    <main id="main" className="frame">
      <section className="intro" aria-labelledby="headline">
        <h1 id="headline">Find a public dataset</h1>
        <p>Search the Zenodo and Figshare catalog by topic, DOI, or record ID.</p>
      </section>
      <Form key={params.toString()} action="/" className="catalog-grid">
        <div className="search-row">
          <label htmlFor="q" className="sr-only">Search datasets</label>
          <input id="q" name="q" type="search" maxLength={200} placeholder="e.g. climate, tourism, 10.5281/zenodo.24890974" defaultValue={first(values, "q")} />
          <button className="primary" type="submit">Search</button>
        </div>
        <aside className="filters" aria-labelledby="filter-title">
          <div className="filter-head"><h2 id="filter-title">Filters</h2><Link href="/">Clear all</Link></div>
          <label className="field">Source<select name="source" defaultValue={first(values, "source")}>
            <option value="">All sources</option><option value="zenodo">Zenodo</option><option value="figshare">Figshare</option>
          </select></label>
          <div className="filter-field">
            <label className="field">Source-reported file access<select name="access" defaultValue={first(values, "access")}>
              <option value="">Any access</option>{Object.entries(accessName).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </select></label>
            <IncludeUnknown field="access" values={values} />
          </div>
          <div className="filter-field">
            <label className="field">Declared file license<select name="license" defaultValue={first(values, "license")}>
              <option value="">Any license</option>{licenses.map((license) => <option key={license}>{license}</option>)}
            </select></label>
            <IncludeUnknown field="license" values={values} />
          </div>
          <div className="filter-field">
            <label className="field">Declared file format
              <input name="format" list="formats" maxLength={100} placeholder="e.g. text/csv" defaultValue={first(values, "format")} />
            </label>
            <datalist id="formats">{["text/csv", "application/json", "application/pdf", "application/zip", "image/tiff"].map((format) => <option value={format} key={format} />)}</datalist>
            <IncludeUnknown field="format" values={values} />
          </div>
          <div className="filter-field">
            <label className="field">Maximum dataset bytes<input name="max_bytes" inputMode="numeric" pattern="[0-9]+" maxLength={19}
              placeholder="e.g. 10000000" defaultValue={first(values, "max_bytes")} /></label>
            <IncludeUnknown field="size" values={values} />
          </div>
          <button className="secondary" type="submit">Apply filters</button>
        </aside>
        <div className="result-column">
          <div className="sort-bar">
            <label>Ranker <select name="ranker" defaultValue={first(values, "ranker", "fts")}>
              <option value="fts">Full-text</option><option value="substring">Literal substring</option>
              {experimental.includes("semantic") && <option value="semantic">Semantic (experimental)</option>}
              {experimental.includes("hybrid") && <option value="hybrid">Hybrid (experimental)</option>}
            </select></label>
            <label>Sort <select name="sort" defaultValue={first(values, "sort", "relevance")}>
              <option value="relevance">Relevance</option><option value="title">Title A–Z</option>
              <option value="size_asc">Smallest datasets</option><option value="size_desc">Largest datasets</option>
            </select></label>
            <button className="sort-apply" type="submit">Update</button>
          </div>
          <Suspense key={params.toString()} fallback={<ResultLoading />}><Results params={params} /></Suspense>
        </div>
      </Form>
    </main>
  );
}
