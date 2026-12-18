import type { ReactNode } from "react";
import Link from "next/link";
import { comparisonExamples } from "../comparison-examples";
import { getPortable, repositoryLink, type PortableSide, type Query } from "../catalog";
import { accessName, bytes, sourceName } from "../labels";
import { LoaderCard } from "../loader-card";
import { ExportLink, FilePicker, appliedPickerValue, profileStatus } from "../portability-view";
import { CatalogUnavailable } from "../catalog-unavailable";
import { ComparisonToolbar } from "./comparison-toolbar";
import { ProfileSection } from "../profile-section";
import { refKey, selectionFrom, selectionParams } from "../workspace";
import { RecordActions } from "../workspace-client";

import { licenseState, observedCount, scopeName, scopeStatus } from "../evidence";

function querySelection(values: Query) {
  const result = new URLSearchParams();
  for (const name of ["left", "right", "left_file", "right_file"]) {
    const raw = values[name];
    for (const value of Array.isArray(raw) ? raw : [raw]) if (value) result.append(name, value);
  }
  return selectionFrom(result, true);
}

function SideHeading({side}: {side: PortableSide}) {
  const dataset = side.dataset;
  if (!dataset) return <article className="compare-side">
    <h2>Dataset unavailable</h2>
    <p className="figures">{refKey(side.ref)}</p>
    <p>This record is unavailable in the current catalog.</p>
  </article>;
  const repository = repositoryLink(dataset);
  return <article className="compare-side">
    <div className="record-meta"><span>{sourceName[dataset.source]}</span><span>{dataset.source_record_id}</span></div>
    <h2><Link href={`/datasets/${dataset.source}/${dataset.source_record_id}`}>{dataset.title}</Link></h2>
    {repository && <a href={repository} aria-label="Original repository record">Original record</a>}
    <RecordActions record={{...side.ref, title: dataset.title}} />
  </article>;
}

function SideReport({side, position}: {side: PortableSide; position: number}) {
  if (!side.dataset) return <section className="read-panel"><h2>File evidence unavailable</h2></section>;
  const profile = side.profile.report;
  return <div className="compare-report">
    {profile ? <ProfileSection files={[profile]} headingId={`comparison-profile-${position}`} />
      : <section className="comparison-no-profile" aria-labelledby={`comparison-profile-${position}`}>
        <h2 id={`comparison-profile-${position}`}>File profile</h2>
        <p>{profileStatus[side.profile.status]}</p>
      </section>}
    <LoaderCard loader={side.profile.loader} />
  </div>;
}

function scoped(side: PortableSide) {
  const report = side.profile.report?.report;
  return report ? scopeName[report.metrics.scope] : scopeStatus[side.profile.status];
}

function fileMeasure(side: PortableSide, value: number | null | undefined, format: (value: number) => string) {
  if (!side.profile.report?.report) return "—";
  return value == null ? "Not declared" : format(value);
}

function ComparisonTable({records}: {records: PortableSide[]}) {
  const rows: {heading: string; fields: [string, (side: PortableSide) => ReactNode][]}[] = [
    {heading: "File profile", fields: [
      ["Scan scope", (side) => <span className="scope-label">{scoped(side)}</span>],
      ["Profiled file", (side) => side.profile.report?.file_name ?? "—"],
      ["Reviewed named-file license", (side) => side.profile.loader
        ? <a href={side.profile.loader.license_url}>{side.profile.loader.license_id}</a> : "—"],
      ["File version", (side) => side.profile.report?.source_version ?? (side.profile.report ? side.profile.loader?.version_doi ?? "Unknown" : "—")],
      ["Observed rows", (side) => fileMeasure(side, side.profile.report?.report?.metrics.observed_rows, (n) => observedCount.format(n))],
      ["Profiled file bytes", (side) => fileMeasure(side, side.profile.report?.report?.input_bytes, bytes)],
      ["Rows declared in Parquet footer", (side) => {
        if (side.profile.report?.file_format !== "parquet") return "—";
        return fileMeasure(side, side.profile.report.report?.metrics.parquet_declared_rows, (n) => observedCount.format(n));
      }],
    ]},
    {heading: "Source record", fields: [
      ["Source-reported file access", (side) => side.dataset ? accessName[side.dataset.access] : "—"],
      ["Declared file license", (side) => side.dataset?.file_license_evidence?.label ?? "Unknown"],
      ["License evidence", (side) => side.dataset ? licenseState[side.dataset.file_license_status] : "—"],
      ["Dataset-level size", (side) => side.dataset ? bytes(side.dataset.size_bytes) : "—"],
      ["Declared dataset rows", (side) => side.dataset?.row_count?.toLocaleString("en-US") ?? "Unknown"],
      ["Provider-declared formats", (side) => side.dataset?.formats.join(", ") || "Unknown"],
      ["Source", (side) => side.dataset ? sourceName[side.dataset.source] : "—"],
      ["Record ID", (side) => side.dataset?.source_record_id],
      ["Record DOI", (side) => side.dataset?.identifiers.doi ?? "Unknown"],
      ["Source version", (side) => side.dataset?.source_version ?? "Unknown"],
      ["Publication date", (side) => side.dataset?.published ? `${side.dataset.published.value} (${side.dataset.published.precision})` : "Unknown"],
    ]},
  ];
  return <table className="comparison-table" role="table">
    <caption className="sr-only">File measurements and source record evidence</caption>
    <thead role="rowgroup"><tr role="row">
      <th scope="col" role="columnheader" className="comparison-field"><span>Evidence</span></th>
      {records.map((side, index) => <th scope="col" role="columnheader" key={refKey(side.ref)}>
        <span className="comparison-position">{index === 0 ? "First dataset" : "Second dataset"}</span>
        <SideHeading side={side} />
      </th>)}
    </tr></thead>
    {rows.map(({heading, fields}) => <tbody role="rowgroup" key={heading}>
      <tr role="row" className="comparison-group"><th role="rowheader" colSpan={3} scope="rowgroup">{heading}</th></tr>
      {fields.map(([label, render]) => <tr role="row" key={label}>
        <th scope="row" role="rowheader">{label}</th>
        {records.map((side) => <td role="cell" key={refKey(side.ref)}>{side.dataset ? render(side) : "—"}</td>)}
      </tr>)}
    </tbody>)}
  </table>;
}

export default async function ComparePage({searchParams}: {searchParams: Promise<Query>}) {
  const selection = querySelection(await searchParams);
  const exportData = selection ? await getPortable(selectionParams(selection)) : null;
  const records = exportData?.records ?? [];
  const appliedSelection = selection && {
    ...selection,
    left_file: records[0]?.profile.selected_file_id ?? undefined,
    right_file: records[1]?.profile.selected_file_id ?? undefined,
  };
  const example = selection && comparisonExamples.find(({href}) => {
    const link = new URLSearchParams(href.split("?")[1]);
    return ["left", "left_file", "right", "right_file"].every(
      (key) => selectionParams(selection).get(key) === link.get(key)
    );
  });
  const a = records[0]?.profile.report?.report?.metrics;
  const b = records[1]?.profile.report?.report?.metrics;
  const differ = !!a && !!b && (a.scope !== b.scope || a.observed_rows !== b.observed_rows
    || a.observed_columns !== b.observed_columns || a.parser_version !== b.parser_version
    || records[0].profile.report?.file_format !== records[1].profile.report?.file_format
    || a.malformed_rows_skipped !== b.malformed_rows_skipped);
  return <main id="main" className="frame detail workspace-page comparison-screen">
    <Link href="/" className="back">Back to search</Link>
    <header className="detail-head">
      <h1>Compare datasets</h1>
      <p>Dataset declarations and measured file profiles have separate scopes.</p>
      {example && <div className="scope-note"><strong>{example.question}</strong><p>{example.note}</p></div>}
    </header>
    {!selection ? <div className="state">
      <h2>Select two distinct catalog records</h2>
      <p>Use Compare from search, a dataset page, or your collections.</p>
      <Link href="/collections">Open collections</Link>
    </div> : !appliedSelection || !exportData ? <CatalogUnavailable retryHref={`/compare?${selectionParams(selection)}`} /> : <>
      {records.some((record) => record.profile.files.length > 1)
        ? <ComparisonToolbar key={selectionParams(selection).toString()} selection={appliedSelection} leftFile={appliedPickerValue(records[0])} rightFile={appliedPickerValue(records[1])}>
            {records.map((side, index) => <FilePicker key={refKey(side.ref)} side={side}
              name={index === 0 ? "left_file" : "right_file"} label={index === 0 ? "First profile file" : "Second profile file"} />)}
          </ComparisonToolbar>
        : <div className="comparison-toolbar"><ExportLink selection={appliedSelection} /></div>}
      {differ && <p className="scope-note">These file reports have different scopes, denominators, or parser methods.</p>}
      <ComparisonTable records={records} />
      <div className="comparison-grid">{records.map((side, index) => <SideReport side={side} position={index} key={refKey(side.ref)} />)}</div>
    </>}
  </main>;
}
