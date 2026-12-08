"use client";

import { useId, useState } from "react";
import type { LoadRecipe } from "./catalog";

export function LoaderCard({loader}: {loader: LoadRecipe | null}) {
  const [status, setStatus] = useState("");
  const codeId = useId();
  if (!loader) return <p className="profile-meta">A verified loading snippet is unavailable for this selection.</p>;
  const code = loader.python;
  return <details className="loader-card">
    <summary>Python loading snippet</summary>
    <p>Obtain the named file from the <a href={loader.source_landing}>version landing page</a>. The local loader verifies the saved file before reading it.</p>
    <p className="profile-meta">{loader.attribution} · <a href={loader.license_url}>{loader.license_id}</a></p>
    <button className="secondary" type="button" onClick={async () => {
      try {
        await navigator.clipboard.writeText(code);
        setStatus("Loading snippet copied.");
      } catch {
        setStatus("Clipboard unavailable. Select and copy the snippet below.");
      }
    }}>Copy Python snippet</button>
    <span role="status" className="action-message">{status}</span>
    <label className="sr-only" htmlFor={codeId}>Python code</label>
    <textarea id={codeId} className="figures loader-code" value={code} rows={9}
      readOnly spellCheck={false} onFocus={(event) => event.currentTarget.select()} />
  </details>;
}
