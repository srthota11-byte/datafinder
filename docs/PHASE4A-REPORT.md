# DataFinder Phase 4A release readiness

Verified locally on December 7, 2026 at $0. DataFinder remains full-text
by default. The Phase 4A release candidate runs on native PostgreSQL and
the standalone Next.js production bundle. The hosted release remains pending.

[Local bench page](http://127.0.0.1:3450/benchmarks) ·
[Read-only demo comparison](http://127.0.0.1:3450/compare?left=zenodo%3A8341366&right=zenodo%3A15388336&right_file=2d66dada-e9f4-4443-9396-2debdfce3af9) ·
[Demo comparison export](../.local/phase4a-demo-export-v1.json) ·
[Demo script](DEMO.md#short-demonstration-script) ·
[Evaluator usage](EVALUATION.md) · [Startup and rollback](LOCAL-STACK.md)

## Release gates

| Gate | Status | Evidence |
| --- | --- | --- |
| Frozen evaluator and artifact integrity | Pass | Identical hashes for all eight original artifacts plus both query definitions. Deterministic synthetic metrics, paired bootstrap, duplicate and wrong-split rejection, and tamper detection passed. |
| Held-out human judgments and relevance | Pending | No separate labeled file was found in the workspace. 0 of 184 candidate rows judged across 20 queries. Both known-item targets were rank 1 for each of the four rankers. |
| Product preservation | Pass | Phase 3B and Phase 4A product copies both have 1,022 current records, all 1,021 original identities and revision hashes, and six completed profiles. |
| Native clean start and upgrade | Pass | Fresh no-encoder fixture, idempotent startup, Phase 3B restore, migration 0004 → 0005 and downgrade/re-upgrade checked on disposable databases. |
| Read-only demo import, browser and export | Pass | Four records and six approved Zenodo summaries. Reader role served the complete browser flow and was denied DDL. Native Chrome runs passed. |
| HTTP smoke and aggregate benchmark page | Pass | Zero errors for lexical and optional semantic HTTP measurements. Independent catalog snapshots and measurement types displayed. |
| Six authorized real profiles | Pass | Two Zenodo CSV full scans and four Zenodo Parquet prefixes. |
| Two-source profiling | Pending | Figshare contributed zero measured files. Its prior acquisition denial and unresolved file rights still apply. |
| Compose build and smoke | Pending | Docker executable missing, exit 127. No compatible local runtime found. Compose YAML parsed, pinned registry manifest digests resolved, and CI smoke configured. |
| Hosted CI | Pending | Workflow is present. An actual hosted run has yet to be observed. |
| Non-macOS worker isolation | Pending | The synthetic fixture can run without an encoder or provider network. This host cannot verify production-grade isolation on Linux or Windows. Existing real profiles recorded macOS deny-network isolation. |
| Public artifact rights | Pending | Metadata and six aggregate profiles were reviewed for this demo. Project license selection, complete dependency notices, and any model or image distribution review remain open. The product catalog was never approved as a public snapshot. |
| Publication | Pending | This phase remained local. The repository, images, demo, and evidence were not published. |

## Frozen inputs verified

The Phase 2B fingerprint is
`c0ec8e74364005617222e06d53040c487283b84e3f665e89af933de433f71536`.
The product fingerprint is
`ac9103533675f96009a6af26377140cc194dd34a557c2bbedf388f03b722a7b6`.
The demo's distinct four-record fingerprint is
`0390782a18bd5d5088e2d2434a9dbf8dfeca1d4fd5b9dbbd6e198af72b00781a`.
The [preservation check](../.local/phase4a-preservation.json) records
eligible counts, schemas and reconciliation for the earlier copies.

| Phase 2B file | Verified SHA-256 |
| --- | --- |
| Catalog manifest | `b6e3672587bf626f7857f7c7ede91230ef8f05a0506bae5c85e3e45fd169a3e9` |
| Development benchmark | `ad8c80e97f3ccfb0533954d57e70b5d5f0e232c4397cbfbbfb1fd3a572862084` |
| Development blind CSV | `9611650852ba4adcf0a34fd5da57ec0cb64c37a192393b80fa7b27271549300b` |
| Held-out blind CSV | `e997610d006bb9378d9e01d9cf101f84bb629e9680b02bb9b0becfd10a0e69da` |
| Development rank provenance | `ab70679974a245ed5a2adc9619188766b62869c2b6233c3d6f80cac336c440bc` |
| Held-out rank provenance | `8cc85279da8980c11bef849b60a01ca297ce653e63b59d79d0f9e9a18097925d` |
| Packet summary | `244b3541ab89ed1468c827f281b47ce371dcc8813ec48b25a74d33e4ec60d168` |
| Ranking freeze | `399e115b378ed2b275badd5f5a11e5245ac79c21a445eb615fa10edc13904abc` |
| Development workload | `005ec87345a35d207cffc7e98be127f3ffd8254e9fbf477a9af2efe275de31ab` |
| Held-out workload | `8555ae68ed36c3e40bb5948eac93f515bfc6966916cc4ddd62d6e73dfe66dced` |

## HTTP smoke

Apple M4, macOS ARM64, 16 GiB RAM, PostgreSQL 17.12 with pgvector
0.8.2, Python 3.12.14, Uvicorn 0.55.0, Node 26.10.0, npm 11.19.1,
Next.js 16.5.0 and Chrome 158.0.8127.108. One Uvicorn worker per API
process. The client reused HTTP connections and observed warm database
caches after two unmeasured passes per concurrency level. Each
concurrency level then ran 20 passes. Timings cover HTTP, response
transfer and JSON decoding. Ports were local loopback. The two
measurement commands started within the same local verification window
and may have competed for host resources. These are smoke measurements.

- Lexical workload. Full-text search for `weather`, Zenodo and CC BY
  filtered search for `weather`, exact DOI search for `10.5281/zenodo.8341366`,
  soil dataset detail, Pan-Arctic profiles, and comparison JSON with the
  IARC/NGEE file selected. Search depth 10, semantic disabled.
- Optional semantic workload. Exact semantic and hybrid queries for
  `air temperatures and weather stations`, depth 10,
  `DATAFINDER_SEMANTIC=1`, preexisting local MiniLM vectors and CPU model.

| Run | Client workers | Requests | p50 ms | p95 ms | Successful requests/s | Errors |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Lexical | 1 | 120 | 2.979 | 7.266 | 269.62 | 0 |
| Lexical | 4 | 120 | 5.072 | 10.154 | 660.39 | 0 |
| Semantic and hybrid | 1 | 40 | 74.300 | 112.075 | 13.70 | 0 |
| Semantic and hybrid | 4 | 40 | 84.455 | 130.005 | 44.66 | 0 |

[Lexical timings and workload](../.local/phase4a-http-lexical.json) ·
[Semantic timings and workload](../.local/phase4a-http-semantic.json)

The lexical API sampled 84.8 MiB peak RSS and the semantic API sampled
272.3 MiB. Samples cover each API process at 10 ms intervals. Local
MiniLM initialization was 0.086 seconds and the verified model plus
tokenizer were 90,871,461 logical bytes. The earlier full index run
peaked at 777 MiB. Phase 4A used precomputed vectors with a product vector
relation of 2,277,376 bytes. The full product database occupied
18,831,027 bytes and the demo occupied 8,779,443 bytes. The Phase 2B
benchmark is labeled on the public evidence page as **local service
measurements**. Those historical timings use an earlier workload and
measure the internal Python service. Exact terminology, latency, and
known-item lookup tests provide functional evidence. Human relevance
awaits separate labels.

## Prospective hosting and release review

Use a **recorded demo** from the verified local reader stack first. It
works with the existing CPU and precomputed profile evidence and avoids
cold-start failures or quota dependence. The optional live design uses a
lexical-only API with the four-record snapshot and a managed PostgreSQL
database. Keep the product catalog and models local. Validate bundle
sizes, database connectivity, cold startup, sustained request handling
and cost controls on the chosen host before treating the live path as ready.

- **GitHub Actions.** Standard runners on public repos are free. Private
  GitHub Free documentation lists a $12 monthly compute allowance and
  500 MB artifact storage. At the documented $0.006 standard Linux
  rate that is about 2,000 minutes if used only for that runner SKU.
  Keep annotation data outside CI artifacts. [Billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions) · [Runner rates](https://docs.github.com/en/billing/reference/actions-runner-pricing)
- **Vercel Hobby.** Personal or non-commercial use. Current docs list
  100 GB Fast Data Transfer, four CPU hours, 360 GB-hours provisioned
  memory and a million function invocations. Functions list a 2 GB
  Hobby memory cap and uncompressed size limits of 250 MB generally and
  500 MB for Python. Use it only as a prospective frontend until actual
  runtime, usage and regional placement are validated. The local
  standalone frontend occupied about 38 MiB on disk. [Hobby limits](https://vercel.com/docs/plans/hobby) · [Terms of Service](https://vercel.com/legal/terms) · [Function limits](https://vercel.com/docs/functions/limitations)
- **Render Free.** Free web instances are listed at 0.1 CPU and 512 MB
  RAM, with 750 instance-hours shared per workspace monthly. They sleep
  after 15 minutes without traffic and can take about a minute to wake.
  Their filesystem is ephemeral. Free Postgres has 1 GB and expires
  after 30 days. The lexical API's local memory measurement is within
  the RAM limit. The semantic measurement on Apple M4 doesn't establish
  fit for a 0.1 CPU instance or for Linux Python wheels and model
  initialization during a cold start. The earlier 777 MiB index build
  exceeds that free instance's RAM. Keep semantic search and index jobs
  off the prospective live demo. [Free limits](https://render.com/docs/free) · [Compute plans](https://render.com/docs/compute-plans)
- **Supabase Free.** Current pricing lists two active projects, 500 MB
  database size, shared CPU and 500 MB RAM, 5 GB egress, 5 GB cached
  egress, and pausing after a week of inactivity. The 8.8 MB local demo
  database fits the storage quota on paper. A managed import and
  latency test still need to verify extension permissions, TLS and
  connection limits. [Supabase pricing](https://supabase.com/pricing)

**Runtime boundary.** The demo role grants only the table and column
reads required by the existing lexical API, with no database TEMP or
schema creation privilege. Use a separate migration/import role and a
separate secret for the hosted reader, and require TLS with certificate
validation. Keep the database port private and require service-to-service
API access if supported. The frontend origin variable and database URL
are server-side. The API bounds search queries at 200 characters, page
size at 50, page at 1,000, file IDs at 64 characters and comparison at
two records. PostgreSQL enforces the 3-second statement timeout. SQL
errors return a generic 503 response. The inspected local runtime logs
include request query strings. Before exposing a live instance, set
edge request and concurrency limits and a bounded database connection
budget, minimize log retention, and verify anonymous query logging
behavior. The hosted edge configuration has yet to be tested. Import and
profile execution remain operator commands outside API routes. Rollback
uses a previous app build and a validated backup on a separate database.

**Proposed Git contents.** The index was empty at review. The proposed
tree lists source, dependency locks, docs, workflows, synthetic tests,
and aggregate benchmark values. Review the exact staged tree before
release. Ignore rules and build allowlists exclude local databases,
models, provider files, reports, approval manifests, annotations,
caches and private environment files. A filename/content pattern audit
for common credential formats found no matches in the proposed source
tree. It is not a comprehensive secret or supply-chain audit.
[Local proposed tree inventory](../.local/phase4a-audit/proposed-tree.txt)

No project-wide license was selected. Direct package metadata shows
MIT for FastAPI, SQLAlchemy, Next.js and React, BSD-3-Clause for Uvicorn,
Apache-2.0 for PyArrow, and LGPL-3.0-only for psycopg and psycopg-binary.
Review the transitive notices and any binary redistribution obligations
for the pinned base images and libraries before sharing images or
bundles. The pinned MiniLM model card declares Apache-2.0. If a future
release bundles the ONNX export or tokenizer, verify the pinned LICENSE
and any NOTICE or upstream redistribution requirements. The current
candidate keeps model weights out of the proposed Git tree and build
contexts. [Pinned model revision](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/1110a243fdf4706b3f48f1d95db1a4f5529b4d41)

## Commands and observed exits

The exact native fixture, product copy, Compose runner, demo import,
reader, and volume-preserving rollback commands are in
[local stack](LOCAL-STACK.md) and [demo procedures](DEMO.md#reproduce-the-demo-locally).
For the verified native fixture, substitute port 8950 for the API and
3451 for the frontend. The verified product with optional semantic
search used 8948 and 3452. The demo used 8949 and 3450.

```sh
uv run --offline --no-sync python -m datafinder.evaluation --verify-only > .local/phase4a-frozen-checks.json
uv run --offline --no-sync python -m datafinder.evaluation > .local/phase4a-evaluation-aggregate.json
uv run --offline --no-sync python -m scripts.verify_evidence
export UV_PROJECT_ENVIRONMENT="$PWD/.local/phase4a-fixture-venv"
export DATAFINDER_TEST_DATABASE_URL="postgresql+psycopg://datafinder@/datafinder_phase1_test?host=$PWD/.local&port=55439"
uv sync --offline --locked --python 3.12
uv run --offline --no-sync python -c 'import importlib.util; assert importlib.util.find_spec("onnxruntime") is None'
uv run --offline --no-sync pytest -q
uvx --offline ruff@0.16.6 check --isolated --select E4,E7,E9,F datafinder migrations scripts tests
uvx --offline ruff@0.16.6 format --isolated --check datafinder migrations scripts tests
NEXT_TELEMETRY_DISABLED=1 npm --prefix frontend run lint
npm --prefix frontend run typecheck
NEXT_TELEMETRY_DISABLED=1 DATAFINDER_STANDALONE=1 npm --prefix frontend run build
```

Each command above exited 0. The offline Python suite passed 94 checks.
It issued one Starlette TestClient deprecation warning. After mounting
the native database URL, `python -m datafinder.startup fixture` exited
0 twice on the same clean database, retaining six identities, seven
revisions, one synthetic profile and six test vectors. The earlier
Phase 3B product copy and demo bootstraps exited 0. The isolated
upgrade/rollback test used a separate copy.

```sh
"$PG/createdb" datafinder_upgrade_phase4a
"$PG/pg_dump" -Fc -d datafinder_phase3a -f .local/phase3a-copy-for-4a-upgrade.dump
"$PG/pg_restore" --exit-on-error -d datafinder_upgrade_phase4a .local/phase3a-copy-for-4a-upgrade.dump
export DATAFINDER_DATABASE_URL="postgresql+psycopg://datafinder@/datafinder_upgrade_phase4a?host=$PGHOST&port=$PGPORT"
uv run --offline --no-sync alembic current
uv run --offline --no-sync python -m datafinder.startup product
uv run --offline --no-sync alembic current
uv run --offline --no-sync alembic check
uv run --offline --no-sync alembic downgrade 0004
uv run --offline --no-sync python -m datafinder.startup product
uv run --offline --no-sync alembic check
```

All commands exited 0. The observed upgrade started at 0004 and ended
at 0005. Both drift checks passed. Fresh Compose smoke is still an open
gate. `docker compose version` exited 127. Ruby's YAML parser loaded
`compose.yaml` and `.github/workflows/phase4a-stack.yml` with exit 0.

```sh
export DATAFINDER_EXTERNAL_WEB=1 DATAFINDER_CHROME_CHANNEL=chrome
export DATAFINDER_STATS_SMOKE=1
DATAFINDER_WEB_PORT=3451 DATAFINDER_EXPERIMENTAL_SMOKE=1 DATAFINDER_PROFILE_SMOKE=1 DATAFINDER_WORKSPACE_SMOKE=1 npm --prefix frontend run test:browser -- --output ../.local/phase4a-fixture-browser
DATAFINDER_WEB_PORT=3452 DATAFINDER_EXPERIMENTAL_SMOKE=1 DATAFINDER_PROFILE_SMOKE=1 DATAFINDER_WORKSPACE_SMOKE=1 DATAFINDER_REAL_SMOKE=1 DATAFINDER_PHASE2B_SMOKE=1 npm --prefix frontend run test:browser -- --output ../.local/phase4a-product-browser
DATAFINDER_WEB_PORT=3450 DATAFINDER_DEMO_SMOKE=1 npm --prefix frontend run test:browser -- --grep 'benchmarks distinguish|reviewed read-only' --output ../.local/phase4a-demo-browser
```

All three final runs exited 0. The clean fixture and the product each
passed six tests and intentionally skipped the dedicated demo case. The
demo passed both targeted tests. Its initial search smoke returned 503
because the role lacked the format projection. After adding
column-level SELECT on revision ID and format, the role passed search,
save, compare and export. A write probe as the reader failed at schema
permission with psql exit 1. Its comparison export passed a typed JSON
round trip with both pinned loader recipes and the file-level aggregate
projection. A preliminary browser invocation caught and corrected a
syntax typo in the new demo spec before the final build and runs.

```sh
uv run --offline --no-sync python scripts/http_smoke.py --origin http://127.0.0.1:8947 --pid "$(lsof -tiTCP:8947 -sTCP:LISTEN)" --output .local/phase4a-http-lexical.json
uv run --offline --no-sync python scripts/http_smoke.py --origin http://127.0.0.1:8948 --pid "$(lsof -tiTCP:8948 -sTCP:LISTEN)" --semantic --output .local/phase4a-http-semantic.json
curl -fsSG http://127.0.0.1:3450/export --data-urlencode left=zenodo:8341366 --data-urlencode right=zenodo:15388336 --data-urlencode right_file=2d66dada-e9f4-4443-9396-2debdfce3af9 -o .local/phase4a-demo-export-v1.json
```

All three commands exited 0. Evidence for the evaluator and data
checks is in the [hash checks](../.local/phase4a-frozen-checks.json),
[pending aggregate results](../.local/phase4a-evaluation-aggregate.json),
and [demo import summary](../.local/phase4a-demo-import.json).

## Main implementation files

- `datafinder/evaluation.py`, `tests/test_evaluation.py`, and
  `docs/EVALUATION.md` provide scoring, validation and the metric policy.
- `compose.yaml`, `containers/api.Dockerfile`, `frontend/Dockerfile`,
  build context allowlists, `datafinder/startup.py`, and
  `.github/workflows/phase4a-stack.yml` package and exercise the stack.
- `datafinder/demo.py`, `scripts/demo-reader.sql` and `tests/test_release.py`
  project, import and check the reviewed dataset subset.
- `scripts/http_smoke.py`, `scripts/verify_evidence.py`,
  `frontend/app/benchmarks/` and the browser
  tests deliver the performance and catalog evidence. The site also has a
  frontend health endpoint and a scoped summary label on demo profiles.
