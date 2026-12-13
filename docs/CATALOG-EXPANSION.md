# Path to a 1,000-record catalog

See the [five-source expansion report](CATALOG-EXPANSION-REPORT.md) for the later local import and review batch.

Phase 2A uses the 79-record pilot. Current ingestion still caps at five
listing pages and 120 HTTP attempts per source and scope. Expansion requires
a separate ingestion milestone.

## Zenodo

Evaluate OAI-PMH at `https://zenodo.org/oai2d` as the primary bulk and update
path. The documented feed returns 50 records per page with two-minute
resumption tokens. Checkpoint date windows and retain record and
concept identifiers, and test updates and deletions. Inspect available sets
and crosswalk resource type to dataset. Confirm granularity and metadata
completeness before adopting a window. A bulk metadata dump and deleted-record
list can supply a reproducible initial snapshot if the feed lacks breadth.
Use REST detail to fill selected missing fields, respecting guest and search
limits and the response cap. Preserve the CC0 email exception.
[Zenodo developer docs](https://developers.zenodo.org/) ·
[Zenodo policy](https://about.zenodo.org/policies/)

## Figshare

Prototype `modified_since` with ascending `modified_date`, checkpoints, and
overlapping time windows. The public listing schema describes a lower bound.
It gives no upper bound or stable secondary ordering. Enforce a captured
upper watermark client-side, test ties and late edits, and verify pagination
or exhaust a window through the documented cursor when supported. Use
conditional detail requests where supported. For bulk coverage, test public
Figshare OAI-PMH with dataset and portal sets, dated windows and resumption
tokens. Verify representation, public status, and canonical `figshare.com`
host per item before reuse. Verify deletion and unpublication signals.
Tenant terms need separate review before admitting another host. File reuse
remains separate from the metadata copyright waiver.
[Figshare API and OAI-PMH](https://docs.figshare.com/v2/) ·
[Public article OpenAPI](https://docs.figshare.com/docs/versions/swagger_v2.0.json) ·
[Figshare policy](https://info.figshare.com/user-guide/figshare-policies/)

## Expansion gates

- Aim for up to 500 accepted records per source, with allocation adjusted
  against observed coverage. Count unique provider record IDs and report
  Zenodo concept and cross-source DOI overlaps separately.
- Reserve every metadata request, retry, and audit against provider and
  run budgets. Track checkpoint, elapsed time, deduplicated accepts, overlap,
  stale records, rejected tenants, omissions and transient failures by
  window. Freeze a sanitized ID/hash manifest of every batch. Compare IDs
  with the pilot before counting additions.
- Check breadth by topic, language, age, format, access, and license and
  size unknowns. Compare against the pilot. Check whether a few depositors
  or many versions of one concept dominate. Keep fixed windows and a
  field-audited sample.
- Confirm availability, policy coverage, rates, pagination, rights for
  any tenant additions, and safe field exposure. Hold additions when
  deduplication, drift, update/deletion handling or rights are unverified.
  Use metadata only.
