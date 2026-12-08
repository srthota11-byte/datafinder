"""Compare a fresh detail observation with stored fields without retaining it."""

from collections import Counter

from .canonical import clean


def compare(value, expected):
    if expected is None:
        return "unknown" if value is None else "mismatch"
    return "match" if value == expected else "mismatch"


def check_detail(source, source_id, record, canonical):
    if not isinstance(record, dict) or str(record.get("id")) != source_id:
        return {"detail": "invalid_audit_detail"}
    zenodo = source == "zenodo"
    metadata = record.get("metadata") if zenodo else record
    if not isinstance(metadata, dict):
        return {"detail": "invalid_audit_metadata"}

    if zenodo:
        upstream_url = (
            (record.get("links") or {}).get("self_html")
            if isinstance(record.get("links"), dict)
            else None
        )
        access = metadata.get("access_right")
        if access not in ("open", "embargoed", "restricted", "closed"):
            access = None
        size = None
    else:
        upstream_url = record.get("url_public_html")
        size = record.get("size")
        access = None
        blocked = {
            "is_metadata_record": "metadata_only",
            "is_embargoed": "embargoed",
            "download_disabled": "restricted",
            "has_linked_file": "external",
        }
        for field, state in blocked.items():
            if record.get(field) is True:
                access = state
                break
        files = record.get("files")
        if access is None and (
            record.get("is_public") is True
            and record.get("is_embargoed") is False
            and record.get("download_disabled") is False
            and isinstance(files, list)
            and any(
                isinstance(file, dict) and file.get("is_link_only") is False
                for file in files
            )
        ):
            access = "open"
    license_data = metadata.get("license")
    label = None
    if isinstance(license_data, dict):
        label = clean(license_data.get("id" if zenodo else "name"))
    raw_files = record.get("files")
    name_key = "key" if zenodo else "name"
    expected_sizes = Counter(
        (clean(file.get(name_key)), file["size"])
        for file in (raw_files if isinstance(raw_files, list) else [])
        if isinstance(file, dict)
        and type(file.get("size")) is int
        and file["size"] >= 0
    )
    actual_sizes = Counter(
        (file["name"], file["byte_size"])
        for file in canonical["files"] or []
        if file["byte_size"] is not None
    )
    stored_access = canonical["access"] if canonical["access"] != "unknown" else None
    reported_rows = metadata.get("row_count")
    return {
        "title": compare(canonical["title"], clean(metadata.get("title"))),
        "canonical_url": compare(canonical["canonical_url"], upstream_url)
        if upstream_url
        else "source_url_unavailable",
        "access": compare(stored_access, access),
        "license_label": compare((canonical["license"] or {}).get("label"), label),
        "record_bytes": compare(canonical["byte_size"], size),
        "file_bytes": compare(actual_sizes or None, expected_sizes or None),
        "row_count": compare(canonical["row_count"], reported_rows),
    }
