# DataFinder Phase 2B report

December 6, 2026. Phase 2B ran locally at $0 on macOS 26.6.2, Apple M4
ARM64 (Mac16,12), Python 3.12.14, and native PostgreSQL 17.12 with
pgvector 0.8.2. The UI was checked on Next.js 16.5.0 and Chrome.

| Checkpoint | Status | Evidence |
| --- | --- | --- |
| 1. Expand and freeze | **Partial** | The combined volume target passed with 1,021 eligible revisions. Figshare's HTTP 403 access gate prevented a balanced sample and the ten-record Figshare audit. Six Figshare audits completed. |
| 2. Exact semantic and hybrid | **Pass** | All 1,021 revisions received current MiniLM vectors. Unchanged replay wrote zero. Four rankers ran on the frozen copy, with zero errors or failed controls. |
| 3. Human annotation preparation | **Pass** | Two blind, validated CSVs and private provenance are available. The proposed held-out split has 20 intents. Human judgments and relevance metrics are pending. |

## Expanded catalog and audit

| Source | Pilot | Added | Final | Expansion HTTP attempts | Non-success or unconfirmed attempts |
| --- | ---: | ---: | ---: | ---: | ---: |
| Zenodo | 30 | 680 | 710 | 32 | 0 |
| Figshare | 49 | 262 | 311 | 431 | 24 |
| Combined | 79 | 942 | 1,021 | 463 | 24 |

The counts include only eligible current revisions. All 942 accepted
additions were new identities. The manifest counted zero accepted replays,
zero changed accepted revisions, zero cross-source primary DOI overlap
groups, and 12 Zenodo concepts with multiple version records, accounting for
14 additional records within known concepts. There were 558 observed Zenodo
concepts and 138 records without a concept identifier. All 79 pilot IDs and
revision hashes reconciled and remained current. The frozen catalog
fingerprint is `c0ec8e74364005617222e06d53040c487283b84e3f665e89af933de433f71536`.

The [expansion and stop plan](PHASE2B-PLAN.md) gives the endpoint probes,
fourteen-day windows, reserve and fallback limits. The budgets were 120
requests per window, inclusive of retries and audits. The Zenodo total
remained within the original 720-attempt ceiling. The Figshare initial OAI
path and REST fallback used separate scopes. Feasibility checks outside
the window journal accounted for four Zenodo and ten Figshare metadata
requests, so provider attempts including probes were 36 and 441.
Minimum observed request reservation spacing was 2.102666 seconds for
Zenodo and 1.052113 seconds for Figshare. No dataset file requests were made.

Zenodo completed six planned and two reserve windows. The first Figshare
OAI window accepted 8 of 90 candidates and excluded 82 institutions. A
second queued OAI window was paused after 10 committed outcomes (4
accepted) while switching discovery. Figshare's REST fallback processed
2,725 listing positions and counted 2,190 tenant listings and 266 repeated
IDs. The OAI and REST detail paths combined recorded 88 tenant exclusions,
one nonpublic rejection, 17 HTTP 403 detail failures and one 404. The final
three REST window starts returned HTTP 403. Two audit requests were denied
and one interrupted attempt remained unconfirmed. The final expansion code
stops a source at a 401/403 in discovery, detail or audit. The pilot CLI
retains its original handling.

Missing records from a bounded sweep carried no withdrawal decision. The
live windows confirmed no withdrawals. Figshare OAI's affirmative deleted
header and the distinction from absence passed fixtures. The observed
Zenodo Identify response had `deletedRecord=no`. Figshare advertised
`transient` and publication datestamps. Real deletion, restoration and
updated-metadata propagation remain unverified.

### Rights and field audit

- Zenodo completed 16 audits across eight windows. All 16 titles, source
  URLs and access indications matched REST. Ten license labels matched,
  two remained unknown and four differed between the observed OAI
  declaration and REST. Disagreements are reported as source evidence
  conflicts. In 11 audits REST supplied file bytes and formats absent
  from the harvested representation. The other five supplied no
  comparable file bytes or format evidence. All record-level byte sizes
  were unknown in the audit.
- Figshare attempted eight audits across three dated windows. Six completed
  with matching titles, public URLs, access, dataset bytes, file bytes
  and formats. Those six file-license declarations were unknown. Two
  audit requests returned HTTP 403. No more Figshare requests were made
  after the access gate and the requested ten successful audits were not
  reached.
- Public Figshare metadata and Zenodo metadata were retained under their
  CC0 policies, with Zenodo's email exception applied. A source declaration
  can be shown as record-level file-license evidence. It does not settle
  contested declarations or establish download availability.
  [Zenodo policy](https://about.zenodo.org/policies/) ·
  [Figshare policy](https://info.figshare.com/user-guide/figshare-policies/)

### Concentration and missingness

- Zenodo supplied 69.5% of the snapshot. Most published dates fell in
  2023–2026, with 199 published in 2024. The OAI boundaries describe
  metadata datestamps and can select earlier publications. The largest
  repeated creator name occurred on 30 records and the largest publisher
  label on 670. Account and depositor identifiers were omitted. Creator
  labels are a concentration proxy. 102 records supplied a language, of
  which 81 declared `eng`. 289 records supplied at least one topic tag.
- Figshare supplied 30.5%. The final cohort contains 190 records published
  in 2023, 72 in 2024 and 49 in 2026. 277 supplied creator names and the
  largest repeated name occurred on nine records. All 311 supplied tags.
  308 exposed at least one file. Leading declared formats include XLSX
  on 119 records, `text/plain` on 91, and ZIP on 48. Figshare supplied no
  retained language or license declaration on this snapshot.
- Zenodo access comprised 643 open, 62 restricted and five embargoed
  records. Figshare had 307 open, one embargoed, one external and two
  metadata-only records. Dataset-level bytes are supplied for all 311
  Figshare identities and unknown for all 710 Zenodo identities.
  Structured row count, task and modality remain unknown throughout.
  Topic, year, creator, publisher, access, format and missing-field
  counts are retained in the [sanitized catalog manifest](../.local/phase2b-manifest.json).

## Real CPU retrieval and embedding measurements

The 21 development queries used one reconciled 1,021-record catalog.
Each ranker ran two warm-up passes per mode, then eight measured passes
per mode. Each row in the following table summarizes 168 serial and 168
four-worker requests. Result depth was 10, and no-match counts were the
same in both modes. Measurements cover the local service functions with
connection acquisition, encoding when applicable, SQL, and response model
materialization. No HTTP timings were collected. The measurement used the
local PostgreSQL and model caches after warm-up.

| Ranker | Serial p50/p95 ms | Four-worker p50/p95 ms | Four-worker q/s | Returned rows per mode | No results per mode | Errors |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Substring | 10.724 / 21.529 | 11.955 / 23.710 | 328.53 | 712 | 40/168 | 0 |
| Full-text | 0.930 / 11.960 | 1.170 / 13.466 | 898.82 | 648 | 48/168 | 0 |
| Exact semantic | 34.718 / 36.010 | 38.790 / 44.062 | 138.27 | 1,304 | 16/168 | 0 |
| Hybrid RRF | 100.975 / 105.919 | 109.665 / 115.948 | 55.23 | 1,304 | 16/168 | 0 |

Each semantic or hybrid mode encoded 112 of 168 queries. Identifier and
browse paths bypassed encoding. Serial encoding p50/p95 was 1.261/1.524 ms
for semantic and 1.271/1.527 ms for hybrid. Four-worker encoding p50/p95
was 1.499/2.112 ms and 1.458/2.052 ms, respectively. Model initialization
was 0.079 s before the benchmark. Peak benchmark RSS was 279 MiB. The
vector table used 2,097,152 bytes on disk and the vector primary key used
147,456 bytes. Total vector relation storage was 2,285,568 bytes. The
full-text GIN index used 1,064,960 bytes and the revision heap used
1,482,752 bytes. The [benchmark artifact](../.local/phase2b-benchmark.json)
contains candidate overlaps, query plans, memory and all measured modes.

MiniLM came from the Apache-2.0 model repository at revision
`1110a243fdf4706b3f48f1d95db1a4f5529b4d41`. The local loader verified
the pinned ONNX artifact and tokenizer, used CPU mean pooling with
attention masking and L2 normalization, and truncated to 256 tokens.
All 1,021 documents were encoded at 76.02 documents/s (13.430 s, 777 MiB
peak process RSS). An unchanged rerun wrote zero vectors. In a separately
named scratch copy, a 20-revision changed batch took 0.295 s compared with
13.043 s for rebuilding the same 1,021-document catalog. Both used one
warmed session and batches of 24. The changed vectors agreed exactly in
the two runs. The [embedding trial](../.local/phase2b-embedding-trial.json)
records per-run memory, rates and timing.
[Model card](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) ·
[Pinned upstream revision](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/1110a243fdf4706b3f48f1d95db1a4f5529b4d41)

The experimental configuration uses exact cosine and RRF with two
100-candidate inputs and `k=60`. On development queries alone, reducing
depth to 20 changed five top-10 orders. Setting `k=20` changed two. We kept
100 for greater candidate coverage and 60 as the published baseline
convention. This sensitivity check estimates ranking variability. No
human relevance measurements or held-out tuning were performed.
[pgvector exact search](https://github.com/pgvector/pgvector#exact-search) ·
[Original RRF paper](https://doi.org/10.1145/1571941.1572114)

## Annotation preparation

The original 16 Phase 2A queries remain versioned. Phase 2B used 21
development probes and 20 separately grouped proposed held-out intents.
The catalog, model, parameters, both workloads, and development benchmark
were hashed before generating held-out pools. Each query uses the
deduplicated union of the first ten candidates from all four rankers.
Candidate order uses seed 28062026 for development and 28062027 for
held-out. Independent steps checked known source IDs or scanned eligible
titles directly against authored terms. Eleven held-out candidate/query
pairs were independently identified. Three were outside the ranker pool.

| Packet | Queries | Candidate rows | No-candidate queries | Estimated minutes per reviewer |
| --- | ---: | ---: | ---: | ---: |
| [Development blind CSV](../.local/phase2b-annotation/review/development-blind.csv) | 21 | 210 | 2 | 220–325 |
| [Held-out blind CSV](../.local/phase2b-annotation/review/heldout-blind.csv) | 20 | 184 | 0 | 194–286 |

Both CSVs passed UTF-8 round-trip validation, duplicate checks and
split-isolation checks. Grades, constraint compliance and reviewer notes
are empty. A local email-pattern scan found zero matches in retained canonical
rows, evidence, the frozen manifest or the two reviewer CSVs. See the [annotation guide](PHASE2B-ANNOTATION.md). The
[private provenance folder](../.local/phase2b-annotation/private) belongs
with the evaluator, separate from the reviewer CSV. Relevance scores,
comparisons and conclusions remain pending human judgments.

## Reproduction and exit results

The Phase 2A service still held a database connection. An initial template
copy attempt exited 1. A logical backup and restore then copied its 79
records without stopping the existing service. The copy and fresh
`datafinder_phase2b_clean` database upgraded to Alembic `0003`, with
no schema drift. Phase 1 stayed at `0001` and Phase 2A stayed at `0002`.
The original manifest and benchmark SHA-256 checks matched their
pre-change values.

```sh
PG=/opt/homebrew/opt/postgresql@17/bin
"$PG/createdb" -h "$PWD/.local" -p 55439 -U datafinder datafinder_phase2b
"$PG/pg_dump" -Fc -h "$PWD/.local" -p 55439 -U datafinder -d datafinder_phase2a -f .local/phase2a-copy-for-2b.dump
"$PG/pg_restore" --exit-on-error -h "$PWD/.local" -p 55439 -U datafinder -d datafinder_phase2b .local/phase2a-copy-for-2b.dump
for name in datafinder_phase2b_clean datafinder_phase2b; do
  export DATAFINDER_DATABASE_URL="postgresql+psycopg://datafinder@/$name?host=$PWD/.local&port=55439"
  uv run --offline --no-sync alembic upgrade head
  uv run --offline --no-sync alembic current
  uv run --offline --no-sync alembic check
done
```

| Command or scope | Exit and result |
| --- | --- |
| `uv sync --python 3.12 --extra semantic` and `uv lock --check --python 3.12` | 0, pinned dependencies installed and lock verified |
| `uv run --offline --no-sync python -m datafinder.encoder --download` | 0, verified pinned model and tokenizer digests |
| `uv run --offline --no-sync python -m datafinder.harvest zenodo --live` | 0, 540 accepted across six initial windows |
| `uv run --offline --no-sync python -m datafinder.harvest figshare --live` | 143, stopped with SIGTERM during the second window. The journal and outcomes were retained. |
| `uv run --offline --no-sync python -m datafinder.harvest figshare --live --figshare-rest` | 1, three windows completed and three received 403 under the original stop implementation |
| `uv run --offline --no-sync python -m datafinder.harvest zenodo --live --window 2022-06-01 --window 2024-11-01` | 0, 140 additional identities |
| `uv run --offline --no-sync python -m datafinder.freeze` | 0, 1,021 current revisions and 79 pilot hashes reconciled |
| `uv run --offline --no-sync python -m datafinder.embeddings --output .local/phase2b-embedding-full.json` | 0, 1,021 writes. The same command using `.local/phase2b-embedding-replay.json` exited 0 and wrote none. |
| `uv run --offline --no-sync python -m datafinder.benchmark --semantic --catalog-manifest .local/phase2b-manifest.json --queries benchmarks/phase2b-dev-v1.json --output .local/phase2b-benchmark.json` | 0, 1,344 measured queries and zero failures |
| `uv run --offline --no-sync python -m datafinder.annotation freeze` and `uv run --offline --no-sync python -m datafinder.annotation generate` | 0 each, frozen ranking and two validated CSVs |
| `uv run --offline --no-sync python -m datafinder.embedding_trial` with the URL set to `datafinder_phase2b_compare` | 0, 20 changed records versus entire rebuild. Scratch database was created with `createdb -T datafinder_phase2b datafinder_phase2b_compare` on the same socket. |
| `uv sync --offline --locked --python 3.12` in `.local/phase2b-fixture-venv` and `uv run --offline --no-sync python -m pytest -q` | 0, 57 tests passed without the ONNX or tokenizer packages. Starlette emitted a test-client deprecation warning. |
| `uvx --offline --from ruff==0.15.5 ruff check datafinder migrations tests` and `uvx --offline --from ruff==0.15.5 ruff format --check datafinder migrations tests` | 0 each, lint and format passed |
| `uv run --offline --no-sync python -m compileall -q datafinder migrations tests` | 0 |
| `npm --prefix frontend run lint`, `npm --prefix frontend run typecheck` and `npm --prefix frontend run build` | 0 each |
| `docker compose version` | 127, `zsh: command not found: docker`. No compatible runtime was installed. Hosted CI was not run. |

The offline suite uses the separate `datafinder_phase1_test` database URL
and isolated schemas. It covers Phase 1 and 2A behavior, expired OAI token
replay, XML bounds, tenant exclusions, denial stops, confirmed withdrawal
versus absence, stale embeddings, incremental writes, exact cosine,
deterministic RRF, filter gates, disabled modes, and CSV validation.

The synthetic browser path runs `tests.experimental_app:app` on port 8921
with the fixture encoder and seeded disposable browser database. The real
path runs `DATAFINDER_SEMANTIC=1 uv run --offline --no-sync uvicorn datafinder.api:app --host 127.0.0.1 --port 8920`.
Run `npm --prefix frontend run test:browser` with
`DATAFINDER_CHROME_CHANNEL=chrome` and `DATAFINDER_EXPERIMENTAL_SMOKE=1`.
Use `DATAFINDER_API_ORIGIN=http://127.0.0.1:8921 DATAFINDER_WEB_PORT=3201`
for the fixture. The fixture browser run exited 0 with three tests passed.
For the real catalog, use
`DATAFINDER_API_ORIGIN=http://127.0.0.1:8920 DATAFINDER_WEB_PORT=3200 DATAFINDER_REAL_SMOKE=1 DATAFINDER_PHASE2B_SMOKE=1`.
The real browser run exited 0 with three tests passed. It verified the original
Figshare link, empty results, strict and include-unknown license filtering, and
selection of semantic and hybrid modes. The local API independently returned
710 Zenodo and 311 Figshare matches with both experimental modes enabled.

## Implementation files

- Expansion and accounting changes are in `datafinder/harvest.py`,
  `datafinder/freeze.py`, `datafinder/providers.py`, `datafinder/ingest.py`,
  `datafinder/schema.py` and migration `0003_expansion_embeddings.py`.
- Retrieval and measurements are in `datafinder/encoder.py`,
  `datafinder/embeddings.py`, `datafinder/vector_query.py`,
  `datafinder/catalog.py`, `datafinder/api.py`, `datafinder/benchmark.py`
  and `datafinder/embedding_trial.py`. Pinned Python dependencies are in
  `pyproject.toml` and `uv.lock`.
- Annotation and UI changes are in `datafinder/annotation.py`, the
  `benchmarks/phase2b-*.json` files, `frontend/app/{catalog,labels,page}`,
  `frontend/tests/catalog.spec.ts`, the focused Python test modules and the
  existing fixture workflow. Setup and contract changes are in
  `README.md`, `.env.example` and the Phase 2B documentation.
