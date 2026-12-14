# Broad source expansion

The December 13, 2026 local review added **150 metadata-only records from six upstream sources** to a disposable copy of the 2,022-record catalog. The expanded catalog has **2,172 searchable records**. All 150 current revision hashes match the local review manifest. The original 2,022 record IDs and revision hashes match the source database. The copy retains six completed file-profile summaries. Discovery and verification used public metadata APIs and signed-out Chrome at $0.

## Source screen

The initial screen checked five records per repository in the order below. Follow-up samples tested an official alternate route for Eurostat and confirmed what ScienceBase’s documented release filter returns. A successful browser response qualified only when a readable page showed the expected identity. Adapter selection also required a clear reuse basis and distinct upstream provenance.

| Repository | Initial links passed | Admitted | Review outcome |
| --- | ---: | ---: | --- |
| UCI Machine Learning Repository | 5/5 | 25 | UCI ID, title, and exact repository path matched. Discovery used DataCite’s CC0 DOI metadata. [UCI API client](https://github.com/uci-ml-repo/ucimlrepo), [DataCite reuse](https://support.datacite.org/docs/harvesting-datacite-doi-metadata) |
| Harvard Dataverse | 4/5 | 19 | Findable Harvard DOI records with exact Dataverse landing pages. The screen held one HTTP 202. Scaled review stopped after repeated HTTP 403 responses and filled the remaining quota from other qualified sources. [Dataverse Search API](https://guides.dataverse.org/en/latest/api/search.html), [DataCite reuse](https://support.datacite.org/docs/harvesting-datacite-doi-metadata) |
| Eurostat | 0/5 | 0 | The initial and alternate product routes displayed “Page Not Found” despite HTTP 200. Eurostat permits reuse with attribution, but these links failed the browser check. [Eurostat reuse terms](https://ec.europa.eu/eurostat/help/copyright-notice) |
| CERN Open Data | 5/5 | 25 | CERN dataset IDs and titles matched. Dataset and metadata CC0 come from CERN’s terms. [CERN portal](https://opendata.cern.ch/docs/about), [CERN terms](https://opendata.cern.ch/docs/terms-of-use) |
| USGS ScienceBase | 5/5 item pages | 0 | General results mixed titles of reports, other agency records, and datasets. The documented USGS Data Release filter produced four exact release pages and one unresolved link for a future batch. Reuse is limited to USGS-authored information and would require checking authorship of individual records. [Release discovery](https://www.sciencebase.gov/datarelease/summary/about), [USGS rights](https://www.usgs.gov/faqs/are-usgs-reportspublications-copyrighted) |
| U.S. Census Bureau | 5/5 | 28 | Aggregate public API products matched the versioned API paths and human-readable metadata pages. Citation retains agency, title, vintage, and the published catalog ID. [Discovery API](https://www.census.gov/data/developers/updates/new-discovery-tool.html), [Public-use and citation statement](https://www.census.gov/about/policies/citation.html) |
| NOAA NCEI | 4/5 | 0 | One landing URL remained unreachable after a retry. Retained as a reserve source pending a separate item-level authorship and rights review. [Search API](https://www.ncei.noaa.gov/support/access-search-service-api-user-documentation), [Metadata guidance](https://www.ncei.noaa.gov/resources/metadata/usage) |
| PANGAEA | 5/5 | 26 | PANGAEA DOI, exact title, and repository landing matched. DataCite metadata was used under CC0. [PANGAEA reuse](https://wiki.pangaea.de/wiki/Data_Access_and_Reuse), [DataCite reuse](https://support.datacite.org/docs/harvesting-datacite-doi-metadata) |
| HydroShare | 5/5 | 27 | A findable resource DOI matched the HydroShare resource ID and exact title. DataCite metadata was used under CC0. [HydroShare terms](https://www.hydroshare.org/terms/), [DataCite reuse](https://support.datacite.org/docs/harvesting-datacite-doi-metadata) |
| Data.gov | 5/5 catalog pages | 0 | The five examples came from the U.S. Department of Education. A mirrored catalog page alone did not establish a distinct eligible upstream record or publisher-specific reuse. [Catalog API and provenance fields](https://resources.data.gov/catalog-api/) |

## Reconciliation

| Admitted source | Added | Discovery attempts |
| --- | ---: | ---: |
| UCI Machine Learning Repository | 25 | 26 |
| Harvard Dataverse | 19 | 10 |
| CERN Open Data | 25 | 20 |
| U.S. Census Bureau | 28 | 4 |
| PANGAEA | 26 | 10 |
| HydroShare | 27 | 5 |
| **Total** | **150** | **75** |

Discovery recorded **43 repeated source IDs**, **25 normalized-title overlaps** held for review, **50 Census items outside the public aggregate scope**, and **5 items with repository or identity mismatches**. These are listing-row decisions and can include repeated appearances across topics. No distinct proposed addition collided with an existing normalized DOI. One deliberate exact-DOI collision was rejected in the backend test.

The final batch review staged **244 proposals**. Of those, **150** passed and were imported, **49** were verified reserves beyond the source allocation, **32** failed a landing check, and **13** Harvard reserves were held when review stopped. The 32 failures were 28 HTTP 403 responses, one HTTP 202, and three exact-title or landing-path mismatches. The local manifest preserves the date, redirect chain, visible identity, citation, reuse basis, disposition, and approved revision hash. All admitted records have unknown file access and file license. Dataset-level declarations are shown where documented separately.

The 75 journaled discovery requests include 27 repeated requests after a serialization failure in an early operator run. CERN had ten oversized responses across those calls. Six additional import replays made zero requests. The screen and discovery probes made 16 additional metadata HTTP requests outside the journal. Browser counts are top-level navigations and retries, excluding redirects and ordinary page assets.

## Local operation

Discovery uses the ingestion journal, a 24-attempt ceiling per scope, a shared DataCite cooldown, 1.2-second pacing, response size limits and the existing retry policy. The unauthenticated DataCite limit is 500 requests per five minutes per IP. The Census discovery catalog and CERN listing used for this batch were public without a key. [DataCite request limits](https://support.datacite.org/docs/rate-limit), [Census discovery service](https://www.census.gov/data/developers/updates/new-discovery-tool.html)

From the worktree root, set `DATAFINDER_DATABASE_URL` to a disposable local PostgreSQL copy named `datafinder_catalog_broad`. The approved manifests are operator files under `.local/`. Review by exact signed-out identity before passing any discovery row to the import command.

```sh
.venv/bin/python -m datafinder discover uci --scope broad-discover-uci-wide --output .local/broad/uci-wide-discovery.json
.venv/bin/python -m datafinder expand uci --scope broad-review-uci --live --target 25 --pages 3 --page-size 10 --request-cap 1 --review-manifest .local/broad/uci-approved.json --output .local/broad/uci-import.json
.venv/bin/python -m uvicorn datafinder.api:create_app --factory --host 127.0.0.1 --port 8994
DATAFINDER_API_ORIGIN=http://127.0.0.1:8994 npm --prefix frontend run start -- --hostname 127.0.0.1 --port 3494
```

Use `--pause-after-page 1` to rehearse interruption. A resume requires the same manifest bytes and run options. A new manifest for existing records uses a separate scope with `--refresh`. DataCite-backed sources use the Findable record, DOI, declared version when present, and provider landing when reviewing changes. CERN uses the same numeric record ID, DOI, and updated metadata. Census releases use the vintage and exact API path. A record missing from one listing, a timeout, or a sign-in page goes to review. Withdrawal requires explicit provider evidence, such as a deaccession, an official tombstone, or a confirmed superseding notice. [DataCite API states](https://support.datacite.org/docs/rest-api), [Dataverse dataset deaccession](https://guides.dataverse.org/en/latest/user/dataset-management.html#deaccession-a-dataset)

## Verification

The actual expanded copy passed search and detail checks for every admitted source, strict and include-unknown file-license filters, and a downloaded schema v1 comparison between a new Census record and a profiled Zenodo record at 390 px. The UCI import committed ten records, paused, and resumed to 25. A same-scope rerun for every source reproduced the same outcomes and hashes. A focused backend test covers manifest changes during pause, exact DOI duplicates, wrong landing rejection, revision updates, and comparison exports.

The original benchmark files passed their ten SHA-256 checks with fingerprint `c0ec8e74364005617222e06d53040c487283b84e3f665e89af933de433f71536`, 20 queries, and 184 candidates. This check did not regenerate rankings or add judgments.

Run the backend suite with `DATAFINDER_TEST_DATABASE_URL` set to a disposable database ending in `_test`. The browser runs used the expanded copy, a deterministic fixture database, and the separate four-record demo. Commands and logs are listed in the local review report. Docker was unavailable for Compose. The release candidate is for local review.
