"""Verified operator-approved inputs. No caller-supplied download locators."""

import hashlib
import os
import stat
import time
from datetime import date
from pathlib import Path
from urllib.parse import quote, urljoin, urlsplit

import httpx
from pydantic import BaseModel, ConfigDict, Field, model_validator
from typing import Literal

from .profile_contract import FileFormat, PUBLIC_NAME
from .providers import retry_delay

ZENODO = "https://zenodo.org"
TIMEOUT = httpx.Timeout(12, connect=5)
TRANSFER_DEADLINE = 30
MAX_REDIRECTS = 2
ATTEMPTS = 2


class ProfileFailure(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


class ApprovedFile(BaseModel):
    model_config = ConfigDict(extra="forbid")
    approval_id: str = Field(pattern=r"^[a-z0-9-]{1,64}$")
    source: Literal["zenodo"]
    record_id: str = Field(pattern=r"^[1-9][0-9]{0,19}$")
    revision_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    landing_page: str
    record_doi: str
    source_version: str | None = Field(max_length=120)
    file_id: str = Field(
        pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
    )
    file_name: str = Field(pattern=PUBLIC_NAME)
    file_format: FileFormat
    declared_bytes: int | None = Field(ge=1)
    declared_type_basis: Literal["provider_type", "documented_file_extension"]
    provider_checksum: str | None = Field(
        pattern=r"^(md5:[0-9a-f]{32}|sha256:[0-9a-f]{64})$"
    )
    approved_on: date
    permission: Literal["CC-BY-4.0", "CC0-1.0"]
    license_url: str
    scope: Literal["named_public_file_in_versioned_record"]
    public_access_confirmed: Literal[True]
    personal_or_sensitive_review: Literal["cleared_by_public_documentation"]
    approval_note: str = Field(min_length=20, max_length=600)
    attribution: str | None = Field(None, min_length=3, max_length=350)

    @model_validator(mode="after")
    def binds_exact_record(self):
        expected_license = {
            "CC-BY-4.0": "https://creativecommons.org/licenses/by/4.0/",
            "CC0-1.0": "https://creativecommons.org/publicdomain/zero/1.0/",
        }
        if (
            self.landing_page != f"{ZENODO}/records/{self.record_id}"
            or self.record_doi != f"10.5281/zenodo.{self.record_id}"
            or self.license_url != expected_license[self.permission]
            or Path(self.file_name).suffix.lower() != "." + self.file_format
        ):
            raise ValueError("approval_must_bind_a_supported_file_version")
        return self


class ApprovalManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: Literal[1]
    approved: list[ApprovedFile] = Field(max_length=12)


def detect_format(name):
    suffix = Path(name).suffix.lower()
    if suffix not in {".csv", ".parquet"}:
        raise ProfileFailure("unsupported_format")
    return suffix[1:]


def verify_destination(entry, url):
    try:
        dest = urlsplit(url)
    except ValueError:
        raise ProfileFailure("blocked_destination") from None
    filename = quote(entry.file_name, safe="")
    paths = {
        f"/api/records/{entry.record_id}/files/{filename}/content",
        f"/records/{entry.record_id}/files/{filename}",
    }
    if not (
        dest.scheme == "https"
        and dest.netloc == "zenodo.org"
        and dest.path in paths
        and not dest.fragment
        and dest.query in {"", "download=1"}
    ):
        raise ProfileFailure("blocked_destination")


def verified_stream(response, target, entry, maximum, started, clock):
    if response.headers.get("content-encoding", "identity").lower() != "identity":
        raise ProfileFailure("unsupported_content_encoding")
    size_header = response.headers.get("content-length")
    if size_header and (not size_header.isdecimal() or int(size_header) > maximum):
        raise ProfileFailure("input_limit")
    provider_algo, _, provider_checksum = (entry.provider_checksum or "").partition(":")
    provider_digest = (
        hashlib.new(provider_algo, usedforsecurity=False) if provider_algo else None
    )
    sha = hashlib.sha256()
    count = 0
    with target.open("wb") as out:
        for chunk in response.iter_bytes():
            if clock() - started > TRANSFER_DEADLINE:
                raise ProfileFailure("acquisition_timeout")
            count += len(chunk)
            if count > maximum:
                raise ProfileFailure("input_limit")
            sha.update(chunk)
            if provider_digest:
                provider_digest.update(chunk)
            out.write(chunk)
    if (
        not count
        or (size_header and int(size_header) != count)
        or (entry.declared_bytes is not None and entry.declared_bytes != count)
    ):
        raise ProfileFailure("byte_count_mismatch")
    if provider_digest and provider_digest.hexdigest() != provider_checksum:
        raise ProfileFailure("checksum_mismatch")
    return sha.hexdigest(), count


def download(client, entry, target, maximum, *, clock=time.monotonic, sleep=time.sleep):
    from datetime import datetime, timezone

    if entry.declared_bytes is not None and entry.declared_bytes > maximum:
        raise ProfileFailure("input_limit")
    first = f"{ZENODO}/api/records/{entry.record_id}/files/{quote(entry.file_name, safe='')}/content"
    started = clock()
    next_request = started
    try:
        for attempt in range(ATTEMPTS):
            url = first
            for redirects in range(MAX_REDIRECTS + 1):
                verify_destination(entry, url)
                delay = next_request - clock()
                if delay > 0:
                    sleep(delay)
                if clock() - started > TRANSFER_DEADLINE:
                    raise ProfileFailure("acquisition_timeout")
                next_request = clock() + 2.1
                try:
                    with client.stream(
                        "GET",
                        url,
                        follow_redirects=False,
                        headers={"Accept-Encoding": "identity"},
                    ) as response:
                        if response.status_code in {301, 302, 303, 307, 308}:
                            if redirects == MAX_REDIRECTS or not response.headers.get(
                                "location"
                            ):
                                raise ProfileFailure("redirect_limit")
                            url = urljoin(url, response.headers["location"])
                            verify_destination(entry, url)
                            continue
                        if (
                            response.status_code in {408, 429, 500, 502, 503, 504}
                            and attempt + 1 < ATTEMPTS
                        ):
                            delay = retry_delay(
                                response.headers, datetime.now(timezone.utc)
                            )
                            if delay > min(8, TRANSFER_DEADLINE - (clock() - started)):
                                raise ProfileFailure("retry_after_exceeds_budget")
                            next_request = max(next_request, clock() + delay)
                            break
                        if response.status_code != 200:
                            raise ProfileFailure(
                                "provider_access_denied"
                                if response.status_code in {401, 403}
                                else "provider_file_unavailable"
                            )
                        return verified_stream(
                            response, target, entry, maximum, started, clock
                        )
                except (
                    httpx.TimeoutException,
                    httpx.NetworkError,
                    httpx.RemoteProtocolError,
                ):
                    if attempt + 1 == ATTEMPTS:
                        raise ProfileFailure("acquisition_transport") from None
                    break
        raise ProfileFailure("acquisition_transport")
    except BaseException:
        target.unlink(missing_ok=True)
        raise


def stage_fixture(source, target, maximum):
    sha = hashlib.sha256()
    count = 0
    descriptor = os.open(source, os.O_RDONLY | os.O_NONBLOCK)
    try:
        with os.fdopen(descriptor, "rb") as stream, target.open("wb") as out:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise ProfileFailure("fixture_must_be_regular")
            while chunk := stream.read(65536):
                count += len(chunk)
                if count > maximum:
                    raise ProfileFailure("input_limit")
                sha.update(chunk)
                out.write(chunk)
    except BaseException:
        target.unlink(missing_ok=True)
        raise
    return sha.hexdigest(), count
