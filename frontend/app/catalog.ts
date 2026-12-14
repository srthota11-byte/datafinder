import "server-only";

import { parseRef, type Provider } from "./workspace";

export type Source = Provider;
export type Query = Record<string, string | string[] | undefined>;

interface SourceDate { value: string; precision: string }
interface License { label: string; reviewed_id: string | null; scope: string }
export interface Dataset {
  source: Source;
  source_record_id: string;
  canonical_url: string | null;
  title: string;
  description: string | null;
  published: SourceDate | null;
  metadata_reuse: string;
  file_license_evidence: License | null;
  access: string;
  size_bytes: number | null;
  formats: string[];
}

export interface SearchHit extends Dataset {
  record_kind?: "dataset" | "indicator" | "collection";
  profile_available?: boolean | null;
  score: number | null;
  match_fields: string[];
  unknown_filters: string[];
}

export interface SearchPage { items: SearchHit[]; total: number; page: number; page_size: number }

export interface DatasetDetail extends Dataset {
  metadata_reuse_url?: string | null;
  dataset_license?: { label: string; url?: string } | null;
  citation?: string | null;
  record_kind?: string | null;
  access_evidence?: Record<string, string | boolean> | null;
  file_license_status: "declared" | "unmapped" | "unknown" | "unresolved" | "non_comparable" | "confirmed_contradiction";
  creators: string[] | null;
  publisher: string | null;
  source_version: string | null;
  identifiers: Record<string, string>;
  tags: string[] | null;
  subjects: string[] | null;
  row_count: number | null;
  modality: string[] | null;
  task: string[] | null;
  documentation_signals: string[] | null;
  files: { name: string | null; format: string | null; size_bytes: number | null; row_count: number | null; access: string | null }[] | null;
}

export const queryKeys = ["q", "source", "access", "license", "format", "max_bytes", "include_unknown", "ranker", "sort", "page"] as const;

export function queryParams(values: Query) {
  const params = new URLSearchParams();
  for (const key of queryKeys) {
    const raw = values[key];
    for (const value of Array.isArray(raw) ? raw : [raw]) {
      if (value?.trim()) params.append(key, value);
    }
  }
  return params;
}

export function first(values: Query, key: string, fallback = "") {
  const value = values[key];
  return (Array.isArray(value) ? value[0] : value) ?? fallback;
}

async function request(path: string) {
  const origin = process.env.DATAFINDER_API_ORIGIN || "http://127.0.0.1:8000";
  return fetch(new URL(path, origin), { cache: "no-store", signal: AbortSignal.timeout(5000) });
}

export async function searchCatalog(params: URLSearchParams): Promise<SearchPage> {
  const response = await request(`/v1/datasets?${params}`);
  if (response.status === 503 && ["semantic", "hybrid"].includes(params.get("ranker") || "")) {
    const body = await response.json().catch(() => null);
    if ([
      "Experimental ranking requires an enabled local model.",
      "The local query encoder is unavailable.",
      "There are no current embeddings for the active model.",
    ].includes(body?.detail)) throw new Error("experimental_unavailable");
  }
  if (response.status === 422) throw new Error("invalid_query");
  if (!response.ok) throw new Error("catalog_unavailable");
  return response.json();
}

export async function getDataset(source: string, id: string): Promise<DatasetDetail | null> {
  if (!parseRef(`${source}:${id}`)) return null;
  const response = await request(`/v1/datasets/${source}/${id}`);
  if (response.status === 404) return null;
  if (!response.ok) throw new Error("catalog_unavailable");
  return response.json();
}

export function repositoryLink(dataset: Dataset) {
  if (!dataset.canonical_url) return null;
  try {
    const url = new URL(dataset.canonical_url);
    const hosts: Record<Source, string> = {
      zenodo: "zenodo.org", figshare: "figshare.com", dryad: "datadryad.org",
      openml: "www.openml.org", worldbank: "data.worldbank.org",
      nasa: "search.earthdata.nasa.gov", gbif: "www.gbif.org",
      uci: "archive.ics.uci.edu", harvard: "dataverse.harvard.edu", cern: "opendata.cern.ch",
      census: "api.census.gov", pangaea: "doi.pangaea.de", hydroshare: "www.hydroshare.org",
    };
    if (url.protocol !== "https:" || url.username || url.password || url.hash || url.port) return null;
    if (dataset.source === "worldbank" && url.host === "databank.worldbank.org") {
      const path = `/metadataglossary/world-development-indicators/series/${dataset.source_record_id}`;
      return url.pathname === path && !url.search ? url.href : null;
    }
    if (dataset.source === "gbif" && url.host !== hosts.gbif) {
      const publisherPaths = new Map([
        ["ipt.jbrj.gov.br", /^\/reflora\/resource\?r=[a-zA-Z0-9_-]+$/],
        ["ipt.saiab.ac.za", /^\/resource\?r=[a-zA-Z0-9_-]+$/],
        ["ipt.vtatlasoflife.org", /^\/resource\?r=[a-zA-Z0-9_-]+$/],
        ["ipt-obis.gbif.us", /^\/resource\?r=[a-zA-Z0-9_-]+$/],
        ["ipt.gbif.us", /^\/resource\?r=[a-zA-Z0-9_-]+$/],
        ["collections.ala.org.au", /^\/public\/show\/dr[0-9]+$/],
        ["zenodo.org", /^\/records\/[1-9][0-9]*$/],
        ["tb.plazi.org", /^\/GgServer\/summary\/[A-Fa-f0-9]{32}$/],
      ]);
      return publisherPaths.get(url.host)?.test(url.pathname + url.search) ? url.href : null;
    }
    if (dataset.source === "harvard") {
      return url.host === hosts.harvard && url.pathname === "/dataset.xhtml" &&
        url.search === `?persistentId=doi:10.7910/DVN/${dataset.source_record_id}` ? url.href : null;
    }
    const newPaths: Partial<Record<Source, string>> = {
      cern: `/record/${dataset.source_record_id}`,
      census: `/data/${dataset.source_record_id.replaceAll(".", "/")}.html`,
      pangaea: `/10.1594/PANGAEA.${dataset.source_record_id}`,
      hydroshare: `/resource/${dataset.source_record_id}/`,
    };
    const expectedPath = newPaths[dataset.source];
    if (expectedPath && url.pathname !== expectedPath) return null;
    if (dataset.source === "uci") {
      const match = url.pathname.match(/^\/dataset\/([1-9][0-9]*)(?:\/[a-zA-Z0-9+_-]+)?$/);
      if (match?.[1] !== dataset.source_record_id) return null;
    }
    const allowedQuery = dataset.source === "nasa"
      ? url.pathname === "/search/granules" && url.search === `?p=${dataset.source_record_id}`
      : !url.search;
    return url.host === hosts[dataset.source] && allowedQuery ? url.href : null;
  } catch {
    return null;
  }
}

interface CatalogOverview {
  experimental_rankers: string[];
  source_counts?: Partial<Record<Source, number>>;
}

export async function catalogOverview(): Promise<CatalogOverview> {
  try {
    const response = await request("/v1/capabilities");
    if (response.ok) return await response.json();
  } catch {
    // Search manages its own request and displays its existing retry state.
  }
  return { experimental_rankers: [] };
}

export interface ProfileColumn {
  position: number;
  label: string;
  data_type: string;
  redacted: boolean;
  null_count: number;
  missing_fraction: number;
  cardinality: number | null;
  cardinality_status: "exact" | "lower_bound" | "suppressed";
  numeric: {count: number; minimum: number; maximum: number; mean: number; stddev_population: number | null} | null;
  frequent_group_counts: number[];
  groups_suppressed: boolean;
}

export interface ProfileFile {
  file_id: string;
  file_name: string;
  file_format: string;
  source_version: string | null;
  file_sha256: string | null;
  status: "completed" | "failed" | "interrupted" | "running" | "stale";
  started_at: string;
  finished_at: string | null;
  report: {
    metrics: {
      scope: "full" | "prefix";
      observed_rows: number;
      observed_columns: number;
      parquet_declared_rows: number | null;
      parquet_declared_columns: number | null;
      malformed_rows_skipped: number;
      columns: ProfileColumn[];
      duplicate_fraction: number | null;
      target_column: number | null;
      target_group_counts: number[] | null;
      parser_version: string;
      limitations: string[];
    };
    input_bytes: number;
    declared_bytes: number | null;
    isolation: string;
  } | null;
}

export async function getProfiles(source: string, id: string): Promise<ProfileFile[] | null> {
  if (!parseRef(`${source}:${id}`)) return null;
  try {
    const response = await request(`/v1/datasets/${source}/${id}/profiles`);
    if (!response.ok) return null;
    const result: {files: ProfileFile[]} = await response.json();
    return result.files;
  } catch {
    return null;
  }
}

export type ProfileStatus = "missing" | "file_unavailable" | ProfileFile["status"];
export interface LoadRecipe {
  kind: "verified_local_file";
  source_landing: string;
  version_doi: string;
  attribution: string;
  license_id: string;
  license_url: string;
  file_sha256: string;
  python: string;
}
export interface PortableSide {
  ref: {source: Source; source_record_id: string};
  status: "available" | "unavailable";
  dataset: DatasetDetail | null;
  profile: {
    status: ProfileStatus;
    selected_file_id: string | null;
    files: Pick<ProfileFile, "file_id" | "file_name" | "file_format" | "status">[];
    report: ProfileFile | null;
    loader: LoadRecipe | null;
  };
}
export interface PortableExport {
  schema_version: 1;
  kind: "dataset" | "comparison";
  records: PortableSide[];
}
export async function requestPortable(params: URLSearchParams): Promise<
  {ok: true; data: PortableExport} | {ok: false; status: number}
> {
  try {
    const response = await request(`/v1/portability?${params}`);
    if (!response.ok) return {ok: false, status: response.status >= 400 ? response.status : 503};
    return {ok: true, data: await response.json()};
  } catch {
    return {ok: false, status: 503};
  }
}

export async function getPortable(params: URLSearchParams): Promise<PortableExport | null> {
  const response = await requestPortable(params);
  return response.ok ? response.data : null;
}
