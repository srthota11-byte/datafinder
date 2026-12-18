# DataFinder

[Open the public catalog](https://datafinder-eight.vercel.app) · [Try the CSV and Parquet comparison](https://datafinder-eight.vercel.app/compare?left=zenodo%3A15388336&right=zenodo%3A8341366&left_file=8f177007-2ebc-4622-a0ca-f5ecd4392018)

Find a public research dataset by topic, DOI, or record ID. Check its source, file license, and measured profile when available. Save records in your browser, compare two side by side, and export the comparison as JSON. The example pairs a full CSV scan with a sample from the beginning of a Parquet file.

The public catalog showed **75 records from six sources** on December 18, 2026. The homepage shows the active catalog count. The [local expansion](docs/CATALOG-EXPANSION-REPORT.md) documents a separate 2,022-record catalog, and the quick start below uses six fictional records.

[Benchmarks](https://datafinder-eight.vercel.app/benchmarks) reports local retrieval measurements on the frozen **Phase 2B 1,021-record corpus** and HTTP measurements on the **Phase 4A 1,022-record product snapshot**. Human relevance judging is pending. Full-text search is the default. [Evaluation protocol](docs/EVALUATION.md)

[Captioned walkthrough](https://github.com/srthota11-byte/datafinder/releases/tag/v0.1.0-preview) · [Release and data terms](docs/RELEASE.md) · [MIT License](LICENSE)

## Run the local demo

Use Docker with Compose from the repository root. This starts a six-record fictional fixture. It needs no provider credentials or model weights.

```sh
export POSTGRES_DB=datafinder_compose_browser_test
export POSTGRES_USER=datafinder POSTGRES_PASSWORD=local_dummy
export DATAFINDER_STACK_MODE=fixture DATAFINDER_WEB_PORT=3450 DATAFINDER_API_PORT=8945
docker compose -p datafinder-fixture --profile stack up -d --build --wait --wait-timeout 180 frontend
```

Open [the local demo](http://127.0.0.1:3450). The [local stack guide](docs/LOCAL-STACK.md) covers stop, restart, smoke tests, and native PostgreSQL setup.

## Phase 4A local release candidate

Use the [local stack guide](docs/LOCAL-STACK.md) to run the deterministic
fixture with Compose or native PostgreSQL. The [read-only demo](docs/DEMO.md)
shows reviewed metadata and precomputed file summaries. Open
**Benchmarks** to see the separate catalog snapshots and measured timings.

The [frozen evaluator](docs/EVALUATION.md) scores a separately labeled
held-out CSV using saved rankings. Human relevance is pending.
See the [Phase 4A readiness report](docs/PHASE4A-REPORT.md) for verification
and outstanding release gates.

## Phase 3B collections, comparison, and reproducible loading

Save datasets from search or details, then open **Collections** to organize
them. Select two distinct datasets and open the comparison. Its URL carries
the record identities and any selected file IDs. Collections and your active
selection live in browser storage.

Use **Export JSON** on a dataset or comparison. A completed, current file with
an operator-verified loader includes Python code that verifies the exact local
file bytes, then returns a PyArrow table using the reported scan scope.

This example uses the disposable Phase 3B copy and two local terminals. See
the [Phase 3B report](docs/PHASE3B-REPORT.md) for verification and the
[portability contract](docs/CATALOG-API.md#phase-3b-portability) for the JSON API.

```sh
export DATAFINDER_DATABASE_URL="postgresql+psycopg://datafinder@/datafinder_phase3b?host=$PWD/.local&port=55439"
uv sync --locked --python 3.12 --extra semantic
uv run --offline --no-sync alembic upgrade head
DATAFINDER_SEMANTIC=1 uv run --offline --no-sync uvicorn datafinder.api:app --host 127.0.0.1 --port 8940
```

```sh
export DATAFINDER_API_ORIGIN=http://127.0.0.1:8940 NEXT_TELEMETRY_DISABLED=1
npm --prefix frontend ci
npm --prefix frontend run build
npm --prefix frontend run start -- --hostname 127.0.0.1 --port 3400
```

## Phase 3A file profiles

Phase 3A adds a read-only profile section to dataset details and an operator
CLI for bounded CSV and Parquet scans. An unresolved license declaration
can participate only through include-unknown license filtering. See
[profile operation and limits](docs/FILE-PROFILES.md) and the
[Phase 3A report](docs/PHASE3A-REPORT.md).

Use the disposable Phase 3A database for catalog-attached profiles. Approved
file IDs are selected from a local, versioned manifest. Local fixtures
produce a private JSON report without updating the catalog.

```sh
export DATAFINDER_DATABASE_URL="postgresql+psycopg://datafinder@/datafinder_phase3a?host=$PWD/.local&port=55439"
uv sync --locked --python 3.12 --extra semantic
uv run --offline --no-sync alembic upgrade head
uv run --offline --no-sync python -m datafinder.profile_cli fixture --path /path/to/sample.parquet --strategy prefix --rows 1000 --output .local/sample-profile.json
DATAFINDER_SEMANTIC=1 uv run --offline --no-sync uvicorn datafinder.api:app --host 127.0.0.1 --port 8930
```

In a second terminal, point the existing frontend to this API.

```sh
export NEXT_TELEMETRY_DISABLED=1 DATAFINDER_API_ORIGIN=http://127.0.0.1:8930
npm --prefix frontend run build
npm --prefix frontend run start -- --hostname 127.0.0.1 --port 3300
```

## Phase 2B expanded catalog and experimental rankers

The expanded snapshot, real CPU measurements, and reviewer packets are local.
See the [Phase 2B report](docs/PHASE2B-REPORT.md), [expansion and stop plan](docs/PHASE2B-PLAN.md),
and [annotation guide](docs/PHASE2B-ANNOTATION.md). The existing Phase 2A
database remains a separate input. The Phase 2B report documents which Figshare
windows stopped at the provider access gate.

Use the disposable Phase 2B URL. Install optional model dependencies and
acquire the pinned artifacts explicitly. Model acquisition and catalog
ingestion require network access. Build, query and measurement use local
artifacts and the local database.

```sh
export DATAFINDER_DATABASE_URL="postgresql+psycopg://datafinder@/datafinder_phase2b?host=$PWD/.local&port=55439"
uv sync --locked --python 3.12 --extra semantic
uv run --offline --no-sync alembic upgrade head
uv run --offline --no-sync python -m datafinder.encoder --download
uv run --offline --no-sync python -m datafinder.embeddings --output .local/phase2b-embedding-full.json
DATAFINDER_SEMANTIC=1 uv run --offline --no-sync uvicorn datafinder.api:app --host 127.0.0.1 --port 8920
```

In a second terminal, point the frontend to the Phase 2B API. Full-text remains
the default. The local UI lists experimental modes when the active encoder
has eligible current vectors.

```sh
export NEXT_TELEMETRY_DISABLED=1 DATAFINDER_API_ORIGIN=http://127.0.0.1:8920
npm --prefix frontend run build
npm --prefix frontend run start -- --hostname 127.0.0.1 --port 3200
```

From the same database, reproduce the evaluation preparation with the frozen
snapshot. The generated CSVs have empty human labels. The ranking configuration
must stay frozen between the last two commands.

```sh
uv run --offline --no-sync python -m datafinder.benchmark --semantic --catalog-manifest .local/phase2b-manifest.json --queries benchmarks/phase2b-dev-v1.json --output .local/phase2b-benchmark.json
uv run --offline --no-sync python -m datafinder.annotation freeze
uv run --offline --no-sync python -m datafinder.annotation generate
```

Ordinary fixture tests use a deterministic injected encoder and require no
model or catalog downloads. The existing Phase 1 ingestion CLI retains its
original limits. The fixed-window expansion uses the separate
`python -m datafinder.harvest` command on the specifically named disposable
database. It automatically reopens the same scope and budget on replay. See
the Phase 2B plan before using the live command, including the denial stop
that prevents continuing a source on HTTP 401/403.

## Phase 2A local catalog

Phase 2A adds read-only catalog search and source record pages. Use a disposable
copy of the Phase 1 database for the real catalog. The Phase 1 report and
manifest describe the original fixture and ingestion experiment.

[Catalog API and filter contract](docs/CATALOG-API.md) ·
[Phase 2A results](docs/PHASE2A-REPORT.md) ·
[1,000-record expansion plan](docs/CATALOG-EXPANSION.md)

Use Python 3.12, uv and Node.js 24 or later. For the Phase 1 native cluster,
start the documented Unix-socket server if needed. From the workspace root,
make a new copy once and migrate it. An existing disposable Phase 2A copy
can be reused.

```sh
PG=/opt/homebrew/opt/postgresql@17/bin
"$PG/createdb" -h "$PWD/.local" -p 55439 -U datafinder -T datafinder_phase1 datafinder_phase2a
export DATAFINDER_DATABASE_URL="postgresql+psycopg://datafinder@/datafinder_phase2a?host=$PWD/.local&port=55439"
uv sync --locked --python 3.12
uv run --offline --no-sync alembic upgrade head
uv run --offline --no-sync uvicorn datafinder.api:app --host 127.0.0.1 --port 8000
```

In a second terminal, build and run the UI. Open the local catalog at
`http://127.0.0.1:3100`. FastAPI has an interactive contract at
`http://127.0.0.1:8000/docs`.

```sh
export DATAFINDER_API_ORIGIN=http://127.0.0.1:8000 NEXT_TELEMETRY_DISABLED=1
npm ci --prefix frontend
npm --prefix frontend run build
npm --prefix frontend run start -- --hostname 127.0.0.1 --port 3100
```

To reproduce the lexical measurements with the original manifest and the Phase
2A database URL, use the benchmark runner. It refuses a different catalog.
Results, candidate rankings, and query plans stay under the ignored local
directory.

```sh
uv run --offline --no-sync python -m datafinder.benchmark --catalog-manifest .local/phase1-manifest.json --output .local/phase2a-benchmark.json
```

### Fixture smoke with Compose

Run the database service in a separate Compose project and port. The initial
database is synthetic and has the suffix required by the fixture seeder.
Use a fresh project or database for a repeat fixture seed.

```sh
POSTGRES_DB=datafinder_phase2a_browser_test DATAFINDER_POSTGRES_PORT=55443 docker compose -p datafinder-phase2a up -d --wait postgres
export DATAFINDER_DATABASE_URL=postgresql+psycopg://datafinder:local_dummy@127.0.0.1:55443/datafinder_phase2a_browser_test
uv run --offline --no-sync alembic upgrade head
uv run --offline --no-sync python -m tests.catalog_fixture
uv run --offline --no-sync uvicorn datafinder.api:app --host 127.0.0.1 --port 8000
```

Use the frontend installation and build above. In a second terminal, run
the browser suite. It starts its own Next.js process when the configured
port is free. Set `DATAFINDER_CHROME_CHANNEL=chrome` when using an installed
Chrome instead of downloading Chromium.

```sh
export DATAFINDER_API_ORIGIN=http://127.0.0.1:8000 NEXT_TELEMETRY_DISABLED=1
(cd frontend && npx playwright install chromium)
npm --prefix frontend run test:browser
```

The identical browser command tests the real catalog separately when
`DATAFINDER_REAL_SMOKE=1` and the API points to the verified Phase 2A copy.

## Setup and migrations

Use Python 3.12, uv and Docker Compose. The PostgreSQL 17 image is pinned to a
multi-architecture index containing Linux ARM64 and AMD64, with pgvector
installed. The example uses disposable local databases and dummy credentials.

```sh
cp .env.example .env
set -a
. ./.env
set +a
uv sync --locked --python 3.12
docker compose up -d --wait postgres
docker compose exec -T postgres createdb -U datafinder datafinder_phase1_test
uv run --offline --no-sync alembic upgrade head
uv run --offline --no-sync alembic current
```

On repeated setup the test database may already exist. For native PostgreSQL
17 with pgvector available, point both URL variables to the native cluster,
create the two named databases, and run the same migration and test commands.
The database user needs permission to create the extension in the disposable
databases. The native Unix socket setup used for the experiment is in the report.

## Offline tests

```sh
uv run --offline --no-sync python -m pytest -q
```

The tests use synthetic source fixtures via HTTPX MockTransport and a local test
database. When run via CI, dependency provisioning precedes the offline test
command. Integration cases require `DATAFINDER_TEST_DATABASE_URL` to identify a
PostgreSQL database with a name ending in `_test`. They create and remove their
own schemas. The focused source and normalization suite can run without a
database.

```sh
uv run --offline --no-sync python -m pytest -q tests/test_adapters.py tests/test_canonical.py
```

## Opt-in live ingestion

Run from the workspace root. The commands below request only anonymous list and
detail metadata, including the audit, and write sanitized summaries under
`.local/`. Each source run caps total request attempts at 120, including
retries, audit and resumed attempts. Use a new scope for a separate experiment.

```sh
uv run --offline --no-sync python -m datafinder ingest zenodo --live --scope phase1 --pages 2 --page-size 15 --request-cap 120 --audit-count 5 --output .local/phase1-zenodo.json
uv run --offline --no-sync python -m datafinder ingest figshare --live --scope phase1 --pages 3 --page-size 17 --request-cap 120 --audit-count 5 --output .local/phase1-figshare.json
```

To resume a paused source, repeat its original command with `--resume`. A
completed scope is a no-op on resume. An exhausted request budget stays
exhausted. If a server requests a long retry delay, wait for that delay before
resuming. To read an existing run without making provider requests, use
`summary`.

```sh
uv run --offline --no-sync python -m datafinder summary figshare --scope phase1 --output .local/phase1-figshare.json
```

Ingestion returns 0 for complete, 1 for paused or blocked, and 2 for bad
arguments, configuration, state or a database/output error. A completed
bounded run can include rejected rows and can fall short of a sample target.
Read the counts and stop reason in its report. Git ignores local reports,
database data and credentials.
