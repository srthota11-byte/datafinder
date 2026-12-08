# Frozen Phase 2B held-out evaluation

Run from the workspace root. The evaluator reads the saved top-10 ranks,
the blind roster, and the original manifests. It verifies the eight Phase 2B
artifacts and both query definitions against immutable expected SHA-256
digests before scoring. It requires neither a database nor an encoder.
A clean source checkout omits the sealed `benchmarks/phase2b-heldout-v1.json`
and the original ignored `.local/` artifacts. An authorized reviewer
reinstates the original files at those paths before running the evaluator.
Routine fixture tests use synthetic judgments.

```sh
uv run --offline --no-sync python -m datafinder.evaluation --verify-only
uv run --offline --no-sync python -m datafinder.evaluation
uv run --offline --no-sync python -m datafinder.evaluation --labels .local/heldout-user-labeled.csv > .local/phase4a-evaluation-aggregate.json
```

Use [the original annotation rubric](PHASE2B-ANNOTATION.md) and copy the
held-out CSV to the new file before editing. Keep every roster row and leave
skipped grades blank. The evaluator also accepts a CSV with only
`query_id,candidate_id,grade,constraint_compliance`, plus optional `split`
and `reviewer_notes` columns. An explicit split must say `heldout`. A blind
packet copy without the split column is identified by its complete, exact
held-out roster. The evaluator accepts reordered rows and columns and a
UTF-8 BOM. It rejects duplicate, missing, unknown, malformed and wrong-split
rows with exit 2. Use grades 0–3, blank or `unjudged`. Constrained rows
accept `yes`, `no`, `unknown` or blank. Unconstrained rows accept
`not_applicable` or blank. Do not send reviewer notes or the labeled roster
with public outputs.

The aggregate JSON is written to standard output. Paired query-level deltas
are written to the ignored `.local/phase4a-evaluation/paired-query-deltas.json`
with owner-only file permissions. The program returns 0 after a successful
hash check, pending report, or scoring run. When no label file is supplied,
the output reports 0 of 184 judged candidates and null relevance metrics.
The synthetic tests use invented queries and candidates.

| Metric | Definition | Eligible query |
| --- | --- | --- |
| **NDCG@10** | Sum of gains `2^grade − 1` discounted by `log2(rank + 1)`, divided by the ideal DCG at 10 from judged pool grades | Positive judged ideal gain |
| Precision@10 | Number of judged grade ≥2 hits in ranks 1–10 divided by 10, including short lists | At least one topical judgment |
| Judged-pool Recall@10 | Number of judged grade ≥2 hits in ranks 1–10 divided by the number of judged grade ≥2 rows in that query's pool | At least one judged grade ≥2 row |
| MRR@10 | Reciprocal rank of the first judged grade ≥2 hit, or zero when the ranker misses it | At least one judged grade ≥2 row |

Unjudged returns contribute zero gain and zero observed hits for the
formulas. Their status remains unjudged, and the observed unjudged rate
uses actual returned slots. Queries with no positive ideal gain are
excluded from NDCG and remain visible through coverage and query counts.
All metrics macro-average over their respective eligible queries. Saved
rank positions remain fixed even when a returned result is unjudged.
Target identity lookup counts are mechanical checks. The two exact
ID or DOI targets appeared at rank 1 for all four rankers. Separate
known-item and other-query metrics show the effect of including them.

Constraint counts cover returned results for queries with substantive
filters. Confirmed compliance, confirmed failure, explicit unknown
evidence, and blank constraint judgments remain distinct. Constraint
labels never alter a topical gain. Each ranker pair uses the intersection
of queries eligible for the given metric. The aggregate reports mean
paired delta, wins, ties and losses, and a percentile interval from 5,000
query-pair bootstrap draws using seed 42026. The interval is withheld when
fewer than two paired queries exist. With 20 queries, omitted judgments
and incomplete pooling, intervals describe uncertainty within this
experiment. They do not support a broad ranker superiority claim. The
frozen decision depth is 10. [NIST TREC evaluation overview](https://trec.nist.gov/pubs/trec30/papers/Overview-2021.pdf)
