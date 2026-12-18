import { comparisonExamples } from "./comparison-examples";
import { parseRef, refKey, selectionFrom, selectionParams } from "./workspace";
import { CatalogUnavailable } from "./catalog-unavailable";
import { RecordActions } from "./workspace-client";
import { Suspense } from "react";
import Form from "next/form";
import Link from "next/link";
import { catalogOverview, first, getPortable, queryParams, searchCatalog, type Query, type Source } from "./catalog";
import { accessName, bytes, matchName, sourceName, unknownName } from "./labels";

const exampleComparison = "/compare?left=zenodo%3A15388336&right=zenodo%3A8341366&left_file=8f177007-2ebc-4622-a0ca-f5ecd4392018";
const recordKindLabel = { dataset: "Dataset", indicator: "Indicator", collection: "Collection" };
const countFormat = new Intl.NumberFormat("en-US");

const filterNames = {
  source: "Source", access: "Reported access", license: "File license",
  format: "File format", max_bytes: "Maximum dataset bytes", include_unknown: "Include unknown",
} as const;

async function FeaturedComparisons({sourceCounts}: {sourceCounts?: Partial<Record<Source, number>>}) {
  const [zenodo, ...otherExamples] = await Promise.all(
    [{ href: exampleComparison }, ...comparisonExamples].map(async ({href}) => {
      const selection = selectionFrom(new URLSearchParams(href.split("?")[1]), true);
      if (!selection || !selection.right) return false;
      const left = parseRef(selection.left);
      const right = parseRef(selection.right);
      if (!left || !right) return false;
      const refs = [left, right];
      if (sourceCounts && refs.some(({source}) => !sourceCounts[source])) return false;
      const example = await getPortable(selectionParams(selection));
      const files = [selection.left_file, selection.right_file];
      return example?.records.length === refs.length && example.records.every(({ref, profile}, position) =>
        refKey(ref) === refKey(refs[position]) &&
        profile.status === "completed" && profile.report?.report &&
        (!files[position] || files[position] === profile.selected_file_id)
      );
    })
  );
  const available = comparisonExamples.filter((_, index) => otherExamples[index]);
  return <>
    {zenodo && <div className="comparison-example">
      <Link className="secondary" href={exampleComparison}>Try a dataset comparison</Link>
      <p>See a full CSV scan alongside a Parquet prefix sample.</p>
    </div>}
    {available.length > 0 && <section className="sheet read-panel comparison-examples" aria-labelledby="comparison-examples">
      <h2 id="comparison-examples">Try a cross-repository comparison</h2>
      <ul>{available.map(({question, note, href}) => <li key={href}>
        <Link href={href}>{question}</Link>
        <p>{note}</p>
      </li>)}</ul>
    </section>}
  </>;
}

function ActiveFilters({params}: {params: URLSearchParams}) {
  const filters = [...params].filter(([key]) => Object.hasOwn(filterNames, key));
  if (!filters.length) return null;
  return <ul className="active-filters" aria-label="Active filters">{filters.map(([key, value], index) => {
    const next = new URLSearchParams(params);
    next.delete(key, value);
    next.delete("page");
    const display = key === "source" ? sourceName[value as keyof typeof sourceName] ?? value
      : key === "access" ? accessName[value] ?? value
      : key === "include_unknown" ? unknownName[value] ?? value : value;
    const label = filterNames[key as keyof typeof filterNames];
    return <li key={index}><Link href={`/?${next}`} aria-label={`Remove filter: ${label} ${display}`}>
      {label}: {display} <span aria-hidden="true">×</span>
    </Link></li>;
  })}</ul>;
}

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
  return <div className="state search-loading" role="status">Searching the catalog…<div aria-hidden="true" /><div aria-hidden="true" /></div>;
}

async function Results({params, emptySources}: {params: URLSearchParams; emptySources: string[]}) {
  let result;
  try {
    result = await searchCatalog(params);
  } catch (error) {
    if (error instanceof Error && error.message === "experimental_unavailable") {
      const lexical = new URLSearchParams(params);
      lexical.set("ranker", "fts");
      return <div className="state" role="alert"><h2>Experimental ranking unavailable</h2>
        <p>The search model or its catalog embeddings are unavailable.</p><Link href={`/?${lexical}`}>Switch to full-text</Link>
      </div>;
    }
    if (error instanceof Error && error.message === "invalid_query") {
      return <div className="state" role="alert">
        <h2>Check your search filters</h2>
        <p>Use a declared file format and a whole number of bytes.</p>
        <Link href="/">Clear search</Link>
      </div>;
    }
    return <CatalogUnavailable retryHref={params.size ? `/?${params}` : "/"} clearSearch />;
  }
  const pageCount = Math.ceil(result.total / result.page_size);
  function pageLink(page: number) {
    const next = new URLSearchParams(params);
    next.set("page", String(page));
    return `/?${next}`;
  }
  const recovery = new URLSearchParams(params);
  for (const [filter, field] of [["access", "access"], ["license", "license"], ["format", "format"], ["max_bytes", "size"]]) {
    if (params.has(filter) && !params.getAll("include_unknown").includes(field)) recovery.append("include_unknown", field);
  }
  const allSelectedSourcesEmpty = emptySources.length > 0 &&
    params.getAll("source").every((source) => emptySources.includes(source));
  const withoutSource = new URLSearchParams(params);
  withoutSource.delete("source");
  withoutSource.delete("page");
  const canIncludeUnknown = recovery.toString() !== params.toString();
  recovery.delete("page");
  return <section aria-labelledby="result-title">
    <div className="results-head">
      <h2 id="result-title">Datasets</h2>
      <span role="status" className="figures">{result.total} {result.total === 1 ? "result" : "results"}</span>
    </div>
    <ActiveFilters params={params} />
    {result.items.length ? <ul className="records search-records">
      {result.items.map((item) => <li className="record" key={`${item.source}:${item.source_record_id}`}>
        <div className="record-content">
          <h3><Link href={`/datasets/${item.source}/${item.source_record_id}?${params}`}>{item.title}</Link></h3>
          <div className="record-meta">
            <span className="source">{sourceName[item.source]}</span>
            {item.record_kind && <span className="record-kind">{recordKindLabel[item.record_kind]}</span>}
            <span className={item.profile_available ? "record-profile" : undefined}>
              {item.profile_available === true ? "Profile available"
                : item.profile_available === false ? "No current profile" : "Profile availability unknown"}
            </span>
            <span className="figures">{item.source_record_id}</span>
            {item.published && <span>{item.published.value.split("T")[0]}</span>}
          </div>
          <p className="record-description">{item.description || "No description supplied."}</p>
          <dl className="record-facts">
            <div><dt>Declared file license</dt><dd>{item.file_license_evidence?.label ?? "Unknown"}<small>
              {item.file_license_evidence?.reviewed_id ? "Mapped source declaration"
                : item.file_license_evidence ? "No comparable license evidence" : "No declaration"}
            </small></dd></div>
            <div><dt>Reported file access</dt><dd>{accessName[item.access]}</dd></div>
            <div><dt>Dataset size</dt><dd>{bytes(item.size_bytes)}</dd></div>
            <div><dt>Metadata reuse</dt><dd>{item.metadata_reuse}</dd></div>
          </dl>
          {item.match_fields.length > 0 && <p className="match">Matched {item.match_fields.map((field) => matchName[field] ?? field).join(", ")}</p>}
          {item.unknown_filters.length > 0 && <p className="unknown">Included with unknown {item.unknown_filters.map((field) => unknownName[field]).join(", ")}</p>}
        </div>
        <RecordActions record={{source: item.source, source_record_id: item.source_record_id, title: item.title}} />
      </li>)}
    </ul> : <div className="state">
      <h3>{result.total ? "No datasets on this page" : "No datasets found"}</h3>
      {allSelectedSourcesEmpty && !result.total
        ? <><p>{emptySources.map((source) => sourceName[source as keyof typeof sourceName]).join(", ")} {emptySources.length === 1 ? "has" : "have"} no published records in this catalog.</p>
          <Link href={withoutSource.size ? `/?${withoutSource}` : "/"}>Search all sources</Link></>
        : canIncludeUnknown && !result.total
        ? <><p>Strict filters exclude records with unknown evidence. Include those records to broaden this search.</p>
          <Link href={`/?${recovery}`}>Include records with unknown evidence</Link></>
        : <p>Try a broader topic, search by DOI or record ID, or clear a filter.</p>}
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
  const {experimental_rankers: experimental, source_counts: sourceCounts} = await catalogOverview();
  const selectedSources = new Set(params.getAll("source"));
  const sources = Object.entries(sourceName).map(([source, label]) => ({
    source,
    label,
    published: sourceCounts ? (sourceCounts[source as keyof typeof sourceName] ?? 0) > 0 : null,
  }));
  const activeSourceCount = sources.filter(({published}) => published === true).length;
  const total = sourceCounts ? Object.values(sourceCounts).reduce((sum, count) => sum + count, 0) : null;
  const emptySources = sources.filter(({source, published}) => published === false && selectedSources.has(source))
    .map(({source}) => source);
  return (
    <main id="main" className="frame catalog-screen">
      <section className="intro" aria-labelledby="headline">
        <h1 id="headline">Find a public dataset</h1>
        <p>{total === null ? "Search public records by topic, DOI, or record ID."
          : `${countFormat.format(total)} public ${total === 1 ? "record" : "records"} from ${activeSourceCount} ${activeSourceCount === 1 ? "source" : "sources"}. Search by topic, DOI, or record ID.`}</p>
      </section>
      <Form key={params.toString()} action="/" className="catalog-grid">
        <div className="search-row">
          <label htmlFor="q" className="search-label">Search datasets</label>
          <div className="search-controls">
            <input id="q" name="q" type="search" maxLength={200} placeholder="e.g. climate, tourism, 10.5281/zenodo.24890974" defaultValue={first(values, "q")} />
            <button className="primary" type="submit">Search</button>
          </div>
        </div>
        <Suspense fallback={null}><FeaturedComparisons sourceCounts={sourceCounts} /></Suspense>
        <aside className="filters" aria-labelledby="filter-title">
          <div className="filter-head"><h2 id="filter-title">Filters</h2><Link href="/">Clear all</Link></div>
          <div className="filter-common">
            <label className="field">Source<select name="source" defaultValue={first(values, "source")}>
              <option value="">All sources</option>
              {sources.filter(({source, published}) => published !== false || selectedSources.has(source))
                .map(({source, label, published}) => <option key={source} value={source}>{label}{published === false ? " (0 published)" : ""}</option>)}
            </select></label>
            <div className="filter-field">
              <label className="field"><span className="filter-long">Source-reported file access</span><span className="filter-short">File access</span><select aria-label="Source-reported file access" name="access" defaultValue={first(values, "access")}>
                <option value="">Any access</option>{Object.entries(accessName).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              </select></label>
              <IncludeUnknown field="access" values={values} />
            </div>
            <div className="filter-field">
              <label className="field"><span className="filter-long">Declared file license</span><span className="filter-short">File license</span><select aria-label="Declared file license" name="license" defaultValue={first(values, "license")}>
                <option value="">Any license</option>{licenses.map((license) => <option key={license}>{license}</option>)}
              </select></label>
              <IncludeUnknown field="license" values={values} />
            </div>
          </div>
          <details className="filter-advanced" open={Boolean(first(values, "format") || first(values, "max_bytes")
            || params.getAll("include_unknown").some((field) => field === "format" || field === "size"))}>
            <summary>More filters</summary>
            <div className="filter-common">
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
            </div>
          </details>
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
              <option value="relevance">Relevance</option><option value="title">Title, A to Z</option>
              <option value="size_asc">Smallest datasets</option><option value="size_desc">Largest datasets</option>
            </select></label>
            <button className="sort-apply" type="submit">Update</button>
          </div>
          <Suspense key={params.toString()} fallback={<ResultLoading />}><Results params={params} emptySources={emptySources} /></Suspense>
        </div>
      </Form>
    </main>
  );
}
