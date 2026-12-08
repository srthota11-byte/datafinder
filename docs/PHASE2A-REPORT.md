# DataFinder Phase 2A report

December 6, 2026. Phase 2A added local search and dataset details at $0.
The real walkthrough and measurements used a disposable native PostgreSQL
copy on a Mac16,12 with Apple M4, macOS 26.6.2 and ARM64. The local runtimes
were PostgreSQL 17.12, pgvector 0.8.2, Python 3.12.14, Node.js 26.10.0,
Next.js 16.5.0, Playwright 1.65.2 and Chrome 158.0.8127.108.

## Migration and preserved catalog

| Database | Alembic revision after checks | Records |
| --- | --- | ---: |
| Original Phase 1 | 0001 | 79 |
| Disposable Phase 2A copy | 0002 | 79 |
| Disposable clean database | 0002 | 0 |

All 79 source IDs, revision ordinals and hashes matched the original
database after migration. The live manifest SHA-256 stayed
`5ed45b406a035930e9f746395075c70608240cb82f6181dde8aa34a1a0078099`.
The manifest, the latest eligible revisions and the API agree on 30 Zenodo
and 49 Figshare records. The searchable catalog fingerprint is
`7d9955595611c66df6102be3dab44c31043ce914cd35180314fbc37b04949c4e`.
It is SHA-256 over compact JSON of sorted source, ID and revision hash triples.

## Search and browser outcomes

- Phase 1 regression suite and the new offline PostgreSQL/API tests passed
  with 47 tests total (29 Phase 1 cases and 18 Phase 2A cases). The new tests exercise both rankers, combined filters,
  known nonmatches, exact IDs and DOIs, superseded revisions, file versus
  dataset bytes, response allowlists, stable pagination and invalid inputs.
- The fixture Chrome suite passed both tests. The strict synthetic Figshare
  CC BY 4.0 query returned 2 results and the include-unknown query returned 4.
  A known Apache declaration stayed excluded.
- The real Chrome suite passed both tests. It searched `climate`, filtered to
  Figshare, opened record 35234671, validated its public Figshare link and
  returned to the same search URL. The strict Figshare CC BY 4.0 case returned
  0 records, then 49 with explicit unknown license indications. The invented
  token showed the empty state. The repository link was validated in the DOM. A separate 390px Chrome detail check found no horizontal page overflow.
- The 49 Figshare licenses and all 79 row counts, modalities and tasks remain
  unknown. The UI keeps metadata reuse, declared file license and reported
  file access independent. See the [catalog contract](CATALOG-API.md).

## Real lexical retrieval baselines

The [versioned query set](../benchmarks/dev-queries-v1.json) contains 16
development queries for topical text, identifiers, constraints, browsing
and controls. Each ranker ran two warm-up passes per mode and eight measured
passes per mode. The limit was 10 retrieved rows per query and the default
sort was relevance. The concurrent case used four Python threads with pooled
local database connections. Each measured request includes pool checkout,
read-only SQL execution, public model construction and connection release.
The run uses no HTTP timing. Error counts are measured request errors.
Returned rows sum page sizes across measured requests, including repeated
queries and candidates.

| Ranker | Mode | Queries | Returned rows | Zero result | Errors | p50 ms | p95 ms | Queries/s |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Substring | Serial | 128 | 488 | 24 | 0 | 2.638 | 7.231 | 328.38 |
| Substring | Four workers | 128 | 488 | 24 | 0 | 4.200 | 10.569 | 840.31 |
| Full-text | Serial | 128 | 416 | 32 | 0 | 1.518 | 8.237 | 405.96 |
| Full-text | Four workers | 128 | 416 | 32 | 0 | 2.290 | 10.600 | 1,100.38 |

These are short, warm, single-machine observations. The runs verified the
identifier and expected no-result controls. The candidate rankings and
latency measurements do not establish relevance. No independent judgments
or fixture performance metrics were collected.

For `climate`, full-text used a bitmap index scan on
`ix_revisions_search_vector` over a bitmap heap scan of revisions, with
7 hits and 1.591 ms execution in the representative EXPLAIN. Substring used
a sequential scan of revisions, with 6 hits and 2.510 ms execution. The
format-constrained browse query included a sequential scan of revisions in
both plans. The representative plans used in-memory quicksorts of 28–31 kB.
The GIN occupied 221,184 bytes, the ordinal B-tree 16,384 bytes, and the file
primary key index 49,152 bytes. The revision heap occupied 131,072 bytes.
The database had sequential scans enabled and `work_mem` of 4,096 kB.
Exact candidates, planner settings, plan trees, buffers and sort details are
in the [local benchmark artifact](../.local/phase2a-benchmark.json).

## Implementation files

- Backend and migration. `datafinder/api.py`, `datafinder/catalog.py`,
  `datafinder/schema.py`, `migrations/versions/0002_catalog_search.py`,
  `pyproject.toml` and `uv.lock`.
- Frontend. `frontend/app/`, the Next.js TypeScript, PostCSS and lint
  configuration, `frontend/package.json`, and `frontend/package-lock.json`.
- Evaluation and verification. `datafinder/benchmark.py`,
  `benchmarks/dev-queries-v1.json`, `tests/test_catalog.py`,
  `tests/catalog_fixture.py`, `tests/__init__.py`, the shared
  `tests/conftest.py`, the head revision assertion in `tests/test_postgres.py`,
  `frontend/tests/catalog.spec.ts`, `frontend/playwright.config.ts`, and
  `.github/workflows/phase1.yml`.
- Local operation. `README.md`, `.env.example`, `.gitignore` and the
  Phase 2A documents in `docs/`.

## Reproduction and exit results

The Phase 1 cluster was already accepting connections at the documented
Unix socket. These commands created the two Phase 2 databases and verified
both migrations. Each exited 0. Both Alembic checks found no new upgrade
operations.

```sh
PG=/opt/homebrew/opt/postgresql@17/bin
"$PG/createdb" -h "$PWD/.local" -p 55439 -U datafinder -T datafinder_phase1 datafinder_phase2a
"$PG/createdb" -h "$PWD/.local" -p 55439 -U datafinder datafinder_phase2a_clean
for name in datafinder_phase2a_clean datafinder_phase2a; do
  export DATAFINDER_DATABASE_URL="postgresql+psycopg://datafinder@/$name?host=$PWD/.local&port=55439"
  uv run --offline --no-sync alembic upgrade head
  uv run --offline --no-sync alembic current
  uv run --offline --no-sync alembic check
done
sql='select d.source, d.source_id, r.ordinal, r.content_hash from datasets d join revisions r on r.dataset_id = d.id order by 1,2,3'
diff -u <("$PG/psql" -X -h "$PWD/.local" -p 55439 -U datafinder -d datafinder_phase1 -Atc "$sql") <("$PG/psql" -X -h "$PWD/.local" -p 55439 -U datafinder -d datafinder_phase2a -Atc "$sql")
shasum -a 256 .local/phase1-manifest.json
```

```sh
export DATAFINDER_TEST_DATABASE_URL="postgresql+psycopg://datafinder@/datafinder_phase1_test?host=$PWD/.local&port=55439"
export DATAFINDER_DATABASE_URL="postgresql+psycopg://datafinder@/datafinder_phase2a?host=$PWD/.local&port=55439"
export NEXT_TELEMETRY_DISABLED=1 DATAFINDER_CHROME_CHANNEL=chrome
```

| Command | Exit and output |
| --- | --- |
| `uv sync --python 3.12` and `uv lock --check --python 3.12` | 0, 32 resolved packages. The first locked sync exited 1 before the new FastAPI dependencies had been locked. |
| `uv run --offline --no-sync python -m pytest -q` | 0, 47 passed. Starlette issued a deprecation warning about its HTTPX test client integration. |
| `uvx --offline --from ruff==0.15.5 ruff check datafinder migrations tests` | 0, all checks passed |
| `uvx --offline --from ruff==0.15.5 ruff format --check datafinder migrations tests` | 0, 20 files formatted |
| `uv run --offline --no-sync python -m compileall -q datafinder migrations tests` | 0 |
| `npm install --no-fund --no-audit` from `frontend/` | 0, initial dependency install and lockfile |
| `npm ci --prefix frontend --no-audit --no-fund` | 0, install from the lockfile |
| `npm --prefix frontend run lint` | 0, no lint findings in the final check |
| `npm --prefix frontend run typecheck` | 0, route types generated and type check passed |
| `npm --prefix frontend run build` | 0, search and dataset detail routes built |
| `DATAFINDER_API_ORIGIN=http://127.0.0.1:8911 DATAFINDER_WEB_PORT=3101 npm --prefix frontend run test:browser` | 0, 2 synthetic Chrome smoke tests |
| `DATAFINDER_API_ORIGIN=http://127.0.0.1:8910 DATAFINDER_WEB_PORT=3100 DATAFINDER_REAL_SMOKE=1 npm --prefix frontend run test:browser` | 0, 2 real Chrome smoke tests |
| `uv run --offline --no-sync python -m datafinder.benchmark --catalog-manifest .local/phase1-manifest.json --output .local/phase2a-benchmark.json` | 0, 512 measured retrievals, 0 errors and 0 control failures |
| `docker compose version` | 127, `zsh: command not found: docker`; no compatible runtime was found |
| `ruby -ryaml -e 'YAML.load_file(ARGV.fetch(0)); puts "Workflow YAML parsed"' .github/workflows/phase1.yml` | 0, workflow YAML parsed locally |

For browser checks, the real API used
`uv run --offline --no-sync uvicorn datafinder.api:app --host 127.0.0.1 --port 8910`
and the synthetic API used the identical command with port 8911 and
`DATAFINDER_DATABASE_URL` set to
`postgresql+psycopg://datafinder@/datafinder_phase2a_browser_test?host=$PWD/.local&port=55439`.
The fixture database was created with
`"$PG/createdb" -h "$PWD/.local" -p 55439 -U datafinder datafinder_phase2a_browser_test`,
upgraded with `uv run --offline --no-sync alembic upgrade head`, and seeded with
`uv run --offline --no-sync python -m tests.catalog_fixture`. All three
fixture setup commands exited 0. Initial test runs surfaced an uppercase
format validation bug and Playwright query selectors that did not wait for
the visible filtered results. Both were corrected and the suites rerun.

Compose smoke was blocked at runtime discovery. The deterministic synthetic
workflow was exercised natively and the hosted CI workflow was not run.
No provider harvesting was performed in Phase 2A. The
[expansion plan](CATALOG-EXPANSION.md) covers OAI-PMH, Figshare modified-date
and cursor behavior, sample drift, request accounting and the remaining
technical and rights gates.
