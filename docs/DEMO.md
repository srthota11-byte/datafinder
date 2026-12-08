# Reviewed read-only demo

The candidate demo includes four records, three Zenodo and one Figshare.
The six measured files are from Zenodo, with two full CSV scans and four
Parquet prefixes. The local snapshot is generated from the Phase 4A
product copy without provider requests and kept under `.local/`.

| Record | Profile scope and attribution |
| --- | --- |
| [Zenodo 8341366](https://doi.org/10.5281/zenodo.8341366) | Full CSV, 36 observed rows. v1, Danilo Couto de Souza and coauthors, SMAP and CPC |
| [Zenodo 15388336](https://doi.org/10.5281/zenodo.15388336) | IARC/NGEE, CALM, NOAA and NMI Parquet prefixes, 10,000 observed rows each. v1, Rasmussen, Markussen and Ditlevsen with per-file upstream credits |
| [Zenodo 8337358](https://doi.org/10.5281/zenodo.8337358) | Full CSV, 229 observed rows. Version DOI, Guofu Deng, Mingqi Li, Wenzheng Nie and Xuemei Shao |
| [Figshare 33459775](https://doi.org/10.6084/m9.figshare.33459775.v2) | v2 public metadata. File license unknown. No profile or loader |

Metadata projected for publication is limited to the provider, record ID,
record landing URL, record title, publication date and precision, version,
record DOI, source-reported access, declared file license evidence, format
and size where declared, and metadata reuse basis. The titles and
bibliographic facts above are public. The selected Figshare host is the
public figshare.com service. Descriptions, people fields, inventories,
email addresses, and private evidence are excluded. The file license
declaration is separate from metadata rights. [Zenodo metadata policy](https://about.zenodo.org/policies/) · [Figshare metadata policy](https://info.figshare.com/user-guide/figshare-policies/)

The versioned Zenodo summaries retain file name and ID, version or version
DOI, SHA-256, scan scope, observed shape, declared Parquet shape, parser
version, safe file-level aggregate denominators, limits, and limitations.
The approved files use CC BY 4.0 and include source, creators, upstream
attribution when applicable, and license link in the verified local loader.
File-level measurement summaries and generated code can be shown without
shipping the source files. Per-column data, extrema, group counts, raw
rows, private payloads, and acquisition routes are excluded. The demo adds
a limitation indicating the narrower aggregate scope. See the
[Phase 3B file evidence](PHASE3B-REPORT.md#approved-real-files) and
[CC BY 4.0 terms](https://creativecommons.org/licenses/by/4.0/).

## Reproduce the demo locally

With `DATAFINDER_DATABASE_URL` pointing to the prepared Phase 4A product copy,
export to a new ignored file. The observed snapshot SHA-256 was
`7eaef81f058b1c63e6e641b09e20e35d175f44b26a4703c328ba650488798e5c`.
The imported catalog fingerprint was
`0390782a18bd5d5088e2d2434a9dbf8dfeca1d4fd5b9dbbd6e198af72b00781a`.

```sh
uv run --offline --no-sync python -m datafinder.demo export .local/phase4a-demo.json
"$PG/createdb" datafinder_phase4a_demo
export DATAFINDER_DATABASE_URL="postgresql+psycopg://datafinder@/datafinder_phase4a_demo?host=$PGHOST&port=$PGPORT"
uv run --offline --no-sync python -m datafinder.startup product
uv run --offline --no-sync python -m datafinder.demo import .local/phase4a-demo.json --sha256 7eaef81f058b1c63e6e641b09e20e35d175f44b26a4703c328ba650488798e5c
"$PG/psql" -d datafinder_phase4a_demo -f scripts/demo-reader.sql
export DATAFINDER_DATABASE_URL="postgresql+psycopg://datafinder_phase4a_reader@/datafinder_phase4a_demo?host=$PGHOST&port=$PGPORT"
DATAFINDER_SEMANTIC=0 uv run --offline --no-sync uvicorn datafinder.api:app --host 127.0.0.1 --port 8949
```

Point the frontend at `http://127.0.0.1:8949` following the native startup
instructions. Import is atomic and requires an empty demo database.
The demo has no vectors. The API login can read the selected catalog and
profile tables, and only revision ID and format from the file table.
It has no schema creation, table writing, temporary table, audit-run or
ingestion permissions. Its database role uses a three-second statement
timeout and a five-second idle transaction timeout. Migrations and imports
use the owner connection during a separate operator step.

## Short demonstration script

1. Open [DataFinder](http://127.0.0.1:3450/). Search for **weather**. Set
   Source to **Zenodo** and Declared file license to **CC-BY-4.0**, then apply
   filters and open the Pan-Arctic result.
2. Show an IARC/NGEE Parquet **Prefix sample** with 10,000 observed rows.
   Point out the separate row count declared in the Parquet footer.
3. Open **Collections**, create **Weather review**, and return to search.
   Find and save Zenodo **15388336** and **8341366**. Reload Collections to
   show they persist on this browser.
4. Select both datasets and open the comparison. Choose IARC/NGEE if a
   different Parquet appears by default. Read the scope labels for the full
   CSV and Parquet prefix. Pair either side with Figshare **33459775** to
   show a dataset with no profile.
5. Export the comparison JSON and show the version DOI, profile scope and
   digest. Open a Python loading snippet and show the verified local-file
   step. The recorded Phase 3B loader returned a 36 × 3 CSV table and a
   10,000 × 41 IARC/NGEE table in the bounded worker.
6. Open **Benchmarks**. Point out the separate corpus sizes, local service
   and HTTP measurements, and pending human judgments.
