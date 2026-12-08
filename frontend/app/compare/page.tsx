import Link from "next/link";
import { getPortable, repositoryLink, type PortableSide, type Query } from "../catalog";
import { accessName, bytes, sourceName } from "../labels";
import { LoaderCard } from "../loader-card";
import { ExportLink, FilePicker, profileStatus } from "../portability-view";
import { ProfileSection } from "../profile-section";
import { refKey, selectionFrom, selectionParams } from "../workspace";
import { RecordActions } from "../workspace-client";

const licenseState: Record<string, string> = {
  declared: "Mapped source declaration", unmapped: "Unmapped declaration", unknown: "No declaration",
  unresolved: "Unresolved evidence", non_comparable: "Non-comparable declarations",
  confirmed_contradiction: "Confirmed contradiction",
};

function querySelection(values: Query) {
  const result = new URLSearchParams();
  for (const name of ["left", "right", "left_file", "right_file"]) {
    const raw = values[name];
    for (const value of Array.isArray(raw) ? raw : [raw]) if (value) result.append(name, value);
  }
  return selectionFrom(result, true);
}

function Side({side, position}: {side: PortableSide; position: number}) {
  const dataset = side.dataset;
  if (!dataset) return <article className="sheet read-panel compare-side">
    <h2>Dataset unavailable</h2>
    <p className="figures">{refKey(side.ref)}</p>
    <p>This record is unavailable in the current catalog.</p>
  </article>;
  const repository = repositoryLink(dataset);
  const profile = side.profile.report;
  const values = [
    ["Source", sourceName[dataset.source]],
    ["Record ID", dataset.source_record_id],
    ["Publication date", dataset.published ? `${dataset.published.value} (${dataset.published.precision})` : "Unknown"],
    ["Source version", dataset.source_version ?? "Unknown"],
    ["Record DOI", dataset.identifiers.doi ?? "Unknown"],
    ["Declared file license", dataset.file_license_evidence?.label ?? "Unknown"],
    ["License evidence", licenseState[dataset.file_license_status]],
    ["Source-reported file access", accessName[dataset.access]],
    ["Provider-declared formats", dataset.formats.join(", ") || "Unknown"],
    ["Dataset-level size", bytes(dataset.size_bytes)],
    ["Declared dataset rows", dataset.row_count === null ? "Unknown" : dataset.row_count.toLocaleString("en-US")],
  ] as const;
  return <article className="sheet read-panel compare-side">
    <div className="record-meta">{refKey(side.ref)}</div>
    <h2><Link href={`/datasets/${dataset.source}/${dataset.source_record_id}`}>{dataset.title}</Link></h2>
    {repository && <a href={repository}>Original repository record ↗</a>}
    <RecordActions record={{...side.ref, title: dataset.title}} />
    <dl className="metadata compare-facts">
      {values.map(([key,value]) => <div key={key}><dt>{key}</dt><dd>{value}</dd></div>)}
    </dl>
    {profile ? <ProfileSection files={[profile]} headingId={`comparison-profile-${position}`} />
      : <section className="comparison-no-profile" aria-labelledby={`comparison-profile-${position}`}>
        <h3 id={`comparison-profile-${position}`}>File profile</h3>
        <p>{profileStatus[side.profile.status]}</p>
      </section>}
    <LoaderCard loader={side.profile.loader} />
  </article>;
}

export default async function ComparePage({searchParams}: {searchParams: Promise<Query>}) {
  const selection = querySelection(await searchParams);
  const exportData = selection ? await getPortable(selectionParams(selection)) : null;
  const records = exportData?.records ?? [];
  const a = records[0]?.profile.report?.report?.metrics;
  const b = records[1]?.profile.report?.report?.metrics;
  const differ = !!a && !!b && (a.scope !== b.scope || a.observed_rows !== b.observed_rows
    || a.observed_columns !== b.observed_columns || a.parser_version !== b.parser_version
    || records[0].profile.report?.file_format !== records[1].profile.report?.file_format
    || a.malformed_rows_skipped !== b.malformed_rows_skipped);
  return <main id="main" className="frame detail workspace-page">
    <Link href="/" className="back">← Back to search</Link>
    <header className="detail-head">
      <h1>Compare datasets</h1>
      <p>Dataset declarations and measured file profiles have separate scopes.</p>
    </header>
    {!selection || !exportData ? <div className="state">
      <h2>{selection ? "Comparison temporarily unavailable" : "Select two distinct catalog records"}</h2>
      <p>{selection ? "Try again after the local catalog is available." : "Use Compare from search, a dataset page, or your collections."}</p>
      <Link href="/collections">Open collections</Link>
    </div> : <>
      <div className="comparison-toolbar">
        {records.some((record) => record.profile.files.length > 1) && <form action="/compare" className="workspace-form">
          <input type="hidden" name="left" value={selection.left} />
          <input type="hidden" name="right" value={selection.right} />
          {records.map((side, index) => <FilePicker key={refKey(side.ref)} side={side}
            name={index === 0 ? "left_file" : "right_file"} label={index === 0 ? "First profile file" : "Second profile file"} />)}
          <button type="submit" className="secondary">Apply file choices</button>
        </form>}
        <ExportLink selection={{...selection, left_file: records[0]?.profile.selected_file_id ?? undefined,
          right_file: records[1]?.profile.selected_file_id ?? undefined}} />
      </div>
      {differ && <p className="scope-note">These file reports have different scopes, denominators, or parser methods. Compare their measurements in that context.</p>}
      <div className="comparison-grid">{records.map((side, index) => <Side side={side} position={index} key={refKey(side.ref)} />)}</div>
    </>}
  </main>;
}
