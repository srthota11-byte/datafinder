# Five-source local catalog expansion

December 12, 2026 · Cost $0 · [Local preview](http://127.0.0.1:3488)

Restored the product backup `.local/phase3b-copy-for-4a.dump` to the disposable database `datafinder_catalog_expansion` and migrated it through revision `0006`. The live catalog started at **1,022 records** (711 Zenodo and 311 Figshare). It now contains **2,022 searchable records**, including **1,000 unique additions**. The original 1,022 current records match the sealed 1,021-record manifest plus the one product-only record, with product fingerprint `ac9103533675f96009a6af26377140cc194dd34a557c2bbedf388f03b722a7b6`. The frozen evaluator verified all ten original files before the code changes and after the run. The frozen corpus fingerprint remains `c0ec8e74364005617222e06d53040c487283b84e3f665e89af933de433f71536`.

| Source | Net new | Journaled HTTP attempts | Skips, overlap, or refresh |
| --- | ---: | ---: | --- |
| Dryad | 250 | 18 | 8 unrecognized identifiers |
| OpenML | 250 | 72 | 25 unsupported or unknown tabular format, 4 uncertain title matches, 8 outside the enrichment roster, 53 accepted refresh observations |
| World Bank Indicators | 200 | 29 | 389 outside World Development Indicators, 28 already admitted in an earlier topic pass, 2 invalid codes |
| NASA Earthdata CMR | 150 | 23 | 4 rejected requests used an unsupported sort key. The corrected run used `short_name`. |
| GBIF | 150 | 10 | 71 without an eligible license declaration, 5 exact DOI overlaps, 6 uncertain title matches |
| **Total** | **1,000** | **152** | **5 exact DOI overlaps and 10 uncertain title matches held for review** |

The request counts are for the checkpointed ingest and enrichment CLI, including errors, retries, and the five Dryad API detail audits. Documentation requests, transport probes, and landing-page audit requests were separate. Rows after the last accepted item on the quota page were outside the selection. The local reconciliation JSON has run-level counts, stop reasons and overlap evidence with both identities and the candidate source URL. The report checks record and concept DOI collisions and confirms zero new file profiles.

## Pilot and coverage

The Dryad pilot committed 15 datasets on page one, stopped at the checkpoint, then fetched page two to reach 25. The resumed scope has two listing and five detail requests, 25 distinct accepted IDs, and no duplicate revisions. The audited IDs were 93, 94, 95, 108 and 109. All five API details matched the corresponding listing on title, DOI, version, URL, access evidence, and dataset license. On the actual public pages, all five returned HTTP 200 and matched the visible title, DOI, and CC0 declaration. Subsequent searches used ecology, agriculture, and environmental terms.

OpenML includes tabular classification, regression, and time-series records. Coverage is strongest in classification. Two existing records matched the provider's `time_series` tag and two matched the `regression` tag in the bounded enrichment runs. Detail evidence was fetched for a subset. Other dataset licenses remain unknown. World Bank has economy, energy, health, education, and demographic indicators. Education and demographic coverage is shallow, with two Education-tagged indicators and two population or demographic-series codes. For NASA, the 150-record sample comes from NASA GES DISC. Its published metadata includes 123 Atmosphere, 62 Land Surface, and 60 Oceans tags, with overlapping topics and climate-related collections. GBIF selected records across publisher countries US, BR, AU, and ZA.

## Source rules and lifecycle

All provider requests use HTTPS metadata endpoints, bounded pages and attempts, response size limits, and retry handling for transient failures including 429 and `Retry-After`. Dryad requests were spaced by 2.2 seconds, below its published anonymous limit of 30/minute. The other providers use a conservative 1.1-second interval. Their documentation does not guarantee a stable anonymous rate for these requests. The operator must treat timeout, denial, malformed responses, and long cooldowns as stop conditions. Each scope persists the page and cumulative request budget, and different configurations require a new scope.

| Source | Admission and rights evidence | Update and withdrawal evidence |
| --- | --- | --- |
| Dryad | Published, public, dataset DOI and explicit CC0 declaration. Search and list metadata are anonymous. [API and anonymous limits](https://datadryad.org/api/v2/docs/) · [Terms](https://datadryad.org/terms) | Dataset ID, `versionNumber`, `lastModificationDate` and the versions endpoint expose revisions. Confirm curation or visibility changes against record detail. |
| OpenML | Active public tabular list. Details add the provider's license label, attribution, and citation when present. OpenML terms allow attributed reuse of its metadata. The dataset's own terms are separate. [API and access](https://docs.openml.org/intro/) · [API contract](https://github.com/openml/OpenML/blob/develop/openapi/swagger.json) · [Terms](https://www.openml.org/terms) | Record IDs and versions plus detail processing time. Check authoritative inactive or deactivated status. A new version with a different dataset ID is a potential overlap. |
| World Bank | Source 2 only. Retain factual indicator name, code, topics and attribution under its API terms, and withhold descriptive prose for third-party origins. No series values. [Indicators API](https://datahelpdesk.worldbank.org/knowledgebase/articles/889392) · [Terms](https://data.worldbank.org/summary-terms-of-use) | Keep the source ID and indicator code and compare current source-scoped metadata hashes. No reliable indicator deletion feed was verified. A missing listing cannot establish withdrawal. |
| NASA | Collection-level UMM metadata, NASA archive allowlist and NASA-specific use guidance in the collection's constraints. Collection concepts link to the Earthdata search landing page. No granules. [CMR search and limits](https://cmr.earthdata.nasa.gov/search/site/docs/search/api.html) · [NASA policy and citation guidance](https://www.earthdata.nasa.gov/engage/open-data-services-software-policies/data-use-guidance) · [NASA technical note on open data and licensing](https://wiki.earthdata.nasa.gov/download/attachments/378738424/ESDS-RFC-057v1_OFAIR-Guide.pdf?api=v2&modificationDate=1764095753357&version=1) | Concept ID, `revision-id`, `revision-date` and explicit deleted revisions. Confirm a deletion against CMR revision history or the provider. |
| GBIF | Registry dataset title, key, publisher, citation, and factual metadata only. Require publisher-declared CC0 or CC BY 4.0. Exclude occurrence data, third-party descriptions, and NC or unknown licenses. [Registry API](https://techdocs.gbif.org/en/openapi/v1/registry-principal-methods) · [Rate limits](https://techdocs.gbif.org/en/openapi/) · [Terms](https://www.gbif.org/terms) | Registry dataset UUID, modification time, and the explicit logical-deletion state. Verify through dataset detail. |

The importer preserves revision history for the same identity and retains the original source links. Exact record and concept DOI matches hold the candidate and retain its link in the overlap ledger. Exact normalized-title matches without an exact shared DOI are held separately. Broader fuzzy matching and production withdrawal automation were outside this run. A source missing from a page never deletes an existing record. Public record visibility, dataset license, and file license remain separate. Consequently, strict file-license filtering excludes these additions and explicitly including unknown license can return them.

## Commands and evidence

From the repository root, use the local socket of the disposable restore.

```sh
export DATAFINDER_DATABASE_URL="postgresql+psycopg://datafinder@/datafinder_catalog_expansion?host=$PWD/.local/catalog-expansion&port=55457"
uv run --offline --no-sync alembic upgrade head
uv run --offline --no-sync python -m datafinder.evaluation --verify-only
uv run --offline --no-sync python -m scripts.catalog_expansion_report
```

The importer is available through `python -m datafinder expand`. Rerun a paused scope with the same options and remove the deliberate pause flag. The two commands below reproduce the pilot sequence.

```sh
uv run --offline --no-sync python -m datafinder expand dryad --live --scope pilot \
  --target 25 --pages 2 --page-size 15 --audit-count 5 --pause-after-page 1
uv run --offline --no-sync python -m datafinder expand dryad --live --scope pilot \
  --target 25 --pages 2 --page-size 15 --audit-count 5
```

Local runs and the 100-record candidate CSV are in the ignored `.local/catalog-expansion/` directory. The CSV contains 20 records per source, source URLs, citation or attribution, metadata reuse links, dataset-license evidence, and separate unknown file-license and access fields. The CSV is a review artifact, awaiting approval before publication.

### Start the local preview

Run the API and frontend in separate shells. The database socket must already be listening.

```sh
export DATAFINDER_DATABASE_URL="postgresql+psycopg://datafinder@/datafinder_catalog_expansion?host=$PWD/.local/catalog-expansion&port=55457"
uv run --offline --no-sync uvicorn datafinder.api:app --host 127.0.0.1 --port 8988
```

```sh
DATAFINDER_API_ORIGIN=http://127.0.0.1:8988 npm --prefix frontend run start -- --hostname 127.0.0.1 --port 3488
```

### Verification commands

```sh
DATAFINDER_TEST_DATABASE_URL="postgresql+psycopg://datafinder@/datafinder_catalog_expansion_test?host=$PWD/.local/catalog-expansion&port=55457" \
  uv run --offline --no-sync python -m pytest -q
npm --prefix frontend run lint
npm --prefix frontend run typecheck
DATAFINDER_API_ORIGIN=http://127.0.0.1:8988 NEXT_TELEMETRY_DISABLED=1 npm --prefix frontend run build
DATAFINDER_EXTERNAL_WEB=1 DATAFINDER_CHROME_CHANNEL=chrome DATAFINDER_WEB_PORT=3488 DATAFINDER_EXPANSION_SMOKE=1 \
  npm --prefix frontend run test:browser -- catalog-expansion.spec.ts --output ../.local/catalog-expansion/browser-real
DATAFINDER_API_ORIGIN=http://127.0.0.1:8989 DATAFINDER_CHROME_CHANNEL=chrome DATAFINDER_WEB_PORT=3489 \
  DATAFINDER_PROFILE_SMOKE=1 DATAFINDER_WORKSPACE_SMOKE=1 DATAFINDER_EXPERIMENTAL_SMOKE=1 DATAFINDER_STATS_SMOKE=1 \
  npm --prefix frontend run test:browser -- catalog.spec.ts --output ../.local/catalog-expansion/browser-fixture
```

Backend tests cover interruption, duplicate IDs, exact DOI overlap, uncertain overlap, revision append, and strict versus include-unknown licensing. The real-catalog browser checks find all five sources through the filtered UI and open their original-repository links. They also compare a World Bank indicator with a GBIF dataset and download JSON for both metadata-only records. The fixture suite exercises legacy controls and file-profile behavior separately. The product snapshot on the Benchmarks page is the earlier 1,022-record benchmark snapshot.

Final results were 96 backend tests passed, all three frontend checks passed, six real-catalog Playwright tests passed, and six fixture Playwright tests passed. The fixture run skipped the one test requiring the separate reviewed demo database.
