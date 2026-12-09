import type { ProfileColumn, ProfileFile } from "./catalog";
import { bytes } from "./labels";

const number = new Intl.NumberFormat("en-US", {maximumSignificantDigits: 6});
const date = new Intl.DateTimeFormat("en-US", {dateStyle: "medium", timeZone: "America/Los_Angeles"});
const percent = new Intl.NumberFormat("en-US", {style: "percent", maximumFractionDigits: 2});
const limitations: Record<string, string> = {
  demo_summary_only: "The reviewed demo includes file-level aggregates. Column summaries were omitted.",
  prefix_only: "Observations describe the prefix only. This was not a random sample.",
  malformed_csv_rows_skipped: "Rows with malformed field counts were skipped.",
  duplicate_budget_exceeded: "Duplicate fraction was skipped after the distinct-row budget was reached.",
  category_values_suppressed: "Category values are withheld. Group counts exclude rare groups.",
  cardinality_bounded: "Cardinality is shown as a lower bound where its memory budget was reached.",
  target_groups_suppressed: "Some target groups were withheld or exceeded the counting budget.",
};
const unavailable = {
  failed: "The latest run failed. No metrics are available.",
  interrupted: "The latest run was interrupted. No metrics are available.",
  running: "A profile run is incomplete. No metrics are available yet.",
  stale: "A profile exists for an earlier or ineligible catalog snapshot. Its metrics are withheld.",
};

function statistics(column: ProfileColumn) {
  const values = column.numeric;
  if (!values) return "—";
  return <div>Min {number.format(values.minimum)}, max {number.format(values.maximum)}
    <br />Mean {number.format(values.mean)}{values.stddev_population !== null
      ? `, SD ${number.format(values.stddev_population)}` : ""}</div>;
}

function FileReport({file}: {file: ProfileFile}) {
  const report = file.report;
  return (
    <article className="profile-file">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3>{file.file_name}</h3>
        <span className="figures">{file.file_format.toUpperCase()}</span>
      </div>
      <p className="profile-meta">Source version {file.source_version ?? "unknown"}, file ID {file.file_id}</p>
      {file.status !== "completed" || !report ? <p role="status">{file.status === "completed" ? "Profile unavailable." : unavailable[file.status]}</p> : <>
        <dl className="record-facts profile-facts">
          <div><dt>Status</dt><dd>{report.metrics.scope === "full" ? "Full-file scan completed" : "Prefix sample completed"}</dd></div>
          <div><dt>Rows observed</dt><dd>{number.format(report.metrics.observed_rows)}</dd></div>
          <div><dt>Columns observed</dt><dd>{number.format(report.metrics.observed_columns)}</dd></div>
          <div><dt>Input bytes</dt><dd>{bytes(report.input_bytes)}</dd></div>
          <div><dt>Malformed rows skipped</dt><dd>{number.format(report.metrics.malformed_rows_skipped)}</dd></div>
          <div><dt>Duplicate rows</dt><dd>{report.metrics.duplicate_fraction === null ? "Unavailable" : percent.format(report.metrics.duplicate_fraction)}</dd></div>
        </dl>
        {report.metrics.parquet_declared_rows !== null && <p>Parquet footer declares {number.format(report.metrics.parquet_declared_rows)} rows and {report.metrics.parquet_declared_columns} columns.</p>}
        <p className="profile-meta">Acquired snapshot using PyArrow {report.metrics.parser_version}, {file.finished_at && <time dateTime={file.finished_at}>{date.format(new Date(file.finished_at))}</time>}</p>
        {file.file_sha256 && <p className="profile-meta checksum">SHA-256 <code>{file.file_sha256}</code></p>}
        {report.metrics.columns.length > 0 && <div className="overflow-x-auto">
          <table>
            <caption className="sr-only">Column schema and quality measures for {file.file_name}</caption>
            <thead><tr><th scope="col">Column</th><th scope="col">Type</th><th scope="col">Missing</th>
              <th scope="col">Distinct</th><th scope="col">Numeric summary</th><th scope="col">Frequent group counts</th></tr></thead>
            <tbody>{report.metrics.columns.map((column) => <tr key={column.position}>
              <th scope="row">{column.label}</th><td>{column.data_type}</td>
              <td>{number.format(column.null_count)} ({percent.format(column.missing_fraction)})</td>
              <td>{column.cardinality === null ? "Withheld" : `${column.cardinality_status === "lower_bound" ? "≥ " : ""}${number.format(column.cardinality)}`}</td>
              <td>{statistics(column)}</td><td>{column.frequent_group_counts.join(", ") || "—"}</td>
            </tr>)}</tbody>
          </table>
        </div>}
        {report.metrics.target_column !== null && <p>Confirmed target column {report.metrics.target_column}. Anonymous group counts {report.metrics.target_group_counts?.join(", ") || "withheld"}.</p>}
        <ul className="profile-limitations">{report.metrics.limitations.map((code) => <li key={code}>{limitations[code]}</li>)}</ul>
      </>}
    </article>
  );
}

export function ProfileSection({files, headingId = "file-profiles"}: {files: ProfileFile[] | null; headingId?: string}) {
  return <section className="sheet files read-panel" aria-labelledby={headingId}>
    <h2 id={headingId}>File profiles</h2>
    {files === null ? <p role="status">Profile status is temporarily unavailable.</p>
      : files.length === 0 ? <p>No file profile available for this dataset.</p>
      : files.map((file) => <FileReport key={file.file_id} file={file} />)}
  </section>;
}
