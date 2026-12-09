import type { PortableSide, ProfileStatus } from "./catalog";
import { LoaderCard } from "./loader-card";
import { selectionParams, type Selection } from "./workspace";

export const profileStatus: Record<ProfileStatus, string> = {
  missing: "No file profile available.",
  file_unavailable: "The selected file profile is unavailable.",
  completed: "Profile completed for this acquired snapshot.",
  stale: "Stale profile. Metrics are withheld.",
  failed: "The latest profile run failed.",
  interrupted: "The latest profile run was interrupted.",
  running: "Profile run is incomplete.",
};

export function ExportLink({selection}: {selection: Selection}) {
  return <a className="primary" href={`/export?${selectionParams(selection)}`}>Export JSON</a>;
}

export function appliedPickerValue(side: PortableSide | undefined) {
  const selected = side?.profile.selected_file_id;
  return selected && side.profile.files.some((file) => file.file_id === selected) ? selected : "";
}

export function FilePicker({side, name, label}: {side: PortableSide; name: string; label: string}) {
  if (!side.profile.files.length) return null;
  return <label className="field">{label}
    <select name={name} defaultValue={appliedPickerValue(side)}>
      <option value="">Default file</option>
      {side.profile.files.map((file) =>
        <option key={file.file_id} value={file.file_id}>{file.file_name} ({file.status})</option>)}
    </select>
  </label>;
}

export function DatasetExport({side, path, prior}: {side: PortableSide; path: string; prior: URLSearchParams}) {
  const selection: Selection = {
    left: `${side.ref.source}:${side.ref.source_record_id}`,
    left_file: side.profile.selected_file_id ?? undefined,
  };
  return <section className="sheet files read-panel" aria-labelledby="export-dataset-heading">
    <h2 id="export-dataset-heading">Export and load</h2>
    {side.profile.files.length > 1 && <form className="workspace-form" action={path}>
      {[...prior.entries()].map(([key, value], index) => <input key={index} type="hidden" name={key} value={value} />)}
      <FilePicker side={side} name="profile_file" label="File for export" />
      <button type="submit" className="secondary">Use file</button>
    </form>}
    <p className="profile-meta">{profileStatus[side.profile.status]}</p>
    <ExportLink selection={selection} />
    <LoaderCard loader={side.profile.loader} />
  </section>;
}
