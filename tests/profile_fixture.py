"""Generate deterministic no-network workloads and a fixture detail profile."""

import argparse
import csv
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory

import pyarrow as pa
import pyarrow.parquet as pq

from datafinder.catalog import DETAIL
from datafinder.profile_contract import ParseOptions
from datafinder.profiles import execute, file_writer
from datafinder.schema import engine_for


def generate(root):
    root.mkdir(parents=True, exist_ok=True)
    columns = {
        "period": [],
        "temperature": [],
        "rain": [],
        "region": [],
        "sensor": [],
        "verified": [],
    }
    for row in range(24_000):
        data = (
            row // 4,
            round(12.0 + row % 100 / 10, 2),
            None if row % 13 == 0 else row % 8,
            f"synthetic-{row % 8}",
            f"bin-{row % 17}",
            row % 5 != 0,
        )
        for values, value in zip(columns.values(), data, strict=True):
            values.append(value)
    with (root / "observations.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(columns)
        writer.writerows(zip(*columns.values(), strict=True))
    pq.write_table(
        pa.table(columns),
        root / "observations.parquet",
        compression="zstd",
        row_group_size=3000,
        write_page_checksum=True,
    )


def attach(engine=None):
    owned = engine is None
    engine = engine_for() if owned else engine
    if not engine.url.database.endswith("_browser_test"):
        raise ValueError(
            "synthetic profile attachment requires a browser test database"
        )
    try:
        with engine.connect() as c:
            revision = (
                c.execute(DETAIL, {"source": "figshare", "source_id": "103"})
                .mappings()
                .one()
                .revision_id
            )
        with TemporaryDirectory() as directory:
            path = Path(directory) / "synthetic-profile.csv"
            data = b"temperature,region\n10,north\n11,north\n12,north\n13,south\n"
            path.write_bytes(data)
            identity = {
                "revision_id": revision,
                "file_id": "fixture-103",
                "file_name": path.name,
                "file_format": "csv",
                "source_version": "fixture-v1",
            }
            with file_writer(engine, revision, identity["file_id"]) as session:
                row, _ = execute(
                    session,
                    identity,
                    hashlib.sha256(data).hexdigest(),
                    ParseOptions(),
                    path,
                )
                if row.status != "completed":
                    raise ValueError(row.error_code)
    finally:
        if owned:
            engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("generate", "attach"))
    args = parser.parse_args()
    if args.action == "generate":
        generate(Path(".local/phase3a-synthetic-fixtures"))
    else:
        attach()
