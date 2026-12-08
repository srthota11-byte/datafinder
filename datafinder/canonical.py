"""Allowlisted provider metadata, with source field evidence."""

import hashlib
import json
import re
from datetime import datetime
from html.parser import HTMLParser
from urllib.parse import unquote, urlsplit

from pydantic import BaseModel, Field


class Rejection(ValueError):
    """Code safe to store or show without the rejected input."""


class SourceDate(BaseModel):
    value: str
    precision: str


class FileMetadata(BaseModel):
    name: str | None = None
    format: str | None = None
    byte_size: int | None = None
    row_count: int | None = None
    access: str | None = None


class DatasetMetadata(BaseModel):
    source: str
    source_id: str
    canonical_url: str
    title: str
    description: str | None = None
    creators: list[str] | None = None
    publisher: str | None = None
    dates: dict[str, SourceDate] = Field(default_factory=dict)
    version: str | None = None
    identifiers: dict[str, str] = Field(default_factory=dict)
    tags: list[str] | None = None
    subjects: list[str] | None = None
    modality: list[str] | None = None
    task: list[str] | None = None
    byte_size: int | None = None
    row_count: int | None = None
    documentation: list[str] | None = None
    license: dict[str, str] | None = None
    metadata_reuse: str = "CC0-1.0"
    access: str = "unknown"
    access_evidence: dict[str, str | bool] = Field(default_factory=dict)
    files: list[FileMetadata] | None = None


def object_or_empty(value):
    return value if isinstance(value, dict) else {}


def record_id(value):
    if type(value) is int and 0 < value < 10**20:
        return str(value)
    if isinstance(value, str) and re.fullmatch(r"[1-9][0-9]{0,19}", value):
        return value
    return None


def count(value):
    return value if type(value) is int and 0 <= value < 2**63 else None


class PlainText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.hidden = None

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "template"):
            self.hidden = tag
        elif not self.hidden and tag in (
            "p",
            "div",
            "li",
            "br",
            "tr",
            "td",
            "h1",
            "h2",
            "h3",
        ):
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag == self.hidden:
            self.hidden = None
        elif not self.hidden and tag in (
            "p",
            "div",
            "li",
            "tr",
            "td",
            "h1",
            "h2",
            "h3",
        ):
            self.parts.append(" ")

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


EMAIL = re.compile(r"[^\s<>@]+@[^\s<>@]+", re.UNICODE)
LINK = re.compile(r"""(?i)(?:[a-z][a-z\d+.-]*://|mailto:|www\.|//)[^\s<>"']+""")
BARE_LINK = re.compile(r"""(?i)\b(?:[\w-]+\.)+[a-z]{2,}(?=[:/?#])[:/?#][^\s<>"']*""")
CONTACT = re.compile(
    r"(?i)\b(?:tel(?:ephone)?|phone|fax|mobile)(?:\s*(?:number|no\.?))?\s*:?\s*\+?[0-9][0-9(). -]{5,}[0-9]"
)


def clean(value, *, html=False):
    if not isinstance(value, str):
        return None
    # Remove URL attributes with the HTML parser and redact free-text URLs too.
    if html or re.search(r"</?[a-zA-Z][^>]*>", value):
        parser = PlainText()
        parser.feed(value)
        parser.close()
        value = "".join(parser.parts)
    decoded = unquote(value)
    if decoded != value and (
        EMAIL.search(decoded) or LINK.search(decoded) or BARE_LINK.search(decoded)
    ):
        value = decoded
    value = CONTACT.sub("", EMAIL.sub("", BARE_LINK.sub("", LINK.sub("", value))))
    value = "".join(
        character
        for character in value
        if character.isprintable() or character.isspace()
    )
    return " ".join(value.split()) or None


def string_list(value, key=None):
    if not isinstance(value, list):
        return None
    entries = (clean(object_or_empty(item).get(key) if key else item) for item in value)
    return sorted({entry for entry in entries if entry})


def dates_for(entries):
    result = {}
    for name, value in entries.items():
        if not isinstance(value, str):
            continue
        try:
            if re.fullmatch(r"\d{4}(?:-\d\d(?:-\d\d)?)?", value):
                parts = value.split("-")
                datetime(*[int(part) for part in (parts + ["01", "01"])[:3]])
                precision = {1: "year", 2: "month", 3: "day"}[len(parts)]
            elif re.fullmatch(
                r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d(?::\d\d(?:\.\d+)?)?(?:Z|[+-]\d\d:\d\d)?",
                value,
            ):
                datetime.fromisoformat(value)
                precision = "timestamp"
            else:
                continue
        except ValueError:
            continue
        result[name] = SourceDate(value=value, precision=precision)
    return result


def safe_url(value):
    if not isinstance(value, str) or not value.isascii():
        return None
    if any(char.isspace() for char in value) or re.search(r"[\\<>@%?#]|//", value[8:]):
        # Query strings, fragments, escaped paths and credentials are never persisted.
        return None
    try:
        parsed = urlsplit(value)
        if (
            parsed.scheme == "https"
            and parsed.netloc == parsed.hostname
            and parsed.hostname
            and not parsed.query
            and not parsed.fragment
        ):
            return parsed
    except ValueError:
        pass
    return None


def figshare_url(value, source_id):
    parsed = safe_url(value)
    if parsed and parsed.hostname != "figshare.com":
        raise Rejection("institutional_tenant")
    if not parsed or not re.fullmatch(
        rf"/articles/(?:[a-zA-Z0-9_.~()-]+/){{1,2}}{source_id}(?:/[1-9][0-9]*)?/?",
        parsed.path,
    ):
        raise Rejection("invalid_public_url")
    if {"..", "."}.intersection(parsed.path.split("/")):
        raise Rejection("invalid_public_url")
    return parsed.geturl()


def doi(value):
    if isinstance(value, str) and re.fullmatch(
        r"10\.\d{4,9}/[A-Za-z0-9._;()/+:~-]+", value
    ):
        return value
    return None


def license_for(value, label_key, url_key):
    evidence = {"label": clean(value.get(label_key))}
    url = safe_url(value.get(url_key))
    if url and url.hostname in {
        "creativecommons.org",
        "www.creativecommons.org",
        "spdx.org",
        "opensource.org",
    }:
        evidence["url"] = url.geturl()
    return {key: item for key, item in evidence.items() if item} or None


def files_for(value, *, zenodo):
    if not isinstance(value, list):
        return None
    files = []
    for item in value:
        if not isinstance(item, dict):
            continue
        if zenodo:
            name, format_, size = item.get("key"), item.get("type"), item.get("size")
            access = None
        else:
            name, format_, size = (
                item.get("name"),
                item.get("mimetype"),
                item.get("size"),
            )
            access = "external" if item.get("is_link_only") is True else None
        file = FileMetadata(
            name=clean(name),
            format=clean(format_),
            byte_size=count(size),
            access=access,
        )
        if any(entry is not None for entry in file.model_dump().values()):
            files.append(file)
    return sorted(files, key=lambda file: json.dumps(file.model_dump(), sort_keys=True))


def zenodo_fields(record, source_id):
    metadata = object_or_empty(record.get("metadata"))
    if object_or_empty(metadata.get("resource_type")).get("type") != "dataset":
        raise Rejection("wrong_dataset_type")
    declaration = clean(metadata.get("access_right"))
    identifiers = {
        "doi": doi(record.get("doi")) or doi(metadata.get("doi")),
        "concept_doi": doi(record.get("conceptdoi")),
        "concept_record_id": record_id(record.get("conceptrecid")),
    }
    fields = {
        "canonical_url": f"https://zenodo.org/records/{source_id}",
        "title": clean(metadata.get("title")),
        "description": clean(metadata.get("description"), html=True),
        "creators": string_list(metadata.get("creators"), "name"),
        "publisher": clean(metadata.get("publisher")),
        "dates": dates_for(
            {
                "published": metadata.get("publication_date"),
                "created": record.get("created"),
                "updated": record.get("updated"),
                "embargo_end": metadata.get("embargo_date"),
            }
        ),
        "version": clean(metadata.get("version")),
        "identifiers": {key: value for key, value in identifiers.items() if value},
        "tags": string_list(metadata.get("keywords")),
        "subjects": string_list(metadata.get("subjects"), "term"),
        "license": license_for(object_or_empty(metadata.get("license")), "id", "url"),
        "access": {
            "open": "open",
            "restricted": "restricted",
            "closed": "closed",
            "embargoed": "embargoed",
        }.get(declaration, "unknown"),
        "access_evidence": {"access_right": declaration} if declaration else {},
        "files": files_for(record.get("files"), zenodo=True),
    }
    paths = {
        "canonical_url": "id (derived public record URL)",
        "title": "metadata.title",
        "description": "metadata.description (plain text)",
        "creators": "metadata.creators[].name",
        "publisher": "metadata.publisher",
        "dates": "metadata.publication_date, created, updated, metadata.embargo_date",
        "version": "metadata.version",
        "identifiers": "doi or metadata.doi, conceptdoi, conceptrecid",
        "tags": "metadata.keywords",
        "subjects": "metadata.subjects[].term",
        "license": "metadata.license.{id,url}",
        "access": "metadata.access_right",
        "access_evidence": "metadata.access_right",
        "files": "files[].{key,type,size}",
    }
    return fields, paths


def figshare_fields(record, source_id):
    if record.get("is_confidential") is True or record.get("is_public") is False:
        raise Rejection("nonpublic_metadata")
    if type(record.get("defined_type")) is not int or record["defined_type"] != 3:
        raise Rejection("wrong_dataset_type")
    url = figshare_url(record.get("url_public_html"), source_id)
    access_evidence = {
        key: record[key]
        for key in (
            "is_public",
            "is_embargoed",
            "is_metadata_record",
            "download_disabled",
            "has_linked_file",
        )
        if type(record.get(key)) is bool
    }
    embargo_type = clean(record.get("embargo_type"))
    if embargo_type:
        access_evidence["embargo_type"] = embargo_type
    access = "unknown"
    if access_evidence.get("is_metadata_record"):
        access = "metadata_only"
    elif access_evidence.get("is_embargoed"):
        access = "embargoed"
    elif access_evidence.get("download_disabled"):
        access = "restricted"
    elif access_evidence.get("has_linked_file"):
        access = "external"
    elif (
        access_evidence.get("is_public") is True
        and access_evidence.get("is_embargoed") is False
        and access_evidence.get("download_disabled") is False
        and isinstance(record.get("files"), list)
        and any(
            isinstance(file, dict) and file.get("is_link_only") is False
            for file in record["files"]
        )
    ):
        access = "open"
    identifiers = {
        "doi": doi(record.get("doi")),
        "related_resource_doi": doi(record.get("resource_doi")),
    }
    version = record_id(record.get("version")) or clean(record.get("version"))
    fields = {
        "canonical_url": url,
        "title": clean(record.get("title")),
        "description": clean(record.get("description"), html=True),
        "creators": string_list(record.get("authors"), "full_name"),
        "publisher": clean(record.get("publisher")),
        "dates": dates_for(
            {
                "published": record.get("published_date"),
                "created": record.get("created_date"),
                "updated": record.get("modified_date"),
                "embargo_end": record.get("embargo_date"),
            }
        ),
        "version": version,
        "identifiers": {key: value for key, value in identifiers.items() if value},
        "tags": string_list(record.get("tags")),
        "subjects": string_list(record.get("categories"), "title"),
        "license": license_for(object_or_empty(record.get("license")), "name", "url"),
        "access": access,
        "access_evidence": access_evidence,
        "byte_size": count(record.get("size")),
        "files": files_for(record.get("files"), zenodo=False),
    }
    paths = {
        "canonical_url": "url_public_html",
        "title": "title",
        "description": "description (plain text)",
        "creators": "authors[].full_name",
        "publisher": "publisher",
        "dates": "published_date, created_date, modified_date, embargo_date",
        "version": "version",
        "identifiers": "doi, resource_doi",
        "tags": "tags",
        "subjects": "categories[].title",
        "license": "license.{name,url}",
        "access": "access_evidence and files[].is_link_only (mapped)",
        "access_evidence": "is_public, is_embargoed, is_metadata_record, download_disabled, has_linked_file, embargo_type",
        "byte_size": "size (article bytes)",
        "files": "files[].{name,mimetype,size,is_link_only}",
    }
    return fields, paths


MAPPERS = {"zenodo": zenodo_fields, "figshare": figshare_fields}


def normalize(source, source_id, detail):
    if not isinstance(detail, dict) or record_id(detail.get("id")) != source_id:
        raise Rejection("invalid_detail_id")
    fields, paths = MAPPERS[source](detail, source_id)
    if not fields["title"]:
        raise Rejection("missing_title")
    # Classify only a declared README filename in the eligible file entries.
    files = fields["files"]
    if files is not None:
        fields["documentation"] = sorted(
            {
                file.name
                for file in files
                if file.name
                and re.fullmatch(
                    r"(?i)readme(?:\.[a-z0-9]+)?", file.name.rsplit("/", 1)[-1]
                )
            }
        )
        paths["documentation"] = "files[] (README filename signal)"
    dataset = DatasetMetadata(source=source, source_id=source_id, **fields).model_dump()
    evidence = {
        key: {"path": path, "value": dataset[key]}
        for key, path in paths.items()
        if dataset.get(key) not in (None, {})
    }
    fingerprint = hashlib.sha256(
        json.dumps(
            dataset,
            sort_keys=True,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        ).encode()
    ).hexdigest()
    return dataset, evidence, fingerprint
