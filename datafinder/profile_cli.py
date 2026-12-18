"""Operator-run CSV/Parquet profile acquisition and bounded local parsing."""

import argparse
import json
import sys
from hashlib import sha256
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

import httpx
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from .profile_acquire import (
    ApprovalManifest,
    ProfileFailure,
    TIMEOUT,
    detect_format,
    download,
    stage_fixture,
)
from .profile_contract import Limits, ParseOptions
from .profile_runtime import parse_staged
from .schema import engine_for

LOCAL = Path(".local")
DEFAULT_MANIFEST = LOCAL / "phase3a-approved-files.json"


def valid_output(path):
    return LOCAL.resolve() in path.resolve().parents


def write_local(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, default=str) + "\n")
    path.chmod(0o600)


def local_fixture(args, options, staging):
    path = args.path
    kind = detect_format(path.name)
    file_sha256, _ = stage_fixture(path, staging, options.limits.input_bytes)
    try:
        outcome = parse_staged(staging, kind, options)
    except ProfileFailure as error:
        return {
            "status": "failed",
            "error_code": error.code,
            "input_kind": "fixture",
            "file_sha256": file_sha256,
        }
    return {
        "status": "completed",
        "input_kind": "fixture",
        "file_format": kind,
        "file_sha256": file_sha256,
        "report": outcome.model_dump(mode="json"),
    }


def approved_run(args, options, staging):
    from .profiles import approve_binding, attempt_data, execute, file_writer

    manifest = ApprovalManifest.model_validate_json(args.manifest.read_text())
    matches = [
        entry for entry in manifest.approved if entry.approval_id == args.approved_file
    ]
    if len(matches) != 1:
        raise ProfileFailure("approval_id_unavailable")
    entry = matches[0]
    engine = engine_for()
    database = engine.url.database
    if database not in {
        "datafinder_phase3a",
        "datafinder_phase3b",
        "datafinder_cross_profile",
    }:
        engine.dispose()
        raise ProfileFailure("disposable_profile_database_required")
    try:
        if entry.source != "zenodo":
            if database != "datafinder_cross_profile" or not args.verify_loader:
                raise ProfileFailure("named_file_requires_verified_disposable_profile")
            with engine.connect() as connection:
                local = connection.scalar(
                    text("""
                    SELECT inet_server_addr() IS NULL OR
                           inet_server_addr() IN ('127.0.0.1'::inet, '::1'::inet)
                """)
                )
                if not local:
                    raise ProfileFailure("disposable_profile_database_required")
        if args.verify_loader:
            from .loading import source_attribution

            if database not in {"datafinder_phase3b", "datafinder_cross_profile"}:
                raise ProfileFailure("loader_verification_requires_phase3b")
            source_attribution(entry)
        with engine.connect() as connection:
            revision = approve_binding(connection, entry)
        identity = {
            **entry.model_dump(),
            "revision_id": revision,
        }
        with file_writer(engine, revision, entry.file_id) as session:
            started = monotonic()
            try:
                with httpx.Client(
                    timeout=TIMEOUT,
                    trust_env=False,
                    headers={"User-Agent": "DataFinder/0.3 (approved file profiling)"},
                ) as client:
                    file_sha256, _ = download(
                        client, entry, staging, options.limits.input_bytes
                    )
            except (ProfileFailure, httpx.HTTPError, OSError) as error:
                code = (
                    error.code
                    if isinstance(error, ProfileFailure)
                    else "acquisition_transport"
                )
                row, replayed = execute(
                    session,
                    identity,
                    sha256(
                        ("failed-acquisition:" + entry.model_dump_json()).encode()
                    ).hexdigest(),
                    options,
                    None,
                    acquire_error=ProfileFailure(code),
                )
            else:
                row, replayed = execute(
                    session,
                    identity,
                    file_sha256,
                    options,
                    staging,
                    acquisition_seconds=monotonic() - started,
                )
            checked = None
            if row.status == "completed" and args.verify_loader:
                from .loading import validate_and_record

                checked = validate_and_record(session, row, entry, options, staging)
            return {
                **attempt_data(row),
                "loader_verification": checked,
                "input_kind": "approved_file",
                "replayed": replayed,
                "result_id": row.id,
                "error_code": row.error_code,
            }
    finally:
        engine.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    file = modes.add_parser("file")
    file.add_argument("--approved-file", required=True)
    file.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    file.add_argument("--verify-loader", action="store_true")
    fixture = modes.add_parser("fixture")
    fixture.add_argument("--path", type=Path, required=True)
    for mode in (file, fixture):
        mode.add_argument("--strategy", choices=("full", "prefix"), default="full")
        mode.add_argument("--rows", type=int, default=100_000)
        mode.add_argument("--delimiter", choices=(",", ";", "\t"), default=",")
        mode.add_argument("--confirmed-target-column", type=int)
        mode.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not valid_output(args.output) or (
        args.mode == "file" and not valid_output(args.manifest)
    ):
        parser.error("reports and approval manifests must be under .local/")
    operator_started = datetime.now(timezone.utc)
    try:
        options = ParseOptions(
            mode=args.strategy,
            delimiter=args.delimiter,
            target_column=args.confirmed_target_column,
            limits=Limits(rows=args.rows),
        )
        LOCAL.mkdir(exist_ok=True)
        with TemporaryDirectory(prefix="profile-", dir=LOCAL) as directory:
            path = (Path(directory) / "staged-input").resolve()
            result = (local_fixture if args.mode == "fixture" else approved_run)(
                args, options, path
            )
    except KeyboardInterrupt:
        result = {"status": "interrupted", "error_code": "operator_interrupt"}
    except ProfileFailure as error:
        result = {"status": "failed", "error_code": error.code}
    except (ValueError, OSError, ValidationError, SQLAlchemyError):
        result = {
            "status": "failed",
            "error_code": "invalid_input_or_unavailable_database",
        }
    result.setdefault("started_at", operator_started.isoformat())
    result.setdefault("finished_at", datetime.now(timezone.utc).isoformat())
    try:
        write_local(args.output, result)
    except OSError:
        print("profile_output_unavailable", file=sys.stderr)
        return 2
    print(
        json.dumps(
            {
                key: result.get(key)
                for key in ("status", "error_code", "file_sha256", "replayed")
            }
        )
    )
    return 0 if result["status"] == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
