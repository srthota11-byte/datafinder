# DataFinder Phase 1 report

December 6, 2026. Phase 1 ran locally at $0 on macOS ARM64 with Python
3.12.14, uv 0.12.17, PostgreSQL 17.12 (Homebrew, aarch64) and pgvector 0.8.2.
A disposable native PostgreSQL cluster ran on a Unix socket with TCP disabled.
Docker was unavailable. The pinned container index was verified against the
registry and lists `linux/arm64` and `linux/amd64`. Neither container execution
nor hosted CI was verified. Git was initialized locally on `main` in the empty
workspace. The implementation is in the working tree.

## Live experiment

The selection was fixed before the run. Fetch the first two Zenodo pages of
15 records with most-recent sorting. Fetch the first three Figshare pages of
17 records with descending publication date. Request public metadata detail for
each valid, unique ID. Audit the first five accepted records from each source
by requesting their current detail again. All requests were metadata GETs.

| Source | Nonempty listing pages | Listed denominator | Accepted | Invalid | Skipped | Failed | HTTP failures / attempts | Active seconds | Accepted/sec |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Zenodo | 2 | 30 | 30 | 0 | 0 | 0 | 0 / 37 | 77.828 | 0.385 |
| Figshare | 3 | 51 | 49 | 1 | 1 | 0 | 0 / 60 | 64.177 | 0.764 |

Zenodo accepted 15 records on each page. Its requests include 2 listing,
30 initial detail and 5 audit requests. Figshare accepted 16, 16 and 17 across
the three pages. Its requests include 3 listing, 51 initial detail, 5 audit
and 1 diagnostic request. No requests needed retries. The initial Figshare CLI
run took 62.942 seconds. The table includes the later diagnostic's active time
and excludes the idle interval between commands. Measured minimum spacing
between request reservations was 2.102357 seconds for Zenodo and 1.052615 for
Figshare.

Figshare excluded one tenant record (35234957) and one detail marked
nonpublic (35234797). Both bodies were discarded. The run recognized 48
Figshare records as open and one as embargoed, and 28 Zenodo records as open
and two as restricted, based on the provider responses. File access and
reuse are independent. No dataset download was attempted.

The combined [sanitized manifest](../.local/phase1-manifest.json) contains each
committed listing position, source IDs and accepted hashes, both configurations,
timestamps, request attempts, coverage and record-level audit outcomes. The
79 ID/hash pairs matched the local PostgreSQL rows. An email-pattern scan found
zero matches in the manifest and retained canonical and evidence payloads.
Provider metadata and the manifest stay in the Git-ignored `.local/` directory.

### Rights and field audit

Public Zenodo metadata is CC0 with an email exception. Figshare.com's metadata
is CC0, with potentially different terms for client repositories. The
experiment retained only the eligible public metadata fields described in the
schema. It saved license labels as file-reuse evidence when present. Figshare
reported no retained file license declaration for any of the accepted records.
One additional metadata request confirmed the documented license object for the
first Figshare audit record was present with `name`, `value` and `url` all null.
No default license was inferred. [Zenodo policy](https://about.zenodo.org/policies/) ·
[Figshare policy](https://info.figshare.com/user-guide/figshare-policies/)

| Comparison on fresh detail | Zenodo, 5 audited | Figshare, 5 audited |
| --- | --- | --- |
| Title and canonical landing URL | 5 matched on both | 5 matched on both |
| Access indications | 5 matched | 5 matched |
| License label | 5 matched | 5 unknown |
| Listed file bytes | 5 matched | 5 matched |
| Record size in bytes | 5 unknown | 5 matched |
| Structured row count | 5 unknown | 5 unknown |

The comparison found no mismatches in the ten audited records on the fields
with declarations. There was no end-to-end test of file downloadability,
license enforcement, or rights in linked materials. The API response can
limit the number of file entries. Figshare's article byte size and the
individually listed file byte sizes have different scopes.

### Live field coverage

Counts are records with a populated value, from 30 Zenodo and 49 Figshare
accepted records. The manifest supplies the complete coverage map.

| Field | Zenodo | Figshare |
| --- | ---: | ---: |
| Title, URL, source dates, identifiers, access and access evidence, each | 30 | 49 |
| Description | 21 | 49 |
| Creator names | 30 | 15 |
| Publisher as supplied in record | 0 | 0 |
| Version | 9 | 49 |
| Tags | 11 | 49 |
| Subjects | 0 | 0 |
| License declaration | 30 | 0 |
| Per-record byte size | 0 | 49 |
| At least one file, with at least one declared file size | 28 | 48 |
| At least one provider-declared file format | 0 | 48 |
| README filename signal | 2 | 10 |
| Row count, modality and task, each | 0 | 0 |

## Automated verification

All fixture and integration checks passed. The results are separate from the
provider experiment.

| Acceptance criterion | Result |
| --- | --- |
| Pinned setup, example values, PostgreSQL migration and pgvector | Pass on native ARM64. Alembic head `0001`, pgvector `0.8.2`. Compose YAML and registry index verified. Container startup and Linux execution remain unverified. |
| Canonical identity, revisions, files, runs, checkpoint, provenance and sanitized snapshots | Pass. Pydantic and PostgreSQL checks cover nullable fields, date precision, stable hashing, plain text, field paths, email and private metadata stripping, uniqueness and file foreign keys. |
| Adapters and bounded CLI | Pass. Fixture checks cover shallow pagination, empty pages, malformed pages and records, duplicate IDs, tenant exclusion, retry timing, redirects, response caps, failed details and unfamiliar or missing declarations. |
| Durable budget, only one writer per source, transactional page recovery | Pass on PostgreSQL. Database-backed tests cover competing writers, an exhausted budget, HTTP 503 and interrupted requests. In both recovery cases the final identity, canonical payload, evidence, revision ordinal and hash matched uninterrupted ingestion. |
| Repeated unchanged and changed revisions | Pass on PostgreSQL. Unchanged replay reused its revision. A changed title created a second revision on the same identity. |
| Offline verification and CI fixture path | Local pass. 29 tests, including 22 adapter/normalization tests and 7 PostgreSQL integration cases. CI configuration was parsed locally. Hosted CI was unrun. |
| Live target and bounded accounting | Pass. Each source cleared 25 unique eligible records and two nonempty contributing pages, with request totals between 37 and 60 inclusive. |
| Five metadata audits per source and sanitized manifest | Pass. Ten audits with matching available values and explicit unknowns. All accepted IDs and hashes reconciled against PostgreSQL. |
| Reviewed terms, setup and schema documentation, and public search field contract | Pass. See [source notes](SOURCES.md), [schema and contract](SCHEMA.md) and [setup](../README.md). |

## Commands and outputs

The native cluster used PostgreSQL binaries under
`/opt/homebrew/opt/postgresql@17/bin`. The initial TCP attempt
`pg_ctl -D .local/pgdata -l .local/postgres.log -o "-h 127.0.0.1 -p 55432 -k $PWD/.local" -w start`
exited 1 because the port was occupied. Starting the same cluster on a private
Unix socket succeeded. Existing database services were left alone.

```sh
PG=/opt/homebrew/opt/postgresql@17/bin
git clone --quiet --depth 1 --branch v0.8.2 https://github.com/pgvector/pgvector.git .local/pgvector
make -s -C .local/pgvector PG_CONFIG="$PG/pg_config"
make -s -C .local/pgvector PG_CONFIG="$PG/pg_config" install
"$PG/initdb" -D .local/pgdata -U datafinder -A trust --no-locale --encoding=UTF8
"$PG/pg_ctl" -D .local/pgdata -l .local/postgres.log -o "-h '' -p 55439 -k $PWD/.local" -w start
"$PG/createdb" -h "$PWD/.local" -p 55439 -U datafinder datafinder_phase1
"$PG/createdb" -h "$PWD/.local" -p 55439 -U datafinder datafinder_phase1_test
export DATAFINDER_DATABASE_URL="postgresql+psycopg://datafinder@/datafinder_phase1?host=$PWD/.local&port=55439"
export DATAFINDER_TEST_DATABASE_URL="postgresql+psycopg://datafinder@/datafinder_phase1_test?host=$PWD/.local&port=55439"
```

Each native setup command above exited 0. The pgvector build step installs
server extension files for the selected Homebrew PostgreSQL distribution.

| Command | Exit and output |
| --- | --- |
| `git init -b main` | 0, initialized the repository |
| `uv lock --python 3.12`, `uv sync --locked --python 3.12`, `uv lock --check --python 3.12` | 0 each, 26 resolved packages |
| `uv run --offline --no-sync alembic upgrade head` | 0, initial live database migration succeeded |
| `uv run --offline --no-sync alembic current` | 0, `0001 (head)` |
| `uv run --offline --no-sync alembic check` | 0, no new upgrade operations detected |
| `uv run --offline --no-sync python -m compileall -q datafinder migrations` | 0 |
| `uv run --offline --no-sync python -m pytest -q` | 0, `29 passed in 0.57s` |
| `uv run --offline --no-sync python -m pytest -q tests/test_adapters.py tests/test_canonical.py` | 0, `22 passed in 0.01s` |
| `uvx --offline --from ruff==0.15.5 ruff check datafinder migrations tests` | 0, all checks passed |
| `uvx --offline --from ruff==0.15.5 ruff format --check datafinder migrations tests` | 0, 13 files already formatted |
| `ruby -ryaml -e 'ARGV.each { \|path\| YAML.load_file(path); puts "Parsed #{path}" }' compose.yaml .github/workflows/phase1.yml` | 0, both parsed |
| `git check-ignore .local/phase1-manifest.json .env` | 0, both ignored |

An initial direct pytest entry point exited 4 during test discovery. Adding
the project root to pytest configuration fixed discovery. The initial Ruff
check exited 1 on an unused test import, which was removed.

```sh
uv run --no-sync python -m datafinder ingest zenodo --live --scope phase1 --pages 2 --page-size 15 --request-cap 120 --audit-count 5 --output .local/phase1-zenodo.json
uv run --no-sync python -m datafinder ingest figshare --live --scope phase1 --pages 3 --page-size 17 --request-cap 120 --audit-count 5 --output .local/phase1-figshare.json
uv run --no-sync python -m datafinder summary figshare --scope phase1 --output .local/phase1-figshare.json
```

Both live CLI commands exited 0 with `complete`. The Figshare summary exited
0 after a one-off diagnostic via `uv run --no-sync python -`. The diagnostic
used the Figshare adapter URL, the same source writer lock and durable request
journal to inspect only nullness and types of the public license fields of
record 34922823. No response body was saved. Local `uv run --offline --no-sync
python -` verification reconciled accepted IDs and hashes, checked attempt
counts and spacing, and scanned retained records and the combined manifest.
All checks exited 0.

## Remaining limits

The live sample is a small, moving slice of the two public listings.
Replaying today’s first pages can select different records. Reconciliation
against frozen IDs and hashes detects drift, while recreating the historical
sanitized output requires the retained snapshots. Long-running synchronization,
deletions, Figshare modified-date boundaries, OAI-PMH and additional publisher
and license coverage remain unverified. A wider privacy review is needed before
publication. This phase includes no frontend, search, embeddings, data
profiling, hosting or publication.
