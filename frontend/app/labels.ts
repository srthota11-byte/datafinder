export const sourceName = {
  figshare: "Figshare", zenodo: "Zenodo", dryad: "Dryad", openml: "OpenML",
  worldbank: "World Bank Indicator", nasa: "NASA Earthdata Collection", gbif: "GBIF",
};
export const accessName: Record<string, string> = {
  open: "Open", restricted: "Restricted", closed: "Closed", embargoed: "Embargoed",
  metadata_only: "Metadata only", external: "External", unknown: "Unknown",
};
export const matchName: Record<string, string> = {
  title: "title", tags: "tags", subjects: "subjects", description: "description",
  source_record_id: "record ID", doi: "DOI", embedding_similarity: "semantic similarity",
};
export const unknownName: Record<string, string> = {
  access: "file access", license: "file license", format: "declared format", size: "dataset size",
};

const number = new Intl.NumberFormat("en-US");

export function bytes(value: number | null) {
  return value === null ? "Unknown" : `${number.format(value)} B`;
}
