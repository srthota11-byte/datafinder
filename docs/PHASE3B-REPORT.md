# DataFinder Phase 3B local verification

December 7, 2026. The comparison, browser-local named collections, JSON
exports and verified Python loading flow ran locally at $0. The real cohort
contains six completed Zenodo files, including two full CSV scans and four
Parquet prefixes. Figshare has zero completed profiles in either format. The
two-source milestone remains open.

- [Real CSV and Parquet comparison](http://127.0.0.1:3400/compare?left=zenodo%3A8341366&right=zenodo%3A15388336&right_file=2d66dada-e9f4-4443-9396-2debdfce3af9)
- [Real comparison with a dataset lacking a profile](http://127.0.0.1:3400/compare?left=zenodo%3A8341366&right=figshare%3A33459775)
- [Comparison JSON](../.local/phase3b-comparison-v1.json) · [Dataset JSON](../.local/phase3b-dataset-8341366-v1.json) · [Comparison JSON with a missing profile](../.local/phase3b-no-profile-comparison-v1.json)
- [Verified CSV loader](../.local/phase3b-csv-loader.py) · [Verified Parquet loader](../.local/phase3b-parquet-loader.py)

## Catalog and freeze

The disposable `datafinder_phase3b` database was restored from Phase 3A at
migration `0004` with 1,021 current records, 1,021 vectors, and one profile
attempt. The restored database and a separate empty database migrated to
`0005`, and both passed Alembic's schema-drift check. Earlier databases
retained their observed migration versions and counts.

The Phase 2B freeze reconciled on provider, source ID, current ordinal, and
revision SHA-256 for all 1,021 entries in Phase 2B, Phase 3A and Phase 3B.
Before-and-after hashes matched for the manifest, benchmark, both blind CSVs,
both private provenance files, packet summary, and ranking freeze. The
product-only delta is Zenodo `15388336` at ordinal 1 and revision SHA-256
`4cc18b720c0590f6ca7f8252442ea8d914a9be140cd52fc058d6050af4a8b8f4`.
The existing canonical normalizer and rights rules accepted it, and the
existing MiniLM pipeline wrote its one current vector. Phase 3B has 1,022
eligible records and vectors, with 711 Zenodo and 311 Figshare records.
[Preservation and artifact hashes](../.local/phase3b-preservation.json) ·
[Product catalog delta](../.local/phase3b-catalog-delta.json) ·
[Embedding delta](../.local/phase3b-embedding-delta.json)

## Approved real files

The operator matched the named files and provider MD5s to the exact version
records and REST metadata before bounded acquisition. The approved manifest
records CC BY 4.0 declarations, public access, per-file approval notes,
exact version DOIs and creator or upstream attribution. The Pan-Arctic
Parquets credit Rasmussen, Markussen and Ditlevsen plus the corresponding
upstream provider listed below. The published documentation describes the
sources and credits. The JSON exports and generated snippets use the public
version landing page with a checksum-verified local file. The operator
acquisition route remains private to the CLI.
[Zenodo reuse policy](https://about.zenodo.org/policies/) ·
[CC BY 4.0 terms](https://creativecommons.org/licenses/by/4.0/) ·
[Pan-Arctic version record](https://zenodo.org/records/15388336) ·
[Data article and upstream references](https://www.nature.com/articles/s41597-025-05441-7) ·
[MET Norway licensing](https://www.met.no/en/free-meteorological-data/licensing-and-crediting) ·
[Approved file manifest](../.local/phase3b-approved-files.json) ·
[Candidate metadata evidence](../.local/phase3b-rights-probe.json) ·
[Arctic evidence](../.local/phase3b-arctic-file-evidence.json) ·
[NMI evidence](../.local/phase3b-nmi-file-evidence.json)

| File and version record | Exact provider file ID | Attribution |
| --- | --- | --- |
| [soilMoistureCPC_data.csv, v1](https://doi.org/10.5281/zenodo.8341366) | `9907f441-bffb-499d-839c-71f20a079655` | Danilo Couto de Souza and coauthors, SMAP and CPC |
| [RecTmean89LZ.CSV](https://doi.org/10.5281/zenodo.8337358) | `f4b70d4c-bb0f-4533-a993-6b553adbd6ea` | Guofu Deng, Mingqi Li, Wenzheng Nie and Xuemei Shao |
| [df_IARC_NGEE.parquet, v1](https://doi.org/10.5281/zenodo.15388336) | `2d66dada-e9f4-4443-9396-2debdfce3af9` | IARC and NGEE |
| [df_CALMAll.parquet, v1](https://doi.org/10.5281/zenodo.15388336) | `a3063279-9251-4889-ad5b-9af4246e9236` | CALM Network and Arctic Data Center |
| [df_NOAA.parquet, v1](https://doi.org/10.5281/zenodo.15388336) | `8f177007-2ebc-4622-a0ca-f5ecd4392018` | NOAA Global Monitoring Laboratory |
| [df_NMI.parquet, v1](https://doi.org/10.5281/zenodo.15388336) | `28d73b0d-3554-4211-9721-eb3e3bf2a109` | MET Norway |
| [Mega Master Flow BD and Dayton.csv](https://doi.org/10.5281/zenodo.7630412) | `9f1fcf9b-9dd8-4b42-bb3a-f728faac0837` | Ian M. Simpson |

The 669,079-byte hydrology CSV matched the provider checksum and failed at
the existing 64-column cap. It produced no measurements or loader. Its
SHA-256 is `bb8046d958a559df63943e4d2c5c524ead933e36ab678a56c556e17b62fa6f5c`.
Figshare's previously observed HTTP 403 and incomplete file rights evidence
still gate acquisition. The real browser run exercised a Figshare catalog
record with no profile. [Hydrology outcome](../.local/phase3b-zenodo-7630412-flow.json) ·
[Phase 3A Figshare gate](PHASE3A-REPORT.md)

| File and local evidence | File bytes | Scope | Observed rows × columns | Declared Parquet rows | Acquisition s | Parser s | Rows/s | Peak RSS MiB | Loader s |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [Soil CSV](../.local/phase3b-zenodo-8341366-soil-moisture-csv.json) | 1,690 | Full | 36 × 3 | — | 0.633 | 1.191 | 30 | 64.0 | 0.125 |
| [Tree CSV](../.local/phase3b-zenodo-8337358-tree-temp.json) | 4,105 | Full | 229 × 2 | — | 0.584 | 0.161 | 1,426 | 62.0 | 0.126 |
| [IARC/NGEE](../.local/phase3b-zenodo-15388336-iarc-ngee.json) | 531,736 | Prefix | 10,000 × 41 | 29,846 | 1.728 | 0.235 | 42,585 | 71.8 | 0.137 |
| [CALM](../.local/phase3b-zenodo-15388336-calm.json) | 3,359,478 | Prefix | 10,000 × 40 | 218,514 | 7.012 | 0.224 | 44,618 | 77.9 | 0.139 |
| [NOAA](../.local/phase3b-zenodo-15388336-noaa.json) | 5,954,177 | Prefix | 10,000 × 41 | 409,526 | 12.406 | 0.215 | 46,596 | 80.2 | 0.139 |
| [NMI](../.local/phase3b-zenodo-15388336-nmi.json) | 3,413,022 | Prefix | 10,000 × 41 | 412,774 | 6.868 | 0.201 | 49,823 | 76.8 | 0.132 |

The soil row retains the Phase 3A acquisition and parser measurements from
the cached report. Phase 3B reacquired the approved file, reproduced its
digest, and ran the generated loader against the staged file. All six
loaders ran in the bounded macOS network-denied worker and returned the
reported shape. Parser throughput includes worker startup. The measured
unit for file size is bytes. RSS in the table converts bytes to MiB. The
stored acquisition duration and parser duration describe separate
operations. Each Parquet profile covers a leading prefix and exposes its
observed denominator separately from the footer's declared row count.

| File | Provider MD5 | Verified SHA-256 |
| --- | --- | --- |
| Soil CSV | `d1b2441801d15a32eb23b20db77e4dcd` | `63e433427ff28185a68570b0c71986aa5366253ddce2e99ded24c2d717f472ee` |
| Tree CSV | `4b0f483fab3ddef378c92213079d30b4` | `c69c42ad6d7085e4627d887bacba59f747333eaffda526c5533d80857978aa26` |
| IARC/NGEE | `9de92e9702b8e5b8ee30f40e7b2c4019` | `08b16253eabf66de97bfb3647b0b85bc951c2e4af21741211afb927ed4d04623` |
| CALM | `333a8a452a6461de95ce6e5ba8c10f1d` | `96be46fcf5268cf8f991e21d25a6bf0ad1b36949d34ebb6735ea6acd4711e680` |
| NOAA | `e8a5a2f8fa29459ca39f054d23d66e88` | `a89eec1baa74d11cc0959085476a48a6e8c71850a65e4cda6b0d50e8f718cfbd` |
| NMI | `8bf444e698ca4e10de1985937abe7f69` | `0d4251fd1de606d1b0e159ce9a7cf61c0f8260dce462d4fc60274516c3de1396` |
| Hydrology CSV | `940e9137bf30f5f221d4bb7d38f01c92` | `bb8046d958a559df63943e4d2c5c524ead933e36ab678a56c556e17b62fa6f5c` |

## Commands and outcomes

Local macOS ARM64 used Python 3.12.14, PyArrow 26.0.1, PostgreSQL 17.12
with pgvector 0.8.2, Node 26.10.0, npm 11.19.1, Next.js 16.5.0 and Chrome
158.0.8127.108. Set the native socket URL from the workspace root.

```sh
PG=/opt/homebrew/opt/postgresql@17/bin
export PGHOST="$PWD/.local" PGPORT=55439 PGUSER=datafinder
"$PG/createdb" datafinder_phase3b
"$PG/pg_dump" -Fc -d datafinder_phase3a -f .local/phase3a-copy-for-3b.dump
"$PG/pg_restore" --exit-on-error -d datafinder_phase3b .local/phase3a-copy-for-3b.dump
"$PG/createdb" datafinder_phase3b_clean
for db in datafinder_phase3b datafinder_phase3b_clean; do
  export DATAFINDER_DATABASE_URL="postgresql+psycopg://datafinder@/$db?host=$PWD/.local&port=55439"
  uv run --offline --no-sync alembic upgrade head
  uv run --offline --no-sync alembic current
  uv run --offline --no-sync alembic check
done
```

Each database setup and migration command exited 0. Both checks reported
`0005 (head)` and no new upgrade operations.

```sh
export DATAFINDER_DATABASE_URL="postgresql+psycopg://datafinder@/datafinder_phase3b?host=$PWD/.local&port=55439"
uv run --offline --no-sync python -m datafinder.embeddings --output .local/phase3b-embedding-delta.json
for approval in zenodo-8341366-soil-moisture-csv zenodo-8337358-tree-temp zenodo-7630412-flow; do
  uv run --offline --no-sync python -m datafinder.profile_cli file --manifest .local/phase3b-approved-files.json --approved-file "$approval" --verify-loader --output ".local/phase3b-$approval.json"
done
for file in iarc-ngee calm noaa nmi; do
  approval="zenodo-15388336-$file"
  uv run --offline --no-sync python -m datafinder.profile_cli file --manifest .local/phase3b-approved-files.json --approved-file "$approval" --verify-loader --strategy prefix --rows 10000 --output ".local/phase3b-$approval.json"
done
```

Embeddings exited 0. Six file commands exited 0 and the hydrology CSV
exited 1 with `column_limit`.

```sh
export UV_PROJECT_ENVIRONMENT="$PWD/.local/phase3b-fixture-venv"
export DATAFINDER_TEST_DATABASE_URL="postgresql+psycopg://datafinder@/datafinder_phase1_test?host=$PWD/.local&port=55439"
uv sync --offline --locked --python 3.12
uv run --offline --no-sync python -c 'import importlib.util; assert importlib.util.find_spec("onnxruntime") is None'
uv run --offline --no-sync pytest -q

export NEXT_TELEMETRY_DISABLED=1
npm --prefix frontend run lint
npm --prefix frontend run typecheck
npm --prefix frontend run build
```

All six commands exited 0. The offline Python suite passed 79 tests with
one Starlette TestClient deprecation warning. The focused tests cover
invalid and duplicate record IDs, unavailable and missing sides, stale
profiles, full and prefix scopes, export fields, units and values, and
loader eligibility. The checksum test ran the code against approved
fixture bytes and a same-length mismatch, which failed before Arrow parsed
the file. The live site delivered three JSON attachments that passed typed
round trips. The soil and IARC versions, measured bytes, observed rows,
checksums and limitations survived. The exported no-profile side explicitly
returned `missing` with no loader.

```sh
curl -fsSG http://127.0.0.1:3400/export --data-urlencode left=zenodo:8341366 -o .local/phase3b-dataset-8341366-v1.json
curl -fsSG http://127.0.0.1:3400/export --data-urlencode left=zenodo:8341366 --data-urlencode right=zenodo:15388336 --data-urlencode right_file=2d66dada-e9f4-4443-9396-2debdfce3af9 -o .local/phase3b-comparison-v1.json
curl -fsSG http://127.0.0.1:3400/export --data-urlencode left=zenodo:8341366 --data-urlencode right=figshare:33459775 -o .local/phase3b-no-profile-comparison-v1.json
```

The three export commands exited 0. Ruff's basic Python checks and format
check exited 0. The broader lint configuration reported additional
diagnostics in existing modules.

```sh
uvx --offline ruff check --isolated --select E4,E7,E9,F datafinder migrations tests
uvx --offline ruff format --isolated --check datafinder migrations tests
```

```sh
"$PG/createdb" datafinder_phase3b_browser_test
export DATAFINDER_DATABASE_URL="postgresql+psycopg://datafinder@/datafinder_phase3b_browser_test?host=$PWD/.local&port=55439"
uv run --offline --no-sync alembic upgrade head
uv run --offline --no-sync python -m tests.catalog_fixture
uv run --offline --no-sync python -m tests.profile_fixture attach
uv run --offline --no-sync uvicorn tests.experimental_app:app --host 127.0.0.1 --port 8941
```

The fixture API uses a deterministic in-process encoder. Use the real API
from the README in a separate terminal. The final Chromium browser runs
used the installed Google Chrome channel.

```sh
export DATAFINDER_CHROME_CHANNEL=chrome NEXT_TELEMETRY_DISABLED=1
export DATAFINDER_EXPERIMENTAL_SMOKE=1 DATAFINDER_PROFILE_SMOKE=1 DATAFINDER_WORKSPACE_SMOKE=1
DATAFINDER_API_ORIGIN=http://127.0.0.1:8941 DATAFINDER_WEB_PORT=3401 npm --prefix frontend run test:browser -- --output ../.local/phase3b-fixture-browser
DATAFINDER_API_ORIGIN=http://127.0.0.1:8940 DATAFINDER_WEB_PORT=3400 DATAFINDER_REAL_SMOKE=1 DATAFINDER_PHASE2B_SMOKE=1 npm --prefix frontend run test:browser -- --output ../.local/phase3b-real-browser
```

Both final runs exited 0, with five tests passed on the fixture and five
on the real catalog. The workflow repaired obsolete browser storage,
created a named collection, saved two results, selected from search and
details with the keyboard, refreshed the collection, reopened a shareable
comparison, downloaded its JSON, checked 390 px layout, and removed a saved
record. It also checked duplicate record selection and kept a profiled
record usable beside an unavailable record. The real browser selected IARC
from four Parquet profiles, displayed both scope labels and two verified
loading snippets, and opened the separate no-profile comparison. An initial
fixture test reloaded before link navigation completed. The final test
waits for the collections URL before reloading.

`docker compose version` exited 127 because Docker was unavailable. Compose
runtime, hosted CI and non-macOS isolation remain unverified. The local
worker reported macOS network denial. The existing worker reports
`os_egress_unverified` when that isolation is unavailable.

## Changed files

- API, profile grants and exports are in `datafinder/api.py`,
  `datafinder/portability.py`, `datafinder/loading.py`,
  `datafinder/schema.py` and `migrations/versions/0005_profile_grants.py`.
- Operator acquisition, loader verification and the embedding copy guard are
  in `datafinder/profile_acquire.py`, `datafinder/profile_cli.py`,
  `datafinder/profile_runtime.py`, `datafinder/profile_worker.py` and
  `datafinder/embeddings.py`.
- Frontend workflow files include `frontend/app/collections/page.tsx`,
  `frontend/app/compare/page.tsx`, `frontend/app/export/route.ts`,
  `frontend/app/workspace.ts`, `frontend/app/workspace-client.tsx`,
  `frontend/app/loader-card.tsx`, `frontend/app/portability-view.tsx`,
  `frontend/app/catalog.ts`, `frontend/app/profile-section.tsx` and the
  existing search, detail, layout and stylesheet files.
- Verification is in `tests/test_portability.py`, `tests/test_postgres.py`,
  `frontend/tests/catalog.spec.ts` and `.github/workflows/phase1.yml`.
  Operator notes and the API contract are in the README and `docs/`.
