"""Local DataFinder ingestion and report commands."""

import argparse
import json
import os
import re
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile
from types import SimpleNamespace

import httpx
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from .broad_sources import POLICIES as BROAD_POLICIES
from .broad_sources import discover
from .expansion import TARGETS, expansion
from .ingest import ingest, summary
from .providers import PROVIDERS, REQUEST_TIMEOUT, Limits
from .schema import engine_for

USER_AGENT = "DataFinder/0.1 (public dataset metadata research; Phase 1)"


def parse_arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("ingest", "summary"):
        subcommand = commands.add_parser(name)
        subcommand.add_argument(
            "source",
            choices=PROVIDERS
            if name == "ingest"
            else (*PROVIDERS, *TARGETS, "datacite"),
        )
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
    expanded = commands.add_parser(
        "expand", help="Import eligible public metadata into a disposable local catalog"
    )
    discovery = commands.add_parser(
        "discover", help="Prepare a local metadata review shortlist"
    )
    discovery.add_argument("source", choices=BROAD_POLICIES)
    discovery.add_argument("--scope", required=True)
    discovery.add_argument("--output", type=Path, required=True)
    expanded.add_argument("source", choices=TARGETS)
    expanded.add_argument("--review-manifest", type=Path)
    expanded.add_argument("--scope", required=True)
    expanded.add_argument("--live", action="store_true", required=True)
    expanded.add_argument(
        "--pages", type=int, default=12, choices=range(1, 41), metavar="1..40"
    )
    expanded.add_argument(
        "--page-size", type=int, default=25, choices=range(1, 51), metavar="1..50"
    )
    expanded.add_argument(
        "--request-cap", type=int, default=120, choices=range(1, 121), metavar="1..120"
    )
    expanded.add_argument("--target", type=int)
    expanded.add_argument("--query")
    expanded.add_argument("--audit-count", type=int, default=0, choices=range(6))
    expanded.add_argument("--pause-after-page", type=int)
    expanded.add_argument(
        "--refresh",
        action="store_true",
        help="Refresh existing IDs without admitting new records",
    )
    expanded.add_argument(
        "--details",
        action="store_true",
        help="Enrich existing OpenML IDs using bounded detail requests",
    )
    expanded.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.command == "expand" and (args.source in BROAD_POLICIES) != bool(
        args.review_manifest
    ):
        parser.error("the new sources require --review-manifest")
    if (
        args.command == "expand"
        and args.target is not None
        and not 1 <= args.target <= TARGETS[args.source]
    ):
        parser.error("target must fit the source quota")
    if (
        args.command == "expand"
        and args.details
        and (args.source != "openml" or not args.refresh)
    ):
        parser.error("--details requires openml --refresh")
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
    if "shortlist" in result:
        print(
            json.dumps(
                {
                    "source": result["source"],
                    "shortlisted": len(result["shortlist"]),
                    "requests": result["attempt_count"],
                }
            )
        )
        return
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
        if args.command in ("expand", "discover"):
            broad = args.command == "discover" or args.review_manifest is not None
            url = engine.url
            if (
                url.database
                != (
                    "datafinder_catalog_broad"
                    if broad
                    else "datafinder_catalog_expansion"
                )
                or url.host not in (None, "localhost", "127.0.0.1", "::1")
                or url.query.keys() - {"host", "port"}
                or (
                    url.query.get("host") and not str(url.query["host"]).startswith("/")
                )
            ):
                raise ValueError("disposable_local_database_required")
            with engine.connect() as connection:
                local_connection = connection.scalar(
                    text("""
                    SELECT inet_server_addr() IS NULL OR
                           inet_server_addr() IN ('127.0.0.1'::inet, '::1'::inet)
                """)
                )
                if not local_connection:
                    raise ValueError("disposable_local_database_required")
        if args.command in ("ingest", "expand", "discover"):
            with httpx.Client(
                headers={
                    "User-Agent": (
                        "DataFinder/0.2 (https://github.com/srthota11-byte/datafinder)"
                        if args.command in ("expand", "discover")
                        else USER_AGENT
                    ),
                    "Accept": "application/json",
                    "Accept-Encoding": "identity",
                },
                timeout=REQUEST_TIMEOUT,
                follow_redirects=False,
            ) as client:
                if args.command == "discover":
                    result = discover(engine, args.source, args.scope, client)
                    emit(result, args.output)
                    return 0 if result["shortlist"] else 1
                if args.command == "expand":
                    limits = SimpleNamespace(
                        pages=args.pages,
                        page_size=args.page_size,
                        request_cap=args.request_cap,
                        target=args.target or (25 if broad else TARGETS[args.source]),
                        query=args.query,
                        audit_count=args.audit_count,
                        refresh=args.refresh,
                        **({"details": True} if args.details else {}),
                    )
                    expansion(
                        engine,
                        args.source,
                        args.scope,
                        limits,
                        client,
                        pause_after_page=args.pause_after_page,
                        review_manifest=args.review_manifest,
                    )
                else:
                    ingest(
                        engine,
                        args.source,
                        args.scope,
                        limits,
                        client,
                        resume=args.resume,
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
    return (
        1
        if args.command in ("ingest", "expand") and report["status"] != "complete"
        else 0
    )


if __name__ == "__main__":
    raise SystemExit(main())
