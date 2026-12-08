# Source feasibility and reuse

Reviewed December 6, 2026 (America/Los_Angeles). This is a local, anonymous,
metadata-only experiment. Dataset downloads, external links, tenant terms and
publication were outside the experiment.

| Provider | Access and selection | Reuse and access |
| --- | --- | --- |
| Zenodo (CERN-hosted repository) | `GET https://zenodo.org/api/records` with `q=resource_type.type:dataset`, `sort=mostrecent`, generated `page` and `size`; details at `/api/records/{id}`. Anonymous search is limited to 30/minute and guests have global limits of 60/minute and 2,000/hour. DataFinder spaces every attempt by at least 2.1 seconds, uses at most 25 results per page and stays within the first five pages. | Repository metadata is CC0 with an email-address exception. Release of files depends on the declared file reuse license and access status. A DOI, license label or any file listing does not establish download availability. Record publisher is preserved only when supplied. |
| Figshare (public figshare.com repository) | `GET https://api.figshare.com/v2/articles` with `item_type=3`, `order=published_date`, `order_direction=desc`, generated `page` and `page_size`; detail at `/v2/articles/{id}`. Documentation asks for at most one request/second and reserves the right to throttle. DataFinder spaces every attempt by at least 1.05 seconds and caps pages and page size at five and 25. Docs and OpenAPI express different general offset/window limits; both exceed our shallow window. | Figshare.com publishes its metadata under CC0. Client repositories may have overriding terms. Only details with a validated canonical public landing page on exactly figshare.com are eligible. Files have separate depositor license declarations and embargo, metadata-only, external-file or download-disabled signals. No file license is defaulted. |

Primary references

- [Zenodo developer docs, limits, REST and OAI-PMH](https://developers.zenodo.org/)
- [Zenodo metadata and file policies](https://about.zenodo.org/policies/)
- [Zenodo search limit announcement](https://blog.zenodo.org/2025/11/25/2025-11-14-search-api-updates/)
- [Figshare API v2](https://docs.figshare.com/v2/)
- [Figshare v2 OpenAPI, including article type, public detail fields and refresh filters](https://docs.figshare.com/docs/versions/swagger_v2.0.json)
- [Figshare metadata and file policies](https://info.figshare.com/user-guide/figshare-policies/)

## Field and refresh feasibility

Zenodo REST exposes title, HTML description, creators, resource type, dates,
record and concept identifiers, keywords/subjects, license and access evidence,
and file entries where exposed. Size can be declared per file. Figshare detail
exposes title, description, authors, date fields, article ID, version and DOI,
tags and categories, license and access indicators, article byte size and a
limited file list. Generic public responses do not promise row count, modality
or task. Empty and missing fields are kept distinct where the source represents
both, and arbitrary custom fields and institutional/internal fields are omitted.

For Zenodo bulk/update harvesting, evaluate `https://zenodo.org/oai2d` with
ListRecords, date windows, documented sets and resumption tokens. Test date
granularity, deletion handling, version visibility and coverage before switching.
Zenodo also publishes metadata dumps and deletion lists. REST details can enrich
fields absent from harvested formats.

Figshare documents `modified_since` as returning articles modified after an
ISO 8601 date or UTC datetime. A future refresher should order by modified date,
use overlapping windows with ID/hash deduplication, test same-time boundaries
and late edits, and use conditional GET (ETag/Last-Modified) where available.
Deleting or unpublishing may not appear in the public modified feed. Check
deletion semantics with Figshare OAI-PMH or reconcile previously seen IDs.

Listing pages are mutable. Inserts, updates, removals and ties in sort fields may
shift page membership during ingestion or replay. The manifest freezes the
observed ordered positions, eligible IDs and hashes, settings and timestamps.
Re-fetching those IDs with current public detail can detect drift by comparing
hashes. Byte-for-byte historical reconstruction requires the original retained
sanitized snapshots and mapper version.
