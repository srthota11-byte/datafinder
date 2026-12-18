# Independent relevance judgment protocol

The owner arranges two independent human reviewers. The study coordinator assigns R1 and R2, prepares separate blank copies of the original packets, and distributes only files from the review directory. Keep the rank-provenance files, candidate-by-ranker positions, replay output, and other reviewer's grades with the coordinator. Use the [original relevance rubric](../PHASE2B-ANNOTATION.md) throughout. Review public metadata landing pages where useful and avoid file downloads.

1. Start with the prepared eight-row `calibration.csv` or select two development rows each covering topical fit, known-item identification, a strict filter, and uncertain evidence. Use the same rows for both reviewers. Each reviewer works alone and records a provisional grade, constraint outcome and short reason. Leave a genuinely skipped grade blank.
2. Compare the development judgments during a ten-minute calibration. Resolve rubric disagreements with the metadata evidence and agree on a consistent treatment of partial matches, missing evidence, and versions. Use the rest of the development packet if needed. Development grades stay outside the held-out score.
3. Give each reviewer their own full 184-row held-out file after calibration. Keep ranker identities hidden. Ask each to grade the complete roster independently, preserving blank grades and constraint judgments when unresolved. Use the `reviewer_notes` field only for evidence, without names or contact details.
4. Freeze and retain both submitted copies. Report independent topical overlap, exact agreement among shared graded rows, and separate constraint agreement where both assigned a status. Where both skipped a row, keep it blank. For disagreements or singly graded rows, use a blinded adjudicator with the original metadata and both reasons. Record any unresolved outcome as blank. Save adjudication to a separate complete roster.
5. Run the frozen evaluator on independent copies and on the adjudicated roster once available. Compare the same rankers at depth 10, with paired uncertainty and coverage. Audit mechanical filter violations separately from human constraint compliance. Make reranking decisions from the development split. Keep full-text as the public default while collecting evidence.

Each reviewer should budget about **3–4½ hours** for the full held-out roster at 60–90 seconds per candidate. The coordinator may divide the workload into sittings while keeping both reviewers assigned the same roster. At 20 queries, interpret any differences as evidence about this frozen workload. [Evaluator instructions](../EVALUATION.md)

The prepared subset includes a metadata-only record. For that development row, also ask what would be needed to establish file reuse permission if a student wanted to reuse the file. This calibration probe stays outside the scoring roster.

## Prepare private copies

From the study checkout, point `DATAFINDER_FROZEN_ROOT` to the directory that contains the original sealed files.

```sh
export DATAFINDER_FROZEN_ROOT=/Users/suhasthota/Downloads/DataFinder
umask 077
for reviewer in R1 R2; do
  mkdir -p ".local/first-visit-study/review/${reviewer}"
  cp -n "${DATAFINDER_FROZEN_ROOT}/.local/phase2b-annotation/review/development-blind.csv" ".local/first-visit-study/review/${reviewer}/development.csv"
  cp -n "${DATAFINDER_FROZEN_ROOT}/.local/phase2b-annotation/review/heldout-blind.csv" ".local/first-visit-study/review/${reviewer}/heldout.csv"
done
```

The new measurement script can evaluate any of those copies with `--labels`. The frozen evaluator can also run in the original workspace against a separate owner-only copy stored under that workspace's `.local/` directory. Publication uses aggregate judgments and coverage.
