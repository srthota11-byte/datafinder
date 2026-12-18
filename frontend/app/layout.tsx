import type { Metadata } from "next";
import Link from "next/link";
import "./globals.css";
import { WorkspaceNav } from "./workspace-client";

export const metadata: Metadata = {
  title: "DataFinder · Public dataset catalog",
  description: "Search public dataset metadata from Zenodo and Figshare.",
};

export default function RootLayout({children}: Readonly<{children: React.ReactNode}>) {
  return (
    <html lang="en">
      <body>
        <a className="skip-link" href="#main">Skip to content</a>
        <header className="masthead">
          <div className="frame flex items-center justify-between gap-5">
            <Link href="/" className="wordmark"><span className="wordmark-symbol" aria-hidden="true" />DataFinder</Link>
            <nav className="main-nav" aria-label="Main"><Link href="/">Dataset catalog</Link><WorkspaceNav /><Link href="/benchmarks">Benchmarks</Link></nav>
          </div>
        </header>
        {children}
        <footer className="frame site-foot">Public research metadata with links to the original sources</footer>
      </body>
    </html>
  );
}
