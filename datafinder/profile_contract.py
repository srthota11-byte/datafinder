"""Explicit allowlists shared by the file profiler and the public read API."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

FileFormat = Literal["csv", "parquet"]
Scan = Literal["full", "prefix"]
LimitCode = Literal[
    "input_limit",
    "row_limit",
    "column_limit",
    "decoded_limit",
    "structure_limit",
    "unsupported_schema",
    "invalid_header",
    "invalid_target",
    "parse_error",
]
PARSER_RECIPE = "arrow-batches-v1"
PUBLIC_NAME = r"^[A-Za-z0-9][A-Za-z0-9_. -]{0,174}$"


class ReportModel(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False, extra="ignore")


class Limits(ReportModel):
    input_bytes: int = Field(16 * 1024**2, ge=1, le=16 * 1024**2)
    decoded_bytes: int = Field(48 * 1024**2, ge=1, le=48 * 1024**2)
    rows: int = Field(100_000, ge=1, le=100_000)
    columns: int = Field(64, ge=1, le=64)
    cpu_seconds: int = Field(18, ge=1, le=18)
    wall_seconds: float = Field(25, gt=0, le=25)
    rss_bytes: int = Field(512 * 1024**2, ge=1, le=512 * 1024**2)


class ParseOptions(ReportModel):
    mode: Scan = "full"
    delimiter: Literal[",", ";", "\t"] = ","
    target_column: int | None = Field(None, ge=1, le=64)
    limits: Limits = Field(default_factory=Limits)


class NumberSummary(ReportModel):
    count: int
    minimum: float
    maximum: float
    mean: float
    stddev_population: float | None


class Column(ReportModel):
    position: int
    label: str = Field(max_length=90, pattern=r"^[A-Za-z0-9_ ().-]+$")
    data_type: Literal[
        "integer",
        "float",
        "decimal",
        "text",
        "boolean",
        "date",
        "timestamp",
        "time",
        "null",
    ]
    redacted: bool
    null_count: int
    missing_fraction: float
    cardinality: int | None
    cardinality_status: Literal["exact", "lower_bound", "suppressed"]
    numeric: NumberSummary | None
    # Counts are intentionally anonymous. Singleton and doubleton groups are omitted.
    frequent_group_counts: list[int] = Field(max_length=5)
    groups_suppressed: bool


class Metrics(ReportModel):
    scope: Scan
    observed_rows: int
    observed_columns: int
    parquet_declared_rows: int | None = None
    parquet_declared_columns: int | None = None
    decoded_bytes: int
    malformed_rows_skipped: int
    columns: list[Column] = Field(max_length=64)
    duplicate_fraction: float | None
    target_column: int | None
    target_group_counts: list[int] | None = Field(max_length=5)
    parser_version: str = Field(pattern=r"^\d+\.\d+\.\d+$", max_length=24)
    limitations: list[
        Literal[
            "prefix_only",
            "malformed_csv_rows_skipped",
            "duplicate_budget_exceeded",
            "category_values_suppressed",
            "cardinality_bounded",
            "target_groups_suppressed",
            "demo_summary_only",
        ]
    ] = Field(max_length=8)


class CompletedProfile(ReportModel):
    metrics: Metrics
    limits: Limits
    input_bytes: int
    declared_bytes: int | None
    wall_seconds: float
    rows_per_second: float
    peak_rss_bytes: int
    isolation: Literal["macos_deny_network", "os_egress_unverified"]
    acquisition_seconds: float | None = None


class ProfileFile(ReportModel):
    file_id: str = Field(pattern=r"^[a-zA-Z0-9-]{1,64}$")
    file_name: str = Field(pattern=PUBLIC_NAME)
    file_format: FileFormat
    source_version: str | None = Field(max_length=180)
    file_sha256: str | None = Field(pattern=r"^[0-9a-f]{64}$")
    status: Literal["completed", "failed", "interrupted", "running", "stale"]
    started_at: datetime
    finished_at: datetime | None
    report: CompletedProfile | None


class ProfileList(ReportModel):
    files: list[ProfileFile] = Field(max_length=12)
