# DataFinder Phase 3A report

December 6, 2026. Phase 3A ran locally at $0 on Apple M4 ARM64, macOS
26.6.2, Python 3.12.14, PostgreSQL 17.12 and PyArrow 26.0.1. The original
catalog databases remained at revisions 0001, 0002 and 0003. Migration
`0004` passed on a fresh database and a disposable copy of Phase 2B.
All 1,021 original source IDs, ordinals and content hashes matched the
copy. The frozen Phase 2B manifest, benchmark, both blind CSVs and private
annotation provenance checksums matched their pre-change values.

| Gate | Result |
| --- | --- |
| Revision-specific license handling | Pass for all four rankers. Raw declarations and audit history are retained. |
| Authorized real CSV | Pass for one Zenodo file. Its measured profile appears on the dataset detail. |
| Authorized real Parquet and two-source target | Partial. The shortlist supplied no approved Parquet file. Figshare acquisition remained gated. The six-profile, two-source target is pending. |
| Bounded parser and native isolation | Pass on the tested native macOS runtime. Synthetic CSV and Parquet covered full and prefix scans. OS egress isolation is a release gate on other runtimes until verified there. |
| Database, offline and browser verification | Native checks passed. Docker was unavailable and hosted CI was unrun. |

## License evidence before and after

The checked rows are the exact current revisions with Phase 2B mismatch
evidence. This table reports strict and include-unknown CC0 result counts per
record for each of substring, FTS, semantic and hybrid in exact-ID mode.
Separate fixture tests exercised ordinary text retrieval through each
ranker, including filter eligibility ahead of semantic candidate limits.

| Zenodo record | Source label | Current evidence status | Strict / include unknown before | Strict / include unknown after |
| --- | --- | --- | ---: | ---: |
| 19942932 | `cc0-1.0` | Unresolved | 1 / 1 | 0 / 1 |
| 6369248 | `cc0-1.0` | Unresolved | 1 / 1 | 0 / 1 |
| 5539719 | `cc0-1.0` | Unresolved | 1 / 1 | 0 / 1 |
| 20134005 | Restricted Access – High-Resolution Visual Data | Non-comparable | 0 / 1 | 0 / 1 |

The fresh REST responses returned `cc-zero` for the first three records.
These labels can denote the same standard. The two observed declarations
were still record-scoped and did not resolve the historical comparison for
a particular file. On the fourth record the OAI text described restrictions,
while REST supplied restricted access and no license label. That comparison
is non-comparable. No confirmed contradiction was asserted for the four.
The copy retains each original mismatch and the sanitized fresh REST
observation on its revision. Include-unknown marks the license criterion
and clears the affirmative mapped license while retaining the source label.
Retired audit evidence does not affect a new revision.

[Before counts](../.local/phase3a-license-before.json) ·
[After counts](../.local/phase3a-license-after.json) ·
[API contract](CATALOG-API.md)

## Approved file audit

On December 6, 2026, the operator manifest approved
`zenodo-8341366-soil-moisture-csv` only. The public v1 record identifies
`soilMoistureCPC_data.csv` as mean integrated satellite soil moisture
and precipitation observations, independent of the event's separate
impact and archive files. REST confirmed the exact file UUID, 1,690 bytes,
open access and CC BY 4.0. REST did not specify a file type, so the
documented filename supplies the CSV type. CC BY 4.0 permits copying and
adaptation with attribution. The file-byte acquisition succeeded without
authentication. Attribution is to Danilo Couto de Souza and coauthors,
*Baixada Santista 2020 event analysis*, version v1, DOI
`10.5281/zenodo.8341366`. DataFinder generated aggregate statistics and
left the source bytes unmodified.
[Version landing page](https://zenodo.org/records/8341366) ·
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

| Identity | Evidence |
| --- | --- |
| Catalog revision SHA-256 | `d210431acfe16b64cee2dab5788f312494a4d836aff36172bbe19d335b193d63` |
| Zenodo file ID | `9907f441-bffb-499d-839c-71f20a079655` |
| Provider checksum | `md5:d1b2441801d15a32eb23b20db77e4dcd`, matched |
| DataFinder file SHA-256 | `63e433427ff28185a68570b0c71986aa5366253ddce2e99ded24c2d717f472ee` |

The shortlist was drawn from the eligible copy using catalog file/description
evidence and topic screening. Seventeen Zenodo record candidates were
checked through bounded REST metadata, plus four REST checks for the audit
mismatches. No top-level Parquet file appeared in those checks. The
reviewed hydrology and tree-temperature records 7630412 and 8337358
exposed additional CSV files. They were left outside the single-file
approval because the exact file's documentation was not independently
verified for this run. A quantum randomness release exposed CSV and TXT
only. The further shortlist included PDF, ZIP and RAR delivery, all
unsupported or excluded. The restricted record 20134005 and the three
unresolved CC0 records were excluded on license or access evidence.
The PDF, archive and other files on the approved record were never acquired.
Figshare was excluded because its prior 403 still gates acquisition and
the frozen cohort had no retained file license declarations. No Figshare
file or acquisition probe was requested.

[Approved-file manifest](../.local/phase3a-approved-files.json) ·
[Zenodo feasibility metadata](../.local/phase3a-zenodo-metadata-probes.json) ·
[Additional Parquet shortlist](../.local/phase3a-parquet-shortlist.json)

## Observed parser performance

All runs below used separate local parser processes, a 16 MiB staging cap,
48 MiB decoded cap, 100,000-row ceiling unless a smaller prefix was requested,
64-column cap, 25-second wall cap, and 512 MiB monitored RSS ceiling. The
macOS deny-network rule returned a permission error on the same loopback
connection probe used to qualify the worker launch. CPU time, report output,
file descriptors and core-dump restrictions were enforced in the worker.
RSS high-water and wall-limit termination were exercised in tests. Parser
wall time includes child startup and summary generation. It excludes file
transfer and staging. No public records were downloaded for the synthetic
workloads.

| Workload | Rows × columns | Input bytes | Parser wall s | Rows/s | Peak worker RSS | Acquisition s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Authorized Zenodo CSV, full | 36 × 3 | 1,690 | 1.1913 | 30.2 | 64.00 MiB | 0.6334 |
| Synthetic CSV, full | 24,000 × 6 | 872,441 | 0.2363 | 101,553.4 | 69.95 MiB | Local staging |
| Synthetic Parquet, full | 24,000 × 6 | 48,183 | 0.2355 | 101,925.2 | 69.23 MiB | Local staging |
| Synthetic Parquet, first 1,000 | 1,000 × 6 | 48,183 | 0.1367 | 7,317.6 | 64.47 MiB | Local staging |

The real CSV had zero malformed and zero duplicate rows. The tiny input's
rows/s is dominated by fixed launch overhead. The synthetic full scans
reported cardinality bounds and withheld duplicate fractions after the
fingerprint budget was exceeded. The synthetic prefix reported the
24,000-row footer separately from the 1,000 rows observed. The real Parquet
workflow remains unverified. These are individual native smoke measurements.

[Real CSV report](../.local/phase3a-real-csv.json) ·
[Synthetic CSV report](../.local/phase3a-synthetic-csv.json) ·
[Synthetic Parquet report](../.local/phase3a-synthetic-parquet.json) ·
[Prefix report](../.local/phase3a-synthetic-prefix.json)

## Commands and exit results

The existing native Unix socket was accepting connections. These database
commands each exited 0. Both checks found no schema drift.

```sh
PG=/opt/homebrew/opt/postgresql@17/bin
"$PG/createdb" -h "$PWD/.local" -p 55439 -U datafinder datafinder_phase3a
"$PG/pg_dump" -Fc -h "$PWD/.local" -p 55439 -U datafinder -d datafinder_phase2b -f .local/phase2b-copy-for-3a.dump
"$PG/pg_restore" --exit-on-error -h "$PWD/.local" -p 55439 -U datafinder -d datafinder_phase3a .local/phase2b-copy-for-3a.dump
"$PG/createdb" -h "$PWD/.local" -p 55439 -U datafinder datafinder_phase3a_clean
for name in datafinder_phase3a_clean datafinder_phase3a; do
  export DATAFINDER_DATABASE_URL="postgresql+psycopg://datafinder@/$name?host=$PWD/.local&port=55439"
  uv run --offline --no-sync alembic upgrade head
  uv run --offline --no-sync alembic current
  uv run --offline --no-sync alembic check
done
sql='select d.source,d.source_id,r.ordinal,r.content_hash from datasets d join revisions r on r.dataset_id=d.id order by 1,2,3'
diff -u <("$PG/psql" -X -h "$PWD/.local" -p 55439 -U datafinder -d datafinder_phase2b -Atc "$sql") <("$PG/psql" -X -h "$PWD/.local" -p 55439 -U datafinder -d datafinder_phase3a -Atc "$sql")
shasum -a 256 .local/phase2b-{manifest,benchmark}.json .local/phase2b-annotation/review/*.csv .local/phase2b-annotation/private/*.json
```

| Command | Exit and result |
| --- | --- |
| `uv sync --python 3.12 --extra semantic` and `uv lock --check --python 3.12` | 0 each, 51 locked packages resolved. |
| `uv run --offline --no-sync python -m datafinder.profile_cli file --approved-file zenodo-8341366-soil-moisture-csv --output .local/phase3a-real-csv.json` | 0, approved real CSV complete. |
| `uv run --offline --no-sync python -m tests.profile_fixture generate` | 0, deterministic synthetic inputs. |
| `uv run --offline --no-sync python -m datafinder.profile_cli fixture --path .local/phase3a-synthetic-fixtures/observations.csv --output .local/phase3a-synthetic-csv.json` | 0, full synthetic CSV. |
| `uv run --offline --no-sync python -m datafinder.profile_cli fixture --path .local/phase3a-synthetic-fixtures/observations.parquet --output .local/phase3a-synthetic-parquet.json` | 0, full synthetic Parquet. |
| `uv run --offline --no-sync python -m datafinder.profile_cli fixture --path .local/phase3a-synthetic-fixtures/observations.parquet --strategy prefix --rows 1000 --output .local/phase3a-synthetic-prefix.json` | 0, Parquet prefix. |
| `uv sync --offline --locked --python 3.12` with `UV_PROJECT_ENVIRONMENT="$PWD/.local/phase3a-fixture-venv"` | 0, installed fixture dependencies. No ONNX runtime was present. |
| `uv run --offline --no-sync python -m pytest -q` in that virtual environment against `datafinder_phase1_test` | 0, 72 passed. Starlette emitted a test-client deprecation warning. |
| `uvx --offline --from ruff==0.15.5 ruff check datafinder migrations tests` and `uvx --offline --from ruff==0.15.5 ruff format --check datafinder migrations tests` | 0 each, lint and format passed. |
| `uv run --offline --no-sync python -m compileall -q datafinder migrations tests` | 0. |
| `npm --prefix frontend run lint`, `npm --prefix frontend run typecheck`, and `npm --prefix frontend run build` | 0 each. |
| `docker compose version` | 127, Docker command unavailable. No alternative compatible runtime was found. Compose runtime smoke and hosted CI were unrun. |

The live metadata review used `GET https://zenodo.org/api/records/{id}`
for records 19942932, 20134005, 6369248, 5539719, 14138846, 17069731,
7630412, 8337358, 8312124, 10914517, 6471459, 10805065, 4944289,
20109676, 8341366, 7587576, 10686118, 17080273, 24894801, 7585777 and
7588842. Requests used fixed HTTPS, no redirects, staged no file bytes and
finished HTTP 200. The 4 MiB metadata limit and 2.15-second minimum
spacing were enforced by the probe command.

## Browser smoke

The fixture database used the native socket and was prepared with
`uv run --offline --no-sync alembic upgrade head`,
`uv run --offline --no-sync python -m tests.catalog_fixture`, and
`uv run --offline --no-sync python -m tests.profile_fixture attach`.
It ran `tests.experimental_app:app` with the injected fixture encoder
and six synthetic vectors on port 8931. The real service used the
Phase 3A database, real encoder and `datafinder.api:app` on port 8930.

```sh
export NEXT_TELEMETRY_DISABLED=1 DATAFINDER_CHROME_CHANNEL=chrome DATAFINDER_EXPERIMENTAL_SMOKE=1 DATAFINDER_PROFILE_SMOKE=1
DATAFINDER_API_ORIGIN=http://127.0.0.1:8931 DATAFINDER_WEB_PORT=3301 npm --prefix frontend run test:browser
DATAFINDER_API_ORIGIN=http://127.0.0.1:8930 DATAFINDER_WEB_PORT=3300 DATAFINDER_REAL_SMOKE=1 DATAFINDER_PHASE2B_SMOKE=1 npm --prefix frontend run test:browser
```

Both final runs exited 0, with four tests passed on each. The first fixture
run exited 1 because the synthetic profile had been attached to the existing
restricted fixture. The implemented eligibility rule correctly withheld that
report. The fixture attachment now uses the existing open fixture, leaving
restricted-record behavior intact. The real run searched for Zenodo 8341366,
opened its completed CSV profile and opened a separate no-profile record.
Lexical search, strict and include-unknown behavior, semantic and hybrid
navigation, and the original repository link also passed.

## Implementation files

- License filtering and revision evidence use `datafinder/catalog.py`,
  `datafinder/vector_query.py`, `datafinder/schema.py` and migration
  `migrations/versions/0004_license_profiles.py`.
- Acquisition, worker isolation, reports and CLI use
  `datafinder/profile_acquire.py`, `datafinder/profile_contract.py`,
  `datafinder/profile_worker.py`, `datafinder/profile_runtime.py`,
  `datafinder/profiles.py`, `datafinder/profile_cli.py` and `datafinder/api.py`.
  `pyproject.toml` and `uv.lock` pin the dependencies.
- The detail page and profile section use `frontend/app/catalog.ts`,
  `frontend/app/profile-section.tsx`,
  `frontend/app/datasets/[source]/[id]/page.tsx`, and `frontend/app/globals.css`.
- Fixtures and regression checks are in `tests/profile_fixture.py`,
  `tests/test_profiles.py`, `tests/test_license_evidence.py`, the existing
  API and schema assertions, the browser spec and the existing fixture CI
  workflow. Setup is in `README.md` and [File profiles](FILE-PROFILES.md).
