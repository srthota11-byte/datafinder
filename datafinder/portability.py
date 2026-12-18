"""Versioned, read-only export and comparison projection."""

import re
from typing import Literal

from pydantic import Field, ValidationError
from sqlalchemy import select

from .catalog import DatasetDetail, Source, detail
from .loading import LoadingGrant, python_loader
from .profile_contract import FileFormat, ProfileFile, ReportModel
from .profiles import current_row, matches_named_grant, profiles_for
from .schema import ProfileAttempt, ProfileGrant
from .source_ids import PATH_ID, valid_id

FILE_KEY = re.compile(r"[A-Za-z0-9-]{1,64}")
ProfileStatus = Literal[
    "missing",
    "file_unavailable",
    "completed",
    "stale",
    "failed",
    "interrupted",
    "running",
]


class SelectionError(ValueError):
    pass


class RecordRef(ReportModel):
    source: Source
    source_record_id: str = Field(pattern=PATH_ID)


class ProfileOption(ReportModel):
    file_id: str
    file_name: str
    file_format: FileFormat
    status: ProfileStatus


class LoadRecipe(ReportModel):
    kind: Literal["verified_local_file"] = "verified_local_file"
    source_landing: str
    version_doi: str
    attribution: str
    license_id: str
    license_url: str
    file_sha256: str
    python: str


class ProfileSelection(ReportModel):
    status: ProfileStatus
    selected_file_id: str | None
    files: list[ProfileOption]
    report: ProfileFile | None = None
    loader: LoadRecipe | None = None


class ExportSide(ReportModel):
    ref: RecordRef
    status: Literal["available", "unavailable"]
    dataset: DatasetDetail | None
    profile: ProfileSelection


class PortableExport(ReportModel):
    schema_version: Literal[1] = 1
    kind: Literal["dataset", "comparison"]
    records: list[ExportSide] = Field(min_length=1, max_length=2)


def record_ref(value):
    source, _, source_id = value.partition(":")
    if not valid_id(source, source_id):
        raise SelectionError("Use an exact provider and record ID.")
    return RecordRef(source=source, source_record_id=source_id)


def selected_records(left, right=None, left_file=None, right_file=None):
    if right is None and right_file is not None:
        raise SelectionError("Select the second dataset before choosing its file.")
    choices = [(record_ref(left), left_file)]
    if right is not None:
        choices.append((record_ref(right), right_file))
        if choices[0][0] == choices[1][0]:
            raise SelectionError("Choose two distinct datasets.")
    if any(key is not None and not FILE_KEY.fullmatch(key) for _, key in choices):
        raise SelectionError("Choose a valid file identifier.")
    return choices


def loading_recipe(connection, ref, dataset, profile):
    if (
        ref.source not in {"zenodo", "uci", "hydroshare"}
        or profile.report is None
        or not profile.file_sha256
    ):
        return None
    current = current_row(connection, ref.source, ref.source_record_id)
    attestation = connection.scalar(
        select(ProfileGrant.attestation)
        .join(ProfileAttempt, ProfileAttempt.id == ProfileGrant.attempt_id)
        .where(
            ProfileAttempt.revision_id == current.revision_id,
            ProfileAttempt.file_id == profile.file_id,
            ProfileAttempt.file_sha256 == profile.file_sha256,
            ProfileAttempt.finished_at == profile.finished_at,
            ProfileAttempt.status == "completed",
        )
    )
    if not attestation:
        return None
    try:
        grant = LoadingGrant.model_validate(attestation)
    except ValidationError:
        return None
    citation = grant.attribution
    if ref.source == "zenodo":
        if (
            dataset.file_license_status != "declared"
            or dataset.access != "open"
            or not dataset.file_license_evidence
            or citation.source != "zenodo"
            or grant.checksum_sha256 != profile.file_sha256
            or citation.license_id != dataset.file_license_evidence.reviewed_id
            or citation.source_landing != dataset.canonical_url
            or citation.version_doi != dataset.identifiers.get("doi")
            or grant.options.mode != profile.report.metrics.scope
            or grant.options.limits != profile.report.limits
        ):
            return None
    elif not matches_named_grant(
        grant,
        ref.source,
        ref.source_record_id,
        dataset.canonical_url,
        dataset.identifiers.get("doi"),
        profile.file_sha256,
        profile.report,
    ):
        return None
    code = python_loader(
        file_name=profile.file_name,
        file_id=profile.file_id,
        file_format=profile.file_format,
        checksum=profile.file_sha256,
        input_bytes=profile.report.input_bytes,
        parser_version=profile.report.metrics.parser_version,
        options=grant.options,
        attribution=citation,
    )
    return LoadRecipe(
        source_landing=citation.source_landing,
        version_doi=citation.version_doi,
        attribution=citation.attribution,
        license_id=citation.license_id,
        license_url=citation.license_url,
        file_sha256=profile.file_sha256,
        python=code,
    )


def export_side(connection, ref, file_id):
    dataset = detail(connection, ref.source, ref.source_record_id)
    if dataset is None:
        profile = ProfileSelection(status="missing", selected_file_id=file_id, files=[])
        return ExportSide(ref=ref, status="unavailable", dataset=None, profile=profile)
    files = profiles_for(connection, ref.source, ref.source_record_id).files
    options = [
        ProfileOption(
            file_id=file.file_id,
            file_name=file.file_name,
            file_format=file.file_format,
            status=file.status,
        )
        for file in files
    ]
    if file_id is None:
        selected = next(
            (entry for entry in files if entry.status == "completed"),
            files[0] if files else None,
        )
    else:
        selected = next((entry for entry in files if entry.file_id == file_id), None)
    if selected is None:
        profile = ProfileSelection(
            status="missing" if file_id is None else "file_unavailable",
            selected_file_id=file_id,
            files=options,
        )
    else:
        completed = (
            selected
            if selected.status == "completed" and selected.report is not None
            else None
        )
        profile = ProfileSelection(
            status=selected.status,
            selected_file_id=selected.file_id,
            files=options,
            report=completed,
            loader=loading_recipe(connection, ref, dataset, completed)
            if completed
            else None,
        )
    return ExportSide(ref=ref, status="available", dataset=dataset, profile=profile)


def create_export(connection, choices):
    return PortableExport(
        kind="dataset" if len(choices) == 1 else "comparison",
        records=[export_side(connection, ref, file_id) for ref, file_id in choices],
    )
