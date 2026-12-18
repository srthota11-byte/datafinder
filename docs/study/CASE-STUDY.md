# Can first-time DataFinder visitors choose a dataset they can use?

DataFinder helps people choose research data with evidence about provenance, licensing, and how much of a file was measured. This evaluation covers the local first-visit build `229df40`. At the time of testing, the public homepage still served the earlier experience. The first-visit build was available for a controlled preview.

## What we tested

- **Retrieval** used the frozen 1,021-record Phase 2B catalog, 20 held-out queries, and the original 184 candidate judgments roster. Full-text, semantic, and hybrid used the same snapshot, filters, and top-10 cutoff. All ten sealed fingerprints matched. The exact-ID and DOI controls both returned their target in each mode.
- **First-visit workflow** used a separate 75-record public-release rehearsal with six measured file profiles. Automated checks on clean browser sessions at 1440 px and 390 px completed the three moderator tasks. They found the licensed event dataset, compared a full CSV scan and a Parquet prefix sample, and downloaded JSON with the displayed records and files. The unknown-license diagnostic page displayed the expected missing evidence. Human sessions completed **0 of 5**.

## What the evidence shows

| Retrieval mode | Top-10 slots returned across 20 queries | Human coverage | nDCG@10 | Mechanically confirmed constrained returns | Local p50 / p95 |
| --- | ---: | ---: | --- | ---: | ---: |
| Full-text | 8 | 0/8 | Pending | 2/2 | 1.55 / 3.91 ms |
| Semantic | 178 | 0/178 | Pending | 36/36 | 38.79 / 44.18 ms |
| Hybrid | 178 | 0/178 | Pending | 36/36 | 114.24 / 134.68 ms |

Timings cover 100 warm serial service calls per ranker on the same Apple Silicon machine using PostgreSQL 17.12 and the pinned all-MiniLM-L6-v2 encoder. They include query encoding when used, database work and result construction. HTTP, browser rendering, and model startup are outside the timer. All 300 calls reproduced the frozen result order and completed without errors. Mechanical checks used the packet's structured source, access, format, license and size evidence. The constrained-return column counts only returned records on the four constrained queries. Independent human constraint labels remain blank.

The larger candidate lists show a difference in retrieval depth on this workload. Relevance, choice quality, task time, and understanding of scan scope and unknown licenses await human observations. Full-text remains the public default.

## Design change and follow-up

The earlier signed-out audit found a working sample comparison that was absent from the homepage. The first-visit build puts **Try a dataset comparison** directly below search and previews the full-file versus prefix distinction. The browser checks confirmed that the link was in view at both widths and delivered the expected export. The planned five-person study will show whether first-time visitors can find and choose datasets on their own. Session observations will determine the next focused change and its retest.

[Five-person study protocol](FIRST-VISIT-PROTOCOL.md) · [Blinded reviewer calibration](REVIEWER-CALIBRATION.md) · [Frozen scoring method](../EVALUATION.md)

## Reproduce the measurements

With the sealed files available, restore the existing Phase 2B backup to a disposable PostgreSQL database and apply the checkout's migrations. Set `DATAFINDER_DATABASE_URL` to that local copy. Install the pinned optional semantic dependencies and use the existing pinned encoder directory. Run the aggregate replay from this checkout.

```sh
export DATAFINDER_FROZEN_ROOT=/path/to/workspace-with-the-frozen-files
uv sync --locked --python 3.12 --extra semantic
uv run --offline --no-sync alembic upgrade head
PYTHONPATH=. uv run --offline --no-sync python scripts/measure_frozen_retrieval.py \
  --frozen-root "$DATAFINDER_FROZEN_ROOT" \
  --model-directory "$DATAFINDER_FROZEN_ROOT/.local/models/1110a243fdf4706b3f48f1d95db1a4f5529b4d41" \
  --output .local/first-visit-study/replay.json
```

For reviewer-supplied grades, add `--labels` pointing to a separate complete working roster under `.local/`. The script reports scores against the sealed ranks and checks the replay against them. Use an unused output filename for each run. A catalog with additional records needs a separate snapshot and judging packet.
