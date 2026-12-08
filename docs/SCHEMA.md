# Phase 1 schema and provenance

| Table | Purpose |
| --- | --- |
| `datasets` | Durable identity, unique on provider and source ID. Zenodo uses the specific record/version ID and preserves separate concept identifiers in observed metadata. Figshare uses the article ID and stores the source version as observed. Provider IDs remain strings. |
| `revisions` | Ordered observations with SHA-256, canonical metadata, mapping evidence and an observation timestamp. A repeated identical latest observation reuses its revision. A change creates the next ordinal, including a return to a previous value. |
| `revision_files` | Declared file properties linked to a revision with a foreign key. Name, format, byte size, row count and access may be unknown. |
| `ingestion_runs`, `checkpoints` | Immutable source/scope configuration, run state, request budget and the next page. |
| `outcomes` | One terminal result per listing position in each committed page. Accepted rows reference their observed revision. A transient failure leaves the current page eligible for replay. |
| `request_attempts` | Request attempts reserved durably before transmission, with operation, page, optional validated ID, timing and sanitized result code. An interrupted reservation may be unconfirmed and still consumes budget. |
| `field_audits` | Comparison statuses from fresh metadata for selected accepted revisions. |

Canonical metadata and the allowlisted evidence snapshot are JSONB. The
snapshot uses canonical field keys with the upstream field path and retained
sanitized value. It contains no raw payload. Records use publication, creation,
update and embargo-end dates when supplied. A date keeps the upstream value and
its original year, month, day or timestamp precision. Byte sizes are integers
and scoped to the individual file, or to the article when the provider declares
an article total. File listings may be limited. Row counts remain null without
a supported public declaration. Controlled fields for modality and task remain
null because these endpoints have no agreed public field for them. The
description is plain text. Documentation coverage means a declared README
filename was visible. File-format evidence comes from the provider file type
or MIME declaration. A filename alone supplies no format value.

Null means missing or unsupported. An empty list means the source represented
an empty or wholly filtered list. Access has an explicit `unknown` state and
keeps source declarations independently. An open indication reflects provider
metadata. No download is attempted. An unfamiliar license label survives
without assigning SPDX or another canonical license. Account IDs, arbitrary
custom fields, access reasons, internal and tenant fields, arbitrary links and
file download URLs are discarded. Free text drops HTML markup, URL attributes,
inline links, emails and labeled telephone contact details. Free-text scrubbing
is heuristic and should be reviewed against a wider corpus before publication.

The fingerprint includes the sanitized canonical payload and provider dates.
It excludes observation time, run configuration and evidence paths. Object keys
are serialized in sorted order, and mapped list fields are deterministically
sorted. Creator ordering is not available for citation rendering in Phase 1.
Keep the mapper version alongside any frozen manifest.

A source-scoped PostgreSQL session advisory lock serializes writers across all
scopes in the same database. Each successful page commits canonical changes,
outcomes and the next checkpoint in one transaction. Request reservations and
results commit separately so a restart cannot regain its budget. Retry delays
persist across resumes and scopes in that database. The adapter retries only
transient statuses or transport failures, up to two times after the first
attempt. It uses bounded exponential backoff and honors larger server delays by
pausing rather than sleeping inline for more than 30 seconds. Provider URLs
are constructed from fixed HTTPS destinations and validated IDs. Redirects
are rejected. Responses use an identity encoding, a 4 MiB byte limit, and
connect/read timeouts. A 25-second body deadline is checked at chunk
boundaries and can overrun by a socket read timeout.

## Representative public search response

The later API may expose rights-eligible public metadata after field-level
review. This example uses synthetic values. Keep provider attribution,
source metadata reuse, file license evidence and download access distinct.

```json
{
  "source": "zenodo",
  "source_record_id": "41001",
  "canonical_url": "https://zenodo.org/records/41001",
  "title": "Example river readings",
  "description": "Synthetic example of monthly flow measurements.",
  "creators": ["Example Research Group"],
  "publisher": null,
  "published": {"value": "2024-03", "precision": "month"},
  "source_version": "1",
  "identifiers": {"concept_record_id": "41000"},
  "tags": ["hydrology"],
  "subjects": null,
  "modality": null,
  "task": null,
  "size_bytes": null,
  "row_count": null,
  "metadata_reuse": "CC0-1.0",
  "file_license_evidence": {"label": "cc-by-4.0", "scope": "source record"},
  "access": "restricted",
  "documentation_signals": [],
  "files": null
}
```

Public responses should expose eligible file names, declared formats and byte
sizes only when the repository publicly exposes them and the metadata is
covered by its reuse policy. Keep allowlisted snapshots, private metadata,
request ledgers and credentials out of public responses.
