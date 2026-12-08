"use client";

import Link from "next/link";
import { useMemo, useState, useSyncExternalStore } from "react";
import {
  comparisonHref, INITIAL_JSON, readWorkspace, refKey, type SavedRecord, type Workspace, WORKSPACE_KEY,
} from "./workspace";

let inMemory = INITIAL_JSON;
let memoryOnly = false;
const EVENT = "datafinder-workspace";

function snapshot() {
  if (memoryOnly) return inMemory;
  try {
    return window.localStorage.getItem(WORKSPACE_KEY) ?? inMemory;
  } catch {
    return inMemory;
  }
}

function listen(callback: () => void) {
  const onStorage = (event: StorageEvent) => {
    if (event.key === WORKSPACE_KEY || event.key === null) {
      inMemory = event.newValue ?? INITIAL_JSON;
      callback();
    }
  };
  window.addEventListener(EVENT, callback);
  window.addEventListener("storage", onStorage);
  return () => {
    window.removeEventListener(EVENT, callback);
    window.removeEventListener("storage", onStorage);
  };
}

export function useWorkspace() {
  const data = useSyncExternalStore(listen, snapshot, () => INITIAL_JSON);
  return useMemo(() => readWorkspace(data), [data]);
}

export function editWorkspace(apply: (state: Workspace) => Workspace) {
  const updated = apply(readWorkspace(snapshot()));
  inMemory = JSON.stringify(updated);
  let saved = true;
  try {
    window.localStorage.setItem(WORKSPACE_KEY, inMemory);
    memoryOnly = false;
  } catch {
    memoryOnly = true;
    saved = false;
  }
  window.dispatchEvent(new Event(EVENT));
  return saved;
}

export function WorkspaceNav() {
  const {compare} = useWorkspace();
  const href = comparisonHref(compare);
  return <div className="workspace-nav">
    <Link href="/collections">Collections</Link>
    {href ? <Link href={href}>Compare selected datasets</Link> : <span className="selection-count">Compare {compare.length}/2</span>}
  </div>;
}

export function RecordActions({record}: {record: SavedRecord}) {
  const state = useWorkspace();
  const [message, setMessage] = useState("");
  const current = state.collections.find((item) => item.id === state.active) ?? state.collections[0];
  const key = refKey(record);
  const saved = current.records.some((item) => refKey(item) === key);
  const compared = state.compare.some((item) => refKey(item) === key);

  function toggleSave() {
    if (!saved && current.records.length >= 250) {
      setMessage("This collection has reached 250 datasets.");
      return;
    }
    const persisted = editWorkspace((previous) => ({
      ...previous,
      collections: previous.collections.map((item) => item.id === current.id ? {
        ...item, records: saved ? item.records.filter((r) => refKey(r) !== key) : [...item.records, record],
      } : item),
    }));
    setMessage(persisted ? (saved ? "Removed from collection." : `Saved to ${current.name}.`) : "Storage is unavailable. This change may be temporary.");
  }

  function toggleCompare() {
    if (!compared && state.compare.length >= 2) {
      setMessage("Remove a selected dataset before adding another.");
      return;
    }
    const persisted = editWorkspace((previous) => ({
      ...previous,
      compare: compared ? previous.compare.filter((item) => refKey(item) !== key) : [...previous.compare, record],
    }));
    setMessage(persisted ? (compared ? "Removed from comparison." : "Added to comparison.") : "Storage is unavailable. This change may be temporary.");
  }

  return <div className="record-actions">
    <button type="button" className="secondary" aria-pressed={saved}
      aria-label={saved ? "Remove from collection" : "Save to collection"} title={current.name} onClick={toggleSave}>{saved ? "Saved" : "Save"}</button>
    <button type="button" className="secondary" aria-pressed={compared}
      aria-label={compared ? "Remove from comparison" : "Add to comparison"} onClick={toggleCompare}>{compared ? "Selected" : "Compare"}</button>
    <span className={message.startsWith("Remove a") || message.startsWith("Storage") || message.startsWith("This collection") ? "action-message" : "sr-only"}
      role="status">{message}</span>
  </div>;
}
