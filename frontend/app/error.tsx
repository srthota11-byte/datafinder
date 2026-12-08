"use client";

import Link from "next/link";

export default function ErrorPage({reset}: {reset: () => void}) {
  return <main id="main" className="frame state" role="alert"><h1>Catalog unavailable</h1>
    <p>Check that the local API is running.</p><div className="flex gap-5">
      <button className="secondary" onClick={reset}>Try again</button><Link href="/">Back to the catalog</Link>
    </div></main>;
}
