"""Local DataFinder ingestion and report commands."""

import argparse
import json
import os
import re
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile

import httpx
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from .ingest import ingest, summary
from .providers import Limits, PROVIDERS, REQUEST_TIMEOUT
from .schema import engine_for

USER_AGENT = "DataFinder/0.1 (public dataset metadata research; Phase 1)"


def parse_arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("ingest", "summary"):
        subcommand = commands.add_parser(name)
        subcommand.add_argument("source", choices=PROVIDERS)
        subcommand.add_argument("--scope", required=True, help="Local run label")
        subcommand.add_argument(
            "--output", type=Path, help="Write sanitized JSON under .local/"
        )
    live = commands.choices["ingest"]
    live.add_argument("--live", action="store_true", required=True)
    live.add_argument("--resume", action="store_true")
    live.add_argument("--pages", type=int, default=2)
    live.add_argument("--page-size", type=int, default=15)
    live.add_argument("--request-cap", type=int, default=120)
    live.add_argument("--audit-count", type=int, default=0)
    args = parser.parse_args()
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,59}", args.scope):
        parser.error(
            "scope must use lowercase ASCII letters, digits, underscores or hyphens"
        )
    if (
        args.output is not None
        and Path(".local").resolve() not in args.output.resolve().parents
    ):
        parser.error("output must be under .local/")
    return parser, args


def emit(result, output):
    encoded = json.dumps(result, sort_keys=True, indent=2) + "\n"
    if output is None:
        print(encoded, end="")
        return
    output.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", dir=output.parent, delete=False) as temporary:
        temporary.write(encoded)
    os.replace(temporary.name, output)
    fields = [
        "source",
        "status",
        "stop_reason",
        "counts",
        "http_attempt_denominator",
        "elapsed_seconds",
    ]
    print(json.dumps({key: result[key] for key in fields}, sort_keys=True))


def main():
    parser, args = parse_arguments()
    try:
        if args.command == "ingest":
            limits = Limits(
                pages=args.pages,
                page_size=args.page_size,
                request_cap=args.request_cap,
                audit_count=args.audit_count,
            )
        engine = engine_for()
    except ValidationError as error:
        fields = ", ".join(str(issue["loc"][0]) for issue in error.errors())
        parser.error(f"out-of-range arguments: {fields}")
    except (ValueError, SQLAlchemyError, ImportError):
        print("invalid_database_configuration", file=sys.stderr)
        return 2
    try:
        if args.command == "ingest":
            with httpx.Client(
                headers={
                    "User-Agent": USER_AGENT,
                    "Accept": "application/json",
                    "Accept-Encoding": "identity",
                },
                timeout=REQUEST_TIMEOUT,
                follow_redirects=False,
            ) as client:
                ingest(
                    engine, args.source, args.scope, limits, client, resume=args.resume
                )
        report = summary(engine, args.source, args.scope)
        emit(report, args.output)
    except (SQLAlchemyError, OSError):
        print("database_or_output_error", file=sys.stderr)
        return 2
    except ValueError:
        # Values raised by underlying libraries or malformed payloads can contain data.
        print("ingestion_state_or_input_error", file=sys.stderr)
        return 2
    finally:
        engine.dispose()
    return 1 if args.command == "ingest" and report["status"] != "complete" else 0


if __name__ == "__main__":
    raise SystemExit(main())
