# Phase 2A catalog API

The FastAPI service is read-only. It exposes only Phase 1's eligible public
metadata. The Next.js server calls the API origin configured in
`DATAFINDER_API_ORIGIN` (default `http://127.0.0.1:8000`). Browser requests
are same-origin to Next.js. The API does not enable CORS. Both services bind to
loopback in this workflow.

| GET endpoint | Result |
| --- | --- |
| `/health` | `{"status":"ok"}` if PostgreSQL answers a lightweight probe |
| `/v1/datasets` | `items`, total matching count, 1-based page and page size |
| `/v1/datasets/{source}/{source_id}` | Public metadata for the current eligible revision, or 404 |
| `/docs` | OpenAPI contract with field types, bounds and enums |

Search and detail return provider, source ID and safe landing URL, title,
description, published date and precision, source-reported access, metadata
reuse, declared file license evidence, record-level bytes and declared formats.
Details add creators, publisher, version, approved DOI/concept identifiers,
tags, subjects, documentation signals and eligible file metadata. Row count,
modality and task can appear as unknown. Revision payloads, evidence, download
locators and ingestion state are outside this contract. Metadata reuse,
file-license evidence, and reported file access are separate fields. File
rows and bytes have file scope. Search bytes and size sorting have dataset scope.

| Parameter | Behavior |
| --- | --- |
| `q` | At most 200 characters. Trimmed. Omitted and whitespace-only queries browse eligible records. |
| `ranker` | `fts` (default) or `substring`. Both search title, tags, subjects and description. |
| `source` | `zenodo`, `figshare`. |
| `access` | `open`, `restricted`, `closed`, `embargoed`, `metadata_only`, `external`, or `unknown`. |
| `license` | Reviewed IDs `CC0-1.0`, `CC-BY-4.0`, `CC-BY-SA-4.0`, `MIT`, `Apache-2.0`. This is an exact map of selected provider labels. An unreviewed label is displayed as declared and leaves the mapping unresolved. No defaults or license rights are inferred. |
| `format` | Case-insensitive exact provider-declared format, with no suffix or cross-vocabulary guessing. `text/csv` and `csv` are separate values. A record matches if any eligible file declares a requested format. Empty, `undefined` and `unknown` are absent format evidence. |
| `max_bytes` | Inclusive dataset-level maximum, integer from 0 through signed 64-bit maximum. No sum or inference from file sizes. |
| `include_unknown` | Repeat `access`, `license`, `format` or `size` to permit unresolved evidence for the corresponding selected criterion. Returns each admitted criterion in `unknown_filters`. No effect for a criterion without a selection. |
| `sort` | `relevance` (default), `title`, `size_asc` or `size_desc`. Both size orders place missing values last. |
| `page`, `page_size` | Page 1–1,000 (default 1), size 1–50 (default 15). |

Values repeated within one categorical filter are ORed. Different filters are
ANDed. The browser pilot exposes one value per categorical filter. By
default, unsupported evidence fails the criterion. Include-unknown admits
missing or unmapped evidence only and excludes known incompatible values.
A dataset with known formats but no selected format is a known nonmatch,
even when some files lack formats. Set `access=unknown` directly to request
unknown access. Pagination ties use source and the source-ID string, after
lowercase title for relevance ties. Missing ranking scores are null. Total
count uses the same SQL snapshot as the page.

A bare positive numeric ID of up to 20 digits is an exact source ID search
across both sources, with optional source filter. An exact primary or concept
DOI matches case-insensitively whether entered bare, prefixed by `doi:` or
through a `doi.org` URL. Related-resource DOI metadata is displayed only.
Identifier lookups bypass lexical ranking and receive score 1.0 and the
corresponding field name. Both still honor all filters.

Substring matching uses literal `strpos` with PostgreSQL’s built-in Unicode
case mapping (`pg_catalog.pg_c_utf8`) on text and
space-joined tags and subjects. A percent or underscore is literal. Scores
sum 8 for title, 4 each for tag and subject, and 1 for description on a field
match. FTS uses explicit `pg_catalog.english`, `plainto_tsquery` (all retained
lexemes) and `ts_rank` with title A, tags/subjects B, and description D. FTS
stop-word-only queries return zero results. Substring treats those words
literally. Match fields for FTS indicate where at least one query lexeme
occurred. Scores are ranking metadata with no shared scale or relevance
interpretation.

## PostgreSQL implementation

Migration `0002` adds a stored generated tsvector and its GIN index. PostgreSQL
maintains the vector for writes, including new Phase 1 revisions. A correlated
anti-join on `(dataset_id, ordinal)` excludes any row with a higher ordinal.
An old value cannot make a superseded revision visible when the newest
revision has changed or fails eligibility. Both rankers share this condition,
the rights and source URL gates, the file join, filter predicates and SQL
sorting. Input is bound separately from SQL and the sort string comes from an
enum. Queries run in a PostgreSQL read-only transaction.

[PostgreSQL 17 text search indexes](https://www.postgresql.org/docs/17/textsearch-tables.html) ·
[PostgreSQL 17 parsing and ranking](https://www.postgresql.org/docs/17/textsearch-controls.html)

## Phase 2B experimental rankers

`GET /v1/capabilities` lists `semantic` and `hybrid` only when enabled with an
available local encoder and at least one current eligible embedding. The
existing `ranker` search parameter accepts both names. The omission default
remains `fts`. Blank queries browse and exact identifiers use the existing
rules independently of experimental availability. A nonempty experimental
text query returns a 503 when an active local encoder or its current vectors
are unavailable. Lexical modes remain available. A partial index omits
missing or stale vectors in semantic search. Hybrid can still use their
eligible full-text matches.

Exact cosine uses pgvector's distance operator with no approximate index.
The current revision, encoder key, verified model revision and recipe input
hash must agree. Filter eligibility is shared with the lexical paths and
applied before selecting candidates. Semantic results are the first 100 of
the exact distance ordering, with source and ID as stable candidate ties.
Hybrid forms the union of the first 100 full-text results and exact semantic
results, then sums equal-weight reciprocal ranks with `k=60`. A missing
component contributes zero. Source and ID break component ties. Page and
total describe the bounded candidate set, including the union for hybrid.
The existing final sort options apply to that set. A match-evidence value
of `embedding_similarity` identifies a semantic contribution. The semantic
score is one minus cosine distance and the hybrid score is reciprocal rank
fusion. They have separate scales.

Documents are the eligible title, comma-separated tags, comma-separated
subjects and description, each on its own line. Queries are the trimmed
search text, encoded without an added instruction. MiniLM runs on CPU from
the pinned ONNX and BERT tokenizer artifacts. The tokenizer truncates to
256 tokens including special tokens; batches use dynamic padding, attention
mask mean pooling, and L2 normalization. Output has 384 dimensions.
Current vectors are written in restartable batches. A missing vector has no
effect on catalog rights or lexical eligibility.

[MiniLM model card](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) ·
[pgvector exact search](https://github.com/pgvector/pgvector#exact-search) ·
[Reciprocal rank fusion](https://doi.org/10.1145/1571941.1572114)

## Phase 3A license evidence and file profiles

Details include `file_license_status`. A mapped declaration with no unresolved
audit is `declared`; missing or unfamiliar declarations remain `unknown` or
`unmapped`. Current revision audits can mark evidence `unresolved`,
`non_comparable`, or `confirmed_contradiction`. Only an explicit confirmation
can establish the last status. A recorded label mismatch alone is unresolved.
The stored source label remains visible. Strict license matching requires a
comparable reviewed declaration and all four rankers use the same SQL.
Include-unknown admits unresolved, non-comparable and contradictory
declarations as unknown evidence and marks the license criterion. Older
audits never change a new revision's filter eligibility.

The frozen Phase 2B benchmark and annotation packet record Phase 2B behavior.
Subsequent public benchmarks should report the Phase 3A license policy and
use a separately versioned experiment and pool.

The [file profile contract](FILE-PROFILES.md) describes the read-only
`/v1/datasets/{source}/{source_id}/profiles` endpoint and scope/status values.

## Phase 3B portability

`GET /v1/portability` accepts a required `left` and optional `right` in
`provider:source_record_id` form, with optional `left_file` and `right_file`
selectors. Invalid identities, duplicate record choices, and a second file
without a second record return HTTP 422. The web comparison uses these same
parameters. The web `/export` route serves the JSON as an attachment.

The response has `schema_version: 1`, a `kind` of `dataset` or `comparison`,
and the ordered `records` array. Each side has its requested identity, an
availability status, catalog detail when eligible, and a profile selection.
`missing` marks a record without profile evidence and `file_unavailable`
marks a requested file outside the report projection. Stale and failed
selections carry their status without current measurements. Each side uses
the same current revision and profile eligibility rules as the details page.

Declared dataset size, selected file bytes, declared Parquet rows, and
observed rows are separate fields. Observed rows are the denominator for
profile fractions. Prefix measurements cover the beginning of the file and
include the scope and limitations of that scan. An unknown measurement is
`null`, and a measured zero remains zero.

The typed export includes safe public metadata and disclosure-filtered
profile evidence. It excludes source payloads, internal paths and IDs used
for persistence, acquisition URLs, raw rows and suppressed values. A
`verified_local_file` recipe requires matching current file identity,
revision, digest and completed attempt, plus reviewed license, public
version record and recorded attribution. The code checks both size and
SHA-256 before parsing and reproduces the selected profile scope. Use the
source landing page to obtain the file. Server acquisition runs from the
operator CLI.
