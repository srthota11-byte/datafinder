# Phase 2B bounded expansion plan

Reviewed December 6, 2026. Phase 2B uses a logical copy of Phase 2A. The
baseline contains 79 eligible revisions. The original databases and local
artifacts are preservation inputs. No file download URLs are followed.

## Provider probes and frozen selection

| Provider | Discovery | Observed probe | Detail |
| --- | --- | --- | --- |
| Zenodo | `https://zenodo.org/oai2d`, `ListRecords`, `oai_datacite`, `openaire_data` | Identify advertised `deletedRecord=no` and second-resolution timestamps. The April 2024 probe returned 50 records and a continuation, and its next page returned 50. Tokens have a documented two-minute lifetime. | Use the DataCite record for eligible metadata. Use `https://zenodo.org/api/records/{id}` to audit two accepted records from each window. |
| Figshare | `https://api.figshare.com/v2/oai`, `ListIdentifiers`, `oai_dc`, `item_type_3` | Identify advertised `deletedRecord=transient` and second-resolution timestamps. The April 2024 probe returned 10 headers with a continuation, and its next page returned 10. The datestamp tracks publication. | Resolve discovered IDs through `https://api.figshare.com/v2/articles/{id}`, validate dataset type and public status, and accept only exact `figshare.com` landing hosts. Audit two accepted records per window with an independent detail request. |

Both providers use bounded inclusive UTC windows from midnight on the first
day through 23:59:59 on the last day. The six windows are February 1–14, 2023,
September 1–14, 2023, April 1–14, 2024, February 1–14, 2025, September 1–14,
2025, and May 1–14, 2026. Discover up to 90 distinct valid IDs in the
provider's OAI order per window. Retain order for replay and record the
outcome of each selected ID. Each window has at most 120 admitted HTTP
attempts total and at most 16 OAI pages per discovery pass. Stop when
the selected count is reached, the feed ends, or a documented cap/protocol
gate blocks further progress. An expired token starts one replay of the
same window and its existing budget. The six-window expansion maximum is
720 attempts per source plus separately counted limited probes. Reuse the
existing source pacing (at least 2.1 s Zenodo and 1.05 s Figshare), request
timeouts, checked response ceiling and retries. No additional windows or
REST listing fallback are authorized by this configuration.

Missing IDs are observations of bounded selection only. A trusted Figshare
OAI deleted header for a valid previously seen ID is affirmative provider
evidence. A transient REST error, absent ID, 404 detail or tenant exclusion
does not alone establish withdrawal. Zenodo deletion propagation is unverified.

[Zenodo developer docs](https://developers.zenodo.org/) ·
[Zenodo policy](https://about.zenodo.org/policies/) ·
[Figshare API and OAI-PMH](https://docs.figshare.com/v2/) ·
[Figshare policy](https://info.figshare.com/user-guide/figshare-policies/)

## Figshare bounded REST fallback

The first OAI window accepted 8 of 90 details and excluded 82 institutional
records. Three known public Figshare records had the dataset set and no
portal set, so the OAI probes did not identify a positive public-only portal
selector. The initial OAI sweep was stopped during window two with a durable
queue and request journal. Its accepted records remain in the copy.

Before starting the fallback we probed two consecutive pages in each of two
fixed windows. The documented public REST listing was ascending by publication
time, with 100 rows per page. One boundary repeated an ID and the other had no
overlap. The fallback uses the same six windows, `item_type=3`,
`order=published_date`, `order_direction=asc`, and `published_since` as a lower
bound. The upper bound is applied client-side. Each window accepts up to 90
listing candidates with a verified public landing host, scans at most 10 pages
of 100 records and retains a separate 120-attempt budget including detail,
audit and retries. Stop on the candidate target, upper date, empty result,
ordering violation or cap. A matching listing host only qualifies an ID for
detail, where the normal eligibility checks still apply. Records rejected at
discovery are counted by reason. No `modified_since` query is used. The
fallback ceiling is 720 additional Figshare attempts and does not modify
pilot CLI limits.

## Denial stop and Zenodo reserve

Figshare completed three REST fallback windows, then returned HTTP 403 on
the next three listing starts. Late detail requests in the last completed
window also failed. The run stopped with 311 eligible Figshare identities
including the pilot. The initial implementation recorded permanent detail
failures as outcomes and then moved through the fixed windows. The Phase 2B
path now stops the source immediately on a 401/403 instead. No further
Figshare requests follow this gate.

To pursue the combined volume goal, reserve two Zenodo windows from
June 1–14, 2022 and November 1–14, 2024. Run the existing OAI policy with
70 selected IDs per window and two audits per window. The 120-attempt
per-window hard cap remains. Actual Zenodo requests for all windows must
remain below the original 720-attempt ceiling. Stop after these two windows.
The reserve increases the Zenodo share. Record the Figshare audit shortfall
and source imbalance even if the combined catalog reaches 1,000.
