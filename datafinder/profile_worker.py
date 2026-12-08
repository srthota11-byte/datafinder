"""Parse one staged local file. Never return cell values or parser exception text."""

import csv
import hashlib
import json
import math
import os
import re
import resource
import struct
import sys
from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

from .profile_contract import Metrics, ParseOptions

CSV_BLOCK = 128 * 1024
PARQUET_BATCH = 2048
FOOTER_LIMIT = 1024 * 1024
BLOCKED_CSV_MAGIC = (
    b"PK\x03\x04",
    b"\x1f\x8b",
    b"PAR1",
    b"\x7fELF",
    b"#!",
    b"7z\xbc\xaf\x27\x1c",
    b"Rar!\x1a\x07",
    b"BZh",
    b"\xfd7zXZ\x00",
    b"MZ\x90",
)
GROUP_LIMIT = 16 * 1024 * 1024
CARDINALITY_CAP = 2048
ROW_FINGERPRINT_CAP = 20_000
CATEGORY_MIN = 3
SENSITIVE = re.compile(
    r"(?:^|[^a-z])(?:e.?mail|phone|address|person|patient|staff|customer|username|password|"
    r"birth|name|account|ssn|genomic|latitude|longitude|postcode|zip.?code|ip|token|identifier|id)(?:$|[^a-z])",
    re.I,
)
SAFE_LABEL = re.compile(r"[A-Za-z0-9_ ().-]{1,80}", re.ASCII)


class LimitError(Exception):
    pass


def private_label(value, index):
    # Split camel case as well as underscore-separated header names.
    tokens = re.sub(r"([a-z])([A-Z])", r"\1 \2", value)
    hidden = bool(not SAFE_LABEL.fullmatch(value) or SENSITIVE.search(tokens))
    label = f"Column {index} (redacted)" if hidden else value
    return label, hidden


def fingerprint(value, key):
    return hashlib.blake2b(
        repr(value).encode("utf-8"), key=key, digest_size=16
    ).digest()


@dataclass
class ColumnStats:
    label: str
    redacted: bool
    kind: str
    nulls: int = 0
    keys: Counter = field(default_factory=Counter)
    complete: bool = True
    n: int = 0
    mean: float = 0.0
    squared: float = 0.0
    low: float = math.inf
    high: float = -math.inf

    def observe(self, value, key):
        if value is None or (isinstance(value, float) and not math.isfinite(value)):
            self.nulls += 1
            return
        if self.redacted:
            return
        if self.complete:
            digest = fingerprint(value, key)
            if digest not in self.keys and len(self.keys) == CARDINALITY_CAP:
                self.complete = False
            else:
                self.keys[digest] += 1
        if self.kind in {"integer", "float", "decimal"} and isinstance(
            value, (int, float, Decimal)
        ):
            number = float(value)
            if math.isfinite(number):
                self.n += 1
                change = number - self.mean
                self.mean += change / self.n
                self.squared += change * (number - self.mean)
                self.low, self.high = min(self.low, number), max(self.high, number)

    def groups(self):
        allowed = self.complete and not self.redacted
        frequencies = (
            sorted((n for n in self.keys.values() if n >= CATEGORY_MIN), reverse=True)
            if allowed
            else []
        )
        suppressed = (
            not allowed or len(frequencies) != len(self.keys) or len(frequencies) > 5
        )
        return frequencies[:5], suppressed

    def result(self, index, rows):
        numeric = None
        if self.n and all(math.isfinite(n) for n in (self.mean, self.low, self.high)):
            numeric = {
                "count": self.n,
                "minimum": self.low,
                "maximum": self.high,
                "mean": self.mean,
                "stddev_population": math.sqrt(max(0, self.squared / self.n))
                if math.isfinite(self.squared)
                else None,
            }
        groups, suppressed = (
            self.groups() if self.kind in {"text", "boolean"} else ([], False)
        )
        return {
            "position": index,
            "label": self.label,
            "data_type": self.kind,
            "redacted": self.redacted,
            "null_count": self.nulls,
            "missing_fraction": self.nulls / rows if rows else 0.0,
            "cardinality": None
            if self.redacted
            else len(self.keys) + (not self.complete),
            "cardinality_status": "suppressed"
            if self.redacted
            else "exact"
            if self.complete
            else "lower_bound",
            "numeric": numeric,
            "frequent_group_counts": groups,
            "groups_suppressed": suppressed,
        }


def data_type(pa, dtype):
    checks = (
        ("integer", pa.types.is_integer),
        ("float", pa.types.is_floating),
        ("decimal", pa.types.is_decimal),
        (
            "text",
            lambda x: (
                pa.types.is_string(x)
                or pa.types.is_large_string(x)
                or pa.types.is_string_view(x)
            ),
        ),
        ("boolean", pa.types.is_boolean),
        ("date", pa.types.is_date),
        ("timestamp", pa.types.is_timestamp),
        ("time", pa.types.is_time),
        ("null", pa.types.is_null),
    )
    for kind, test in checks:
        if test(dtype):
            return kind
    raise LimitError("unsupported_schema")


def csv_stream(path, options, skipped, arrow_csv):
    with path.open("rb") as stream:
        header = stream.readline(CSV_BLOCK + 1)
    if len(header) > CSV_BLOCK or header.startswith(BLOCKED_CSV_MAGIC):
        raise LimitError("invalid_header")
    names = next(
        csv.reader(
            [header.decode("utf-8-sig")], delimiter=options.delimiter, strict=True
        ),
        [],
    )
    if (
        not names
        or len(names) != len(set(names))
        or any(not name.strip() for name in names)
    ):
        raise LimitError("invalid_header")
    if len(names) > options.limits.columns:
        raise LimitError("column_limit")

    def invalid_row(_row):
        skipped[0] += 1
        return "skip"

    return arrow_csv.open_csv(
        path,
        read_options=arrow_csv.ReadOptions(
            use_threads=False, block_size=CSV_BLOCK, encoding="utf8"
        ),
        parse_options=arrow_csv.ParseOptions(
            delimiter=options.delimiter,
            newlines_in_values=False,
            invalid_row_handler=invalid_row,
        ),
        convert_options=arrow_csv.ConvertOptions(
            null_values=["", "NA", "N/A", "NULL", "null"],
            strings_can_be_null=True,
            quoted_strings_can_be_null=False,
        ),
    )


def parquet_stream(path, options, pq):
    size = path.stat().st_size
    if size < 12:
        raise LimitError("structure_limit")
    with path.open("rb") as stream:
        head = stream.read(4)
        stream.seek(-8, os.SEEK_END)
        footer, tail = struct.unpack("<I4s", stream.read(8))
    if (
        head != b"PAR1"
        or tail != b"PAR1"
        or not 0 < footer <= min(FOOTER_LIMIT, size - 12)
    ):
        raise LimitError("structure_limit")
    parquet = pq.ParquetFile(
        path,
        memory_map=False,
        pre_buffer=False,
        thrift_string_size_limit=65_536,
        thrift_container_size_limit=10_000,
        page_checksum_verification=True,
    )
    metadata = parquet.metadata
    if metadata.num_columns > options.limits.columns:
        raise LimitError("column_limit")
    if metadata.num_row_groups > 512:
        raise LimitError("structure_limit")
    if options.mode == "full" and metadata.num_rows > options.limits.rows:
        raise LimitError("row_limit")
    total = 0
    inspected_rows = 0
    selected_metadata_done = False
    for i in range(metadata.num_row_groups):
        group = metadata.row_group(i)
        if any(
            group.column(position).file_path for position in range(group.num_columns)
        ):
            raise LimitError("structure_limit")
        if selected_metadata_done:
            continue
        if group.total_byte_size < 0 or group.total_byte_size > GROUP_LIMIT:
            raise LimitError("structure_limit")
        total += group.total_byte_size
        if total > options.limits.decoded_bytes:
            raise LimitError("decoded_limit")
        inspected_rows += group.num_rows
        if options.mode == "prefix" and inspected_rows >= options.limits.rows:
            selected_metadata_done = True
    return parquet


def profile(path, file_format, options):
    import pyarrow as pa
    import pyarrow.csv as arrow_csv
    import pyarrow.parquet as pq

    pa.set_cpu_count(1)
    if path.stat().st_size > options.limits.input_bytes:
        raise LimitError("input_limit")
    skipped = [0]
    declared_rows = declared_cols = None
    if file_format == "csv":
        reader = csv_stream(path, options, skipped, arrow_csv)
        schema, batches = reader.schema, iter(reader)
    else:
        reader = parquet_stream(path, options, pq)
        schema = reader.schema_arrow
        declared_rows, declared_cols = (
            reader.metadata.num_rows,
            reader.metadata.num_columns,
        )
        batches = reader.iter_batches(batch_size=PARQUET_BATCH, use_threads=False)
    if not len(schema) or len(schema) > options.limits.columns:
        raise LimitError("column_limit")
    columns = [
        ColumnStats(*private_label(item.name, index), data_type(pa, item.type))
        for index, item in enumerate(schema, 1)
    ]
    target = options.target_column
    if target is not None and (target > len(columns) or columns[target - 1].redacted):
        raise LimitError("invalid_target")
    rows = decoded = repeated = 0
    seen_rows = set()
    duplicates_complete = True
    key = os.urandom(16)
    for batch in batches:
        decoded += batch.nbytes
        if decoded > options.limits.decoded_bytes:
            raise LimitError("decoded_limit")
        remaining = options.limits.rows - rows
        if batch.num_rows > remaining:
            if options.mode == "full":
                raise LimitError("row_limit")
            batch = batch.slice(0, remaining)
        if not batch.num_rows:
            break
        column_values = [batch.column(i).to_pylist() for i in range(len(columns))]
        for values, stats in zip(column_values, columns, strict=True):
            for value in values:
                stats.observe(value, key)
        if duplicates_complete:
            for record in zip(*column_values, strict=True):
                identity = fingerprint(record, key)
                if identity in seen_rows:
                    repeated += 1
                elif len(seen_rows) == ROW_FINGERPRINT_CAP:
                    duplicates_complete = False
                    seen_rows.clear()
                    break
                else:
                    seen_rows.add(identity)
        rows += batch.num_rows
        if options.mode == "prefix" and rows == options.limits.rows:
            break
    limitations = ["category_values_suppressed"]
    if options.mode == "prefix":
        limitations.append("prefix_only")
    if skipped[0]:
        limitations.append("malformed_csv_rows_skipped")
    if not duplicates_complete:
        limitations.append("duplicate_budget_exceeded")
    if any(not col.complete for col in columns):
        limitations.append("cardinality_bounded")
    target_counts = None
    if target is not None:
        target_counts, suppressed = columns[target - 1].groups()
        if suppressed:
            limitations.append("target_groups_suppressed")
    return Metrics(
        scope=options.mode,
        observed_rows=rows,
        observed_columns=len(columns),
        parquet_declared_rows=declared_rows,
        parquet_declared_columns=declared_cols,
        decoded_bytes=decoded,
        malformed_rows_skipped=skipped[0],
        columns=[col.result(i, rows) for i, col in enumerate(columns, 1)],
        duplicate_fraction=repeated / rows if rows and duplicates_complete else None,
        target_column=target,
        target_group_counts=target_counts,
        parser_version=pa.__version__,
        limitations=limitations,
    )


def enforce_limits(settings):
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(
        resource.RLIMIT_CPU, (settings.cpu_seconds, settings.cpu_seconds + 1)
    )
    resource.setrlimit(resource.RLIMIT_FSIZE, (512 * 1024, 512 * 1024))
    resource.setrlimit(resource.RLIMIT_NOFILE, (96, 96))


def main():
    source, output, kind, configuration, *loader = sys.argv[1:]
    options = ParseOptions.model_validate_json(configuration)
    enforce_limits(options.limits)
    try:
        if loader:
            import runpy

            load = runpy.run_path(loader[0])["load"]
            table = load(Path(source))
            result = {
                "loaded_rows": table.num_rows,
                "loaded_columns": table.num_columns,
            }
        else:
            result = {
                "metrics": profile(Path(source), kind, options).model_dump(
                    mode="json", by_alias=True
                )
            }
    except LimitError as error:
        result = {"error": str(error)}
    except Exception:
        result = {"error": "parse_error"}
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    result["peak_rss_bytes"] = peak if sys.platform == "darwin" else peak * 1024
    Path(output).write_text(json.dumps(result) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
