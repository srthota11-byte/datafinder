import Link from "next/link";

export default function NotFound() {
  return <main id="main" className="frame state"><h1>Dataset unavailable</h1><p>This record is missing from the local catalog.</p><Link href="/">Back to the catalog</Link></main>;
}
