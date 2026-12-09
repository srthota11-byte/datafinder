# Phase 4B preview

The [captioned walkthrough](https://github.com/srthota11-byte/datafinder/releases/tag/v0.1.0-preview) shows the four-record read-only demo. The product catalog has 1,022 records, the frozen retrieval
corpus has 1,021 records, and the demo subset has four. Its six precomputed
profile summaries all come from Zenodo. The demo server performs no
acquisition or parsing. Full-text remains the default and human relevance
remains pending until separately supplied judgments are scored.

## Reproduce from the candidate revision

Check out the recorded candidate SHA in an empty directory. Use the
[local stack guide](LOCAL-STACK.md) to build and smoke-test the clean synthetic
fixture with Compose or with native PostgreSQL. Set Chrome's channel only
when using an installed Chrome. Use the same SHA for the hosted checks
after a repository is authorized.

```sh
uv sync --locked --python 3.12
uv run --offline --no-sync python -m pytest -q
npm --prefix frontend ci
npm --prefix frontend run lint
npm --prefix frontend run typecheck
NEXT_TELEMETRY_DISABLED=1 DATAFINDER_STANDALONE=1 npm --prefix frontend run build
```

Set `DATAFINDER_TEST_DATABASE_URL` to a dedicated PostgreSQL test database
ending in `_test` to exercise the full Python suite. Use
`DATAFINDER_EXTERNAL_WEB=1` with the standalone server and the smoke flags in
the stack guide. The clean fixture requires no real catalog, provider calls
or encoder download. Under the authorized evaluation workspace, restore the
sealed workload and original ignored artifacts and run
`uv run --offline --no-sync python -m datafinder.evaluation --verify-only`.
Keep the labeled CSV, packet and provenance out of the release tree.

Follow [the reviewed demo procedure](DEMO.md) to reproduce the real
read-only demo from a private Phase 4A product copy. Use another database or
native cluster if the original demo database already exists. Point the
standalone frontend to the demo reader API, then record with the bundled
Playwright script. The script uses a fresh browser context, limits browser
requests to the local demo, and verifies the actual attachment and copied
loader text before finishing.

```sh
export DATAFINDER_DEMO_ORIGIN=http://127.0.0.1:3460
export DATAFINDER_RECORDING_DIR="$PWD/.local/phase4b/media"
(cd frontend && npx --no-install playwright install ffmpeg)
node frontend/scripts/record-demo.mjs
ffmpeg -i "$DATAFINDER_RECORDING_DIR/phase4b-screen.webm" -an -c:v libx264 -crf 17 -preset medium -pix_fmt yuv420p -movflags +faststart "$DATAFINDER_RECORDING_DIR/DataFinder-Phase4B-demo.mp4"
ffprobe -v error -show_format -show_streams "$DATAFINDER_RECORDING_DIR/DataFinder-Phase4B-demo.mp4"
ffmpeg -v error -i "$DATAFINDER_RECORDING_DIR/DataFinder-Phase4B-demo.mp4" -f null -
```

Retain the prior database and named volumes. For rollback, start the
previous verified build with its existing database. After migrations,
restore the pre-change custom-format backup into a separate database,
verify its revision and read endpoints, and switch the app to that
database. The stack guide documents the schema downgrade caveat for
loader grants. A Compose stop or down without volume deletion preserves
the named volume.

## Hosted database connection

The hosted read-only demo uses `DATAFINDER_DATABASE_URL` as a production
Vercel secret with a catalog reader role and `sslmode=verify-full`. Supply
the provider's CA certificate as `DATAFINDER_DATABASE_CA_PEM`. The FastAPI
service holds the certificate in a temporary private file for the lifetime
of its database engine. Import and migration credentials stay outside Vercel.

## Rights and publication decisions

| Material | Release basis and status |
| --- | --- |
| DataFinder source and project documentation | Published under the [MIT License](../LICENSE). |
| Zenodo public record metadata shown in the recording | The reviewed subset uses public bibliographic fields and excludes email addresses. Zenodo applies CC0 to metadata apart from email. [Zenodo metadata policy](https://about.zenodo.org/policies/) |
| Public Figshare record metadata shown in the recording | The selected record is on public figshare.com. Figshare applies CC0 to this metadata. The underlying file license remains unknown in this snapshot. [Figshare metadata policy](https://info.figshare.com/user-guide/figshare-policies/) |
| Six Zenodo file-level summaries and generated loaders | The named versioned files have CC BY 4.0 declarations and documented attribution, including upstream credits for the Arctic files. The recording shows the derived measurements and checksum flow. [File and version review](PHASE3B-REPORT.md#approved-real-files) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| Model and dependencies | The pinned MiniLM model repository declares Apache-2.0. Model files are excluded. Runtime and development packages keep their original terms. Binary redistribution would require checking complete license and notice obligations across the runtime packages, model artifacts and base images. [Pinned MiniLM model](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/1110a243fdf4706b3f48f1d95db1a4f5529b4d41) |
| Demo recording, JSON and import snapshot | The public preview includes the captioned recording of the reviewed subset and derived observations. The JSON export and demo import snapshot stay local. |
| Full product snapshot, raw data, model weights and container images | Excluded from this candidate's source tree and outside its publication scope. |

The public GitHub preview at `srthota11-byte/datafinder` includes source,
documentation, and the captioned demo. Human relevance evaluation,
two-source profiling, and non-macOS worker isolation remain pending.
