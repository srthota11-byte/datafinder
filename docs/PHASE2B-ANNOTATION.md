# DataFinder relevance annotation guide

Use the blind CSV for the assigned split. Keep the original CSV and save
judgments to a new copy. The query and reviewer hint define the intended
task. Candidate order is randomized. The private rank provenance is for the
person evaluating the completed judgments after annotation.

## Relevance grades

| Grade | Meaning |
| --- | --- |
| 3 | Directly satisfies the query with clear evidence in the title, metadata, description, or cited public record. For a known item, this is the requested item and version when specified. |
| 2 | Substantially relevant. It would help answer the query but provides only part of the requested context, data, population, geography, or version. |
| 1 | Related background or a plausible lead with weak evidence that the actual dataset serves the query. |
| 0 | Irrelevant, a misleading match, or a different item with no useful connection to the intent. |
| unjudged | Leave the grade blank when skipping the row. Use the reviewer note if the evidence is insufficient or the task is unclear. |

Grade topical or known-item relevance first. Evaluate the requested metadata
constraints independently in `constraint_compliance`. Use `yes`, `no`,
`unknown`, or `not_applicable`. Multiple constraints need all affirmative
evidence for `yes`. A known failing constraint gives `no`. If none fails and
at least one is unresolved, use `unknown`. Explain individual constraints in
reviewer notes when they differ. An include-unknown search can legitimately
return a candidate with unresolved constraints.

For example, a relevant spreadsheet with no dataset-level size can receive
grade 3 and constraint compliance `unknown` for a size cap. A relevant
record with reported size above the cap can receive grade 3 and compliance
`no`. A public record with a metadata CC0 reuse basis and no file license
declaration has unknown license compliance if the query requires CC BY 4.0.
Use declared file format, dataset byte size and reported file access as
distinct evidence. Do not open or download dataset files.

## Packet conventions

`[Excerpt]` marks a description limited to the first 1,600 characters. The
source link is the public record landing page. A leading apostrophe may be
present to ensure spreadsheet software treats the cell as text. Open the CSV
as UTF-8, import IDs and notes as text, and retain the header row. Query
groups are disjoint across splits. Review the development set for calibration
before separately judging the held-out set. The packet estimate uses 60–90
seconds per candidate and a ten-minute calibration per split. A pool of
four rankers and a few independently selected candidates is still incomplete
evidence about the catalog.

The development file includes functional controls for browsing, fabricated
tokens, absent IDs and stop-word behavior. These controls can be left
unjudged when calibrating the relevance rubric. The proposed held-out file
contains topic, known-item, paraphrase, exact terminology, ambiguity and
constraint intents with dedicated review hints.
