"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";
import { editWorkspace, RecordActions, useWorkspace } from "../workspace-client";
import { comparisonHref, refKey } from "../workspace";

export default function CollectionsPage() {
  const state = useWorkspace();
  const [name, setName] = useState("");
  const [message, setMessage] = useState("");
  const active = state.collections.find((item) => item.id === state.active) ?? state.collections[0];
  const comparison = comparisonHref(state.compare);

  function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmed = name.trim();
    if (!trimmed) {
      setMessage("Enter a collection name.");
      return;
    }
    if (state.collections.some((item) => item.name.toLowerCase() === trimmed.toLowerCase())) {
      setMessage("A collection already uses that name.");
      return;
    }
    if (state.collections.length >= 20) {
      setMessage("This browser has reached 20 collections.");
      return;
    }
    const id = crypto.randomUUID();
    const persisted = editWorkspace((previous) => ({
      ...previous, active: id, collections: [...previous.collections, {id, name: trimmed, records: []}],
    }));
    setName("");
    setMessage(persisted ? `Created ${trimmed}.` : "Storage is unavailable. This collection may be temporary.");
  }

  return <main id="main" className="frame detail workspace-page">
    <Link href="/" className="back">← Back to search</Link>
    <header className="detail-head">
      <h1>Saved collections</h1>
      <p>Collections and comparison selections stay in this browser.</p>
    </header>
    <div className="detail-grid">
      <section className="sheet read-panel" aria-labelledby="collection-heading">
        <h2 id="collection-heading" className="sr-only">Collection controls</h2>
        <form className="workspace-form" onSubmit={create}>
          <label className="field">New collection name
            <input value={name} onChange={(event) => setName(event.target.value)} maxLength={50} required />
          </label>
          <button className="primary" type="submit">Create collection</button>
        </form>
        <p role="status">{message}</p>
        <label className="field">Active collection
          <select value={active.id} onChange={(event) => {
            const id = event.target.value;
            editWorkspace((previous) => ({ ...previous, active: id }));
          }}>
            {state.collections.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
          </select>
        </label>
        <h2 className="collection-name">{active.name}</h2>
        {active.records.length ? <ul className="records">
          {active.records.map((record) => <li className="record" key={refKey(record)}>
            <div className="record-meta">{refKey(record)}</div>
            <h3><Link href={`/datasets/${record.source}/${record.source_record_id}`}>{record.title}</Link></h3>
            <RecordActions record={record} />
          </li>)}
        </ul> : <p>No records saved in this collection. <Link href="/">Find datasets</Link></p>}
      </section>
      <aside className="sheet read-panel" aria-labelledby="selected-heading">
        <h2 id="selected-heading">Comparison selection</h2>
        {state.compare.length ? <ul>
          {state.compare.map((record) => <li key={refKey(record)} className="selection-item">
            <Link href={`/datasets/${record.source}/${record.source_record_id}`}>{record.title}</Link>
            <button className="secondary" type="button" aria-label={`Remove ${record.title} from comparison`}
              onClick={() => editWorkspace((previous) => ({...previous, compare: previous.compare.filter((item) => refKey(item) !== refKey(record))}))}>
              Remove
            </button>
          </li>)}
        </ul> : <p>Select two datasets to compare.</p>}
        {comparison && <Link className="primary" href={comparison}>Open comparison</Link>}
      </aside>
    </div>
  </main>;
}
