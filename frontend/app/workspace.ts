export type Provider = "zenodo" | "figshare";
export type RecordRef = { source: Provider; source_record_id: string };
export type SavedRecord = RecordRef & { title: string };
export type Collection = { id: string; name: string; records: SavedRecord[] };
export type Workspace = { version: 1; active: string; collections: Collection[]; compare: SavedRecord[] };

export const WORKSPACE_KEY = "datafinder-workspace-v1";
export const INITIAL: Workspace = {
  version: 1, active: "saved", collections: [{ id: "saved", name: "Saved datasets", records: [] }], compare: [],
};
export const INITIAL_JSON = JSON.stringify(INITIAL);

export function refKey(ref: RecordRef) {
  return `${ref.source}:${ref.source_record_id}`;
}

export function parseRef(key: string) {
  const match = /^(zenodo|figshare):([1-9][0-9]{0,19})$/.exec(key);
  return match && { source: match[1] as Provider, source_record_id: match[2] };
}

function isObject(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

function cleanRecords(value: unknown, maximum: number): SavedRecord[] {
  if (!Array.isArray(value)) return [];
  const byId = new Map<string, SavedRecord>();
  for (const entry of value.slice(0, 300)) {
    if (!isObject(entry) || typeof entry.source !== "string" || typeof entry.source_record_id !== "string") continue;
    const ref = parseRef(`${entry.source}:${entry.source_record_id}`);
    if (!ref || byId.has(refKey(ref))) continue;
    const title = typeof entry.title === "string" ? entry.title.trim().slice(0, 240) : "";
    byId.set(refKey(ref), { ...ref, title: title || refKey(ref) });
    if (byId.size === maximum) break;
  }
  return [...byId.values()];
}

export function readWorkspace(serialized: string): Workspace {
  try {
    const decoded: unknown = JSON.parse(serialized);
    if (!isObject(decoded) || decoded.version !== 1) return INITIAL;
    const collections: Collection[] = [];
    const ids = new Set<string>();
    if (Array.isArray(decoded.collections)) {
      for (const value of decoded.collections.slice(0, 20)) {
        if (!isObject(value) || typeof value.id !== "string" || typeof value.name !== "string"
          || !/^[a-z0-9-]{1,60}$/.test(value.id) || ids.has(value.id) || !value.name.trim()) continue;
        ids.add(value.id);
        collections.push({ id: value.id, name: value.name.trim().slice(0, 50), records: cleanRecords(value.records, 250) });
      }
    }
    if (collections.length === 0) collections.push(INITIAL.collections[0]);
    const active = collections.some((collection) => collection.id === decoded.active) ? String(decoded.active) : collections[0].id;
    return { version: 1, active, collections, compare: cleanRecords(decoded.compare, 2) };
  } catch {
    return INITIAL;
  }
}

export type Selection = { left: string; right?: string; left_file?: string; right_file?: string };

export function selectionFrom(input: URLSearchParams, requirePair = false): Selection | null {
  const keys = ["left", "right", "left_file", "right_file"] as const;
  if (keys.some((key) => input.getAll(key).length > 1)) return null;
  const [left, right, left_file, right_file] = keys.map((key) => input.get(key) || undefined);
  if (!left || !parseRef(left) || (requirePair && !right) || (right && (!parseRef(right) || left === right)) || (!right && right_file)) return null;
  if ([left_file, right_file].some((file) => file && !/^[a-zA-Z0-9-]{1,64}$/.test(file))) return null;
  return { left, right, left_file, right_file };
}

export function selectionParams(selection: Selection) {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(selection)) {
    if (value) params.set(key, value);
  }
  return params;
}

export function comparisonHref(records: RecordRef[]) {
  if (records.length !== 2 || refKey(records[0]) === refKey(records[1])) return null;
  return `/compare?${selectionParams({ left: refKey(records[0]), right: refKey(records[1]) })}`;
}
