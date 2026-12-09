"use client";

import { useId, useState, type ReactNode } from "react";
import { ExportLink } from "../portability-view";
import type { Selection } from "../workspace";

export function ComparisonToolbar({selection, leftFile, rightFile, children}: {
  selection: Selection;
  leftFile: string;
  rightFile: string;
  children: ReactNode;
}) {
  const statusId = useId();
  const [changed, setChanged] = useState(false);
  const [applying, setApplying] = useState(false);
  const blocked = changed || applying;

  return <div className="comparison-toolbar">
    <form action="/compare" className="workspace-form" onChange={(event) => {
      const values = new FormData(event.currentTarget);
      setChanged((values.get("left_file") ?? "") !== leftFile
        || (values.get("right_file") ?? "") !== rightFile);
    }} onSubmit={() => setApplying(true)}>
      <input type="hidden" name="left" value={selection.left} />
      <input type="hidden" name="right" value={selection.right} />
      {children}
      <button type="submit" className="secondary">Apply file choices</button>
    </form>
    {blocked
      ? <button type="button" className="primary" disabled aria-describedby={statusId}>Export JSON</button>
      : <ExportLink selection={selection} />}
    <p id={statusId} role="status" className={blocked ? "comparison-export-status action-message" : "sr-only"}>
      {applying ? "Updating the comparison…" : changed ? "Apply file choices before exporting." : ""}
    </p>
  </div>;
}
