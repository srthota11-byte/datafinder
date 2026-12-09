import Link from "next/link";

export function CatalogUnavailable({retryHref, clearSearch = false}: {retryHref: string; clearSearch?: boolean}) {
  return <div className="state" role="alert">
    <h2>Catalog temporarily unavailable</h2>
    <p>Try again in a moment.</p>
    <div className="record-actions">
      {/* A document request retries the backend even when the URL has not changed. */}
      <a href={retryHref} className="secondary">Retry</a>
      {clearSearch ? <Link href="/">Clear search</Link> : <Link href="/collections">Open collections</Link>}
    </div>
  </div>;
}
