import Link from "next/link";
import { notFound } from "next/navigation";
import { first, getDataset, getPortable, getProfiles, queryParams, repositoryLink, type Query } from "../../../catalog";
import { accessName, bytes, sourceName } from "../../../labels";
import { ProfileSection } from "../../../profile-section";
import { DatasetExport } from "../../../portability-view";
import { RecordActions } from "../../../workspace-client";
import { licenseState, observedCount, scopeName, scopeStatus } from "../../../evidence";
import { selectionParams } from "../../../workspace";

function list(values: string[] | null) {
  return values?.length ? values.join(", ") : "Unknown";
}

const identifierName: Record<string, string> = {
  doi: "DOI", concept_doi: "Concept DOI", concept_record_id: "Concept record ID", related_resource_doi: "Related resource DOI", indicator_code: "Indicator code",
};

export default async function DatasetPage({params, searchParams}: {
  params: Promise<{source: string; id: string}>;
  searchParams: Promise<Query>;
}) {
  const {source, id} = await params;
  const [dataset, profiles] = await Promise.all([getDataset(source, id), getProfiles(source, id)]);
  if (!dataset) notFound();
  const values = await searchParams;
  const prior = queryParams(values);
  const requestedFile = first(values, "profile_file");
  const portable = await getPortable(selectionParams({
    left: `${dataset.source}:${dataset.source_record_id}`,
    left_file: /^[a-zA-Z0-9-]{1,64}$/.test(requestedFile) ? requestedFile : undefined,
  }));
  const portableSide = portable?.records[0];
  const repository = repositoryLink(dataset);
  const profiledFile = portableSide?.profile.report
    ?? (!requestedFile ? profiles?.find((file) => file.status === "completed" && file.report) : undefined);
  const measured = profiledFile?.report;
  const scope = measured ? scopeName[measured.metrics.scope] : portableSide
    ? scopeStatus[portableSide.profile.status]
    : profiles?.length ? scopeStatus[profiles[0].status] : profiles ? "No profile" : "Profile status unavailable";
  const facts = [
    ["Source record ID", dataset.source_record_id],
    ["Dataset size", bytes(dataset.size_bytes)],
    ["Published", dataset.published ? `${dataset.published.value} (${dataset.published.precision})` : "Unknown"],
    ["Source version", dataset.source_version ?? "Unknown"],
    ["Publisher", dataset.publisher ?? "Unknown"],
  ];

  return <main id="main" className="frame detail dataset-screen">
    <Link href={prior.size ? `/?${prior}` : "/"} className="back">Back to search</Link>
    <header className="detail-head">
      <h1>{dataset.title}</h1>
      <div className="record-meta">
        <span>{sourceName[dataset.source]}</span>
        <span className="figures">{dataset.source_record_id}</span>
        {dataset.creators?.length ? <span>{list(dataset.creators)}</span> : <span>Creators unknown</span>}
      </div>
      <div className="dataset-actions">
        {repository && <a className="primary repository-link" href={repository}>{
          dataset.source === "gbif" && new URL(repository).host !== "www.gbif.org"
            ? "View publisher record"
            : `View on ${sourceName[dataset.source]}`
        }</a>}
        <RecordActions record={{source: dataset.source, source_record_id: dataset.source_record_id, title: dataset.title}} />
      </div>
    </header>
    <aside className="evidence-index" aria-labelledby="record">
      <h2 id="record">Source record</h2>
      <dl className="evidence-grid">
        <div><dt>Source-reported file access</dt><dd>{accessName[dataset.access]}</dd></div>
        <div><dt>Declared file license</dt><dd>{dataset.file_license_evidence?.label ?? "Unknown"}
          <small aria-label="File license evidence">{licenseState[dataset.file_license_status]}</small></dd></div>
        <div><dt>Metadata reuse</dt><dd>{dataset.metadata_reuse_url
          ? <a href={dataset.metadata_reuse_url}>{dataset.metadata_reuse}</a> : dataset.metadata_reuse}</dd></div>
        {dataset.record_kind && <>
          <div><dt>Dataset license</dt><dd>{dataset.dataset_license?.label ?? "Unknown"}</dd></div>
          <div><dt>Metadata visibility</dt><dd>{dataset.access_evidence?.public_metadata ? "Public metadata" : "Unknown"}</dd></div>
          <div><dt>Suggested citation</dt><dd>{dataset.citation ?? "Unknown"}</dd></div>
        </>}
        <div><dt>Measured file profile</dt><dd><span className="scope-label">{scope}</span>
          {profiledFile && measured && <small>{profiledFile.file_name}<br />
            {observedCount.format(measured.metrics.observed_rows)} observed rows, {bytes(measured.input_bytes)} in file
            <br />{profiledFile.source_version ? `Version ${profiledFile.source_version}`
              : dataset.identifiers.doi ? `DOI ${dataset.identifiers.doi}` : "Version unknown"}</small>}
        </dd></div>
      </dl>
    </aside>
    <nav className="dataset-jumps" aria-label="Dataset sections">
      <a href="#file-profiles">File profiles</a>
      <a href="#provenance">Provenance</a>
      {portableSide && <a href="#export-dataset-heading">Export and load</a>}
    </nav>
    <ProfileSection files={profiles} />
    {portableSide && <DatasetExport side={portableSide} path={`/datasets/${dataset.source}/${dataset.source_record_id}`} prior={prior} />}
    <div className="detail-grid">
      <section className="sheet read-panel" aria-labelledby="description">
        <h2 id="description">Dataset description</h2>
        <p className="detail-prose">{dataset.description || "No description supplied."}</p>
        <dl className="metadata">
          <div><dt>Tags</dt><dd>{list(dataset.tags)}</dd></div>
          <div><dt>Subjects</dt><dd>{list(dataset.subjects)}</dd></div>
          <div><dt>Documentation signals</dt><dd>{list(dataset.documentation_signals)}</dd></div>
          <div><dt>Structured row count</dt><dd>{dataset.row_count ?? "Unknown"}</dd></div>
          <div><dt>Modality</dt><dd>{list(dataset.modality)}</dd></div>
          <div><dt>Task</dt><dd>{list(dataset.task)}</dd></div>
        </dl>
      </section>
      <section className="sheet read-panel" aria-labelledby="provenance">
        <h2 id="provenance">Source provenance</h2>
        <dl className="metadata">
          {facts.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}
          {Object.entries(dataset.identifiers).map(([name, value]) => <div key={name}><dt>{identifierName[name] || name}</dt><dd className="figures">{value}</dd></div>)}
        </dl>
      </section>
    </div>
    <section className="sheet files read-panel" aria-labelledby="files">
      <h2 id="files">Declared files</h2>
      {dataset.files?.length ? <div className="overflow-x-auto">
        <table><thead><tr><th scope="col">File</th><th scope="col">Format</th><th scope="col">File size</th></tr></thead>
          <tbody>{dataset.files.map((file, position) => <tr key={position}>
            <td>{file.name ?? "Unknown"}</td><td>{!file.format || ["undefined", "unknown"].includes(file.format.toLowerCase()) ? "Unknown" : file.format}</td><td className="figures">{bytes(file.size_bytes)}</td>
          </tr>)}</tbody>
        </table>
      </div> : <p>{dataset.files ? "No file metadata listed." : "File metadata is unknown."}</p>}
    </section>
  </main>;
}
