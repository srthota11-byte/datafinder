"""Versioned local Python loading recipe for checksum-bound approved files."""

import re
from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator

from .profile_acquire import ProfileFailure, matches_citation
from .profile_contract import FileFormat, ParseOptions, ReportModel
from .profile_runtime import run_staged
from .schema import ProfileGrant


class Attribution(ReportModel):
    source: Literal["zenodo", "uci", "hydroshare"] = "zenodo"
    record_id: str | None = None
    source_landing: str
    version_doi: str
    attribution: str = Field(min_length=3, max_length=350)
    license_id: Literal["CC-BY-4.0", "CC0-1.0"]
    license_url: Literal[
        "https://creativecommons.org/licenses/by/4.0/",
        "https://creativecommons.org/publicdomain/zero/1.0/",
    ]
    scope: Literal["named_public_file_in_versioned_record"]
    approved_on: date

    @model_validator(mode="after")
    def validate_citation(self):
        if (
            not matches_citation(
                self.source,
                self.record_id or self.source_landing.rsplit("/", 1)[-1],
                self.source_landing,
                self.version_doi,
            )
            or (self.license_id == "CC-BY-4.0")
            != (self.license_url.endswith("/by/4.0/"))
            or "@" in self.attribution
            or "/" in self.attribution
            or chr(92) in self.attribution
            or any(not ch.isprintable() for ch in self.attribution)
        ):
            raise ValueError("invalid_attribution")
        return self


class LoadingGrant(ReportModel):
    attribution: Attribution
    options: ParseOptions
    checksum_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    verification: Literal["bounded_worker"]


def source_attribution(approval):
    return Attribution(
        source=approval.source,
        record_id=approval.record_id if approval.source != "zenodo" else None,
        source_landing=approval.landing_page,
        version_doi=approval.record_doi,
        attribution=approval.attribution,
        license_id=approval.permission,
        license_url=approval.license_url,
        scope=approval.scope,
        approved_on=approval.approved_on,
    )


def python_loader(
    *,
    file_name,
    file_id,
    file_format: FileFormat,
    checksum,
    input_bytes,
    parser_version,
    options,
    attribution,
):
    citation = " ".join(attribution.attribution.split())
    if not re.fullmatch(r"[0-9a-f]{64}", checksum):
        raise ValueError("invalid_sha256")
    common = f"""# DataFinder local loader. Obtain the named file from its version record.
# {citation}
# Source: {attribution.source_landing} (DOI: {attribution.version_doi})
# License: {attribution.license_id} {attribution.license_url}
# File ID: {file_id}. Input bytes are unchanged. Scope: {options.mode}.
# Setup: install pyarrow=={parser_version}
from hashlib import sha256
from io import BytesIO
from pathlib import Path

import pyarrow as pa

EXPECTED_SHA256 = {checksum!r}
EXPECTED_BYTES = {input_bytes}
ROW_LIMIT = {options.limits.rows}
DECODED_LIMIT = {options.limits.decoded_bytes}
COLUMN_LIMIT = {options.limits.columns}
SCOPE = {options.mode!r}


def load(path=Path({file_name!r})):
    with Path(path).open("rb") as stream:
        content = stream.read(EXPECTED_BYTES + 1)
    if len(content) != EXPECTED_BYTES or sha256(content).hexdigest() != EXPECTED_SHA256:
        raise ValueError("File byte count or SHA-256 does not match the approved file.")
    batches, schema = open_batches(BytesIO(content))
    out, rows, decoded = [], 0, 0
    if len(schema) > COLUMN_LIMIT:
        raise ValueError("Column limit exceeded.")
    for batch in batches:
        decoded += batch.nbytes
        if decoded > DECODED_LIMIT:
            raise ValueError("Decoded byte limit exceeded.")
        remaining = ROW_LIMIT - rows
        if batch.num_rows > remaining:
            if SCOPE == "full":
                raise ValueError("Row limit exceeded.")
            batch = batch.slice(0, remaining)
        if batch.num_rows:
            out.append(batch)
            rows += batch.num_rows
        if SCOPE == "prefix" and rows == ROW_LIMIT:
            break
    return pa.Table.from_batches(out, schema=schema)
"""
    if file_format == "csv":
        body = f"""

def open_batches(source):
    import pyarrow.csv as csv

    reader = csv.open_csv(
        source,
        read_options=csv.ReadOptions(use_threads=False, block_size=131072, encoding="utf8"),
        parse_options=csv.ParseOptions(
            delimiter={options.delimiter!r}, newlines_in_values=False,
            invalid_row_handler=lambda row: "skip",
        ),
        convert_options=csv.ConvertOptions(
            null_values=["", "NA", "N/A", "NULL", "null"],
            strings_can_be_null=True, quoted_strings_can_be_null=False,
        ),
    )
    return iter(reader), reader.schema
"""
    else:
        body = """

def open_batches(source):
    import pyarrow.parquet as pq

    reader = pq.ParquetFile(
        source, memory_map=False, pre_buffer=False, thrift_string_size_limit=65536,
        thrift_container_size_limit=10000, page_checksum_verification=True,
    )
    return reader.iter_batches(batch_size=2048, use_threads=False), reader.schema_arrow
"""
    return (
        common
        + body
        + """

if __name__ == "__main__":
    table = load()
    print(f"Verified {table.num_rows} rows and {table.num_columns} columns.")
"""
    )


def validate_and_record(session, row, approval, options, path):
    metrics = row.report["metrics"]
    citation = source_attribution(approval)
    snippet = python_loader(
        file_name=row.file_name,
        file_id=row.file_id,
        file_format=row.file_format,
        checksum=row.file_sha256,
        input_bytes=row.report["input_bytes"],
        parser_version=metrics["parser_version"],
        options=options,
        attribution=citation,
    )
    recipe = Path(path).parent / "verified-loader.py"
    recipe.write_text(snippet, encoding="utf-8")
    try:
        result, seconds, rss, isolated = run_staged(
            path, row.file_format, options, loader_path=recipe
        )
        if (result.get("loaded_rows"), result.get("loaded_columns")) != (
            metrics["observed_rows"],
            metrics["observed_columns"],
        ):
            raise ProfileFailure("loader_shape_mismatch")
    finally:
        recipe.unlink(missing_ok=True)
    grant = LoadingGrant(
        attribution=citation,
        options=options,
        checksum_sha256=row.file_sha256,
        verification="bounded_worker",
    )
    session.merge(
        ProfileGrant(attempt_id=row.id, attestation=grant.model_dump(mode="json"))
    )
    session.commit()
    return {
        "status": "verified",
        "rows": result["loaded_rows"],
        "columns": result["loaded_columns"],
        "wall_seconds": seconds,
        "peak_rss_bytes": rss,
        "isolation": "macos_deny_network" if isolated else "os_egress_unverified",
    }
