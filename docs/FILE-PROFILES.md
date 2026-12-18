# Operator file profiles

Use the CLI on the disposable Phase 3A or Phase 3B database. The API provides a
read-only report view. Raw files and approval evidence stay in local ignored
storage. Approved acquisitions use provider file IDs scoped to exact
version-specific records. See the [cross-repository rehearsal](CROSS-REPOSITORY-COMPARISONS.md)
for the reviewed UCI and HydroShare file grants, transport checks, and release procedure.

Phase 3B adds an opt-in `--verify-loader` flag to the `file` command. Use
it with the Phase 3B copy and a manifest entry with a version-specific
public landing page, DOI, reviewed license reference and attribution.
Before staging is discarded, the CLI executes the same generated local
Python loader that the API can offer. It verifies the exact bytes,
compares the shape with the completed profile, and records a grant on that
attempt. A current profile can still be shown without a loading grant.
See the [measured cohort and command examples](PHASE3B-REPORT.md).

## Prepare and run

For a new manifest entry, review the exact current catalog revision, version
DOI, public landing and file ID. Confirm the file name, uncompressed
top-level CSV or Parquet type, size, public delivery and provider checksum,
where supplied. Record the rights grant, named-file scope, approval date
and evidence for screening sensitive content. Require permission to copy
and profile the file. A catalog metadata reuse basis alone supplies no file
permission. Consult the repository terms and the named file's version record.
[Zenodo reuse policy](https://about.zenodo.org/policies/)

The manifest uses JSON with `version: 1` and an `approved` list validated by
`ApprovedFile` in `datafinder/profile_acquire.py`. The reproducible Phase 3A
entry is in the [local manifest](../.local/phase3a-approved-files.json).
Unknown licensing, unresolved declarations, gated access, a link-only
delivery, archives, executables and sensitive content are exclusion reasons.
At acquisition time, the current eligible revision, DOI, URL, access,
license mapping and revision hash must match the approval. The approved
file's provider checksum and declared size are compared to the staged
bytes. SHA-256 is computed separately even when the provider gives MD5.

```sh
uv run --offline --no-sync python -m datafinder.profile_cli file --approved-file zenodo-8341366-soil-moisture-csv --output .local/phase3a-real-csv.json
uv run --offline --no-sync python -m datafinder.profile_cli fixture --path /path/to/sample.parquet --strategy prefix --rows 1000 --output .local/sample-profile.json
```

Both require an explicit operator invocation. Network acquisition streams
to a private temporary directory and deletes the staged bytes at exit.
Requests use HTTPS, the exact Zenodo host and file path, and no ambient
proxies or authentication. Redirects must stay within the two approved
version-specific paths and the optional `download=1` query. A transfer
uses at most two attempts and two redirects per attempt. Retryable
transport and selected transient HTTP errors may be retried within budget.
HTTP 401/403 terminates the request. Connect timeout is 5 seconds, read and
other socket-operation timeouts are 12 seconds, and a 30-second transfer
budget is checked at request and chunk boundaries.

## Parse and report

| Limit | Default maximum |
| --- | ---: |
| Local staged input | 16 MiB |
| Arrow decoded work | 48 MiB |
| Observed rows | 100,000 |
| Columns | 64 |
| Worker wall time | 25 s |
| Worker CPU time | 18 s soft, 19 s hard |
| Monitored resident memory | 512 MiB |
| Worker report output | 512 KiB |
| Worker open files | 96 |
| Parquet footer / row-group bounds | 1 MiB footer, 512 groups, 16 MiB uncompressed per selected group |

The child process receives only the staged local input, bounded configuration
and private output path. It inherits neither credentials nor open file
descriptors. Worker stdout and stderr are discarded. The parent monitors
RSS at 10 ms intervals, checks the child high-water mark, and enforces
wall time by terminating the process group. This is sampled RSS enforcement.
CPU, output size, FD and core-dump limits use `setrlimit`. On macOS the
runner uses Seatbelt deny-network when the same profile denies the loopback
connect probe. Workers on other runtimes report OS egress as unverified,
which remains a release gate for those runtimes. Full filesystem sandboxing
and hosted operation were outside this local pilot.

CSV uses PyArrow's streaming reader with strict UTF-8 input, comma by
default, and an explicit semicolon or tab alternative. The first line
must have distinct nonempty headers. The 128 KiB first block fixes
inferred types for later blocks. Empty fields and unquoted `NA`, `N/A`,
`NULL`, `null` are null. Quote-protected text markers can remain literal.
Blank lines are ignored. Rows with malformed width are counted and skipped.
Later type conflicts, unsupported encodings and other parser errors fail
the job. A prefix report's malformed count covers reader blocks examined,
which can extend beyond its observed rows because of lookahead.
[PyArrow CSV](https://arrow.apache.org/docs/python/csv.html)

Parquet uses 2,048-row batches, no memory map or prebuffer, and page-checksum
verification where supplied. Its footer and Thrift sizes, row counts, group
sizes, external chunk references and schema are checked before data batches.
Only supported flat primitive types are accepted. The Parquet footer's
declared rows and columns, acquired byte size and observed dimensions occupy
separate fields. Decoded bytes include a batch read for prefix lookahead.
[PyArrow ParquetFile](https://arrow.apache.org/docs/python/generated/pyarrow.parquet.ParquetFile.html)

A full scan finishes at EOF within all budgets and records skipped malformed
CSV rows. A prefix reads up to the requested count in source order with no
random seed. If a full scan exceeds its cap it fails without published metrics.
A report includes schema, missing counts, nonfinite-float missingness,
numeric count/min/max/mean/population standard deviation, and cardinality.
Numeric summaries use floating-point arithmetic. Distinct values use 128-bit
in-memory fingerprints, with cardinality marked as a lower bound above
2,048 distinct values. Duplicate fraction divides repeated typed row
occurrences by rows observed and is withheld if the 20,000 distinct-row
budget is exceeded. Categorical group counts use no raw labels and suppress
groups of fewer than three. The explicit 1-based confirmed target flag is
required for target balance. Sensitive-looking or unsafe column labels are
redacted and their value statistics suppressed. The operator's content review
is still required for identifiers that field names cannot reveal.

Identity uses catalog revision, file ID, computed byte SHA-256, pinned parser
version and configuration. An identical completed attempt can be reused after
verifying acquired bytes. Parser retries replace incomplete or failed
attempts for that key. Acquisition errors, interrupted and running attempts
have an explicit status and withhold metrics. Superseding catalog revisions,
unresolved file rights and closed access invalidate the public current
interpretation. A completed report describes the observed, acquired snapshot
and makes no claim about unseen upstream edits.

`GET /v1/datasets/{source}/{source_id}/profiles` returns up to 12 latest
per-file statuses with an explicit public allowlist. Stale, failed, running,
interrupted and unavailable profiles withhold metrics. Storage locators,
download URLs, raw rows, the private manifest and parser error text are absent.
