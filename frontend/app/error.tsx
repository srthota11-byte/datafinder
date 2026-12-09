"use client";

import Link from "next/link";

export default function ErrorPage() {
  return <main id="main" className="frame state" role="alert"><h1>Catalog temporarily unavailable</h1>
    <p>Try again in a moment.</p><div className="flex gap-5">
      <button className="secondary" onClick={() => window.location.reload()}>Retry</button><Link href="/">Clear search</Link>
    </div></main>;
}
