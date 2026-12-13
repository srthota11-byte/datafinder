"""Provider-specific public metadata adapters for catalog expansion."""

import re
from urllib.parse import quote

from .canonical import (
    Rejection,
    clean,
    count,
    dates_for,
    object_or_empty,
    safe_url,
    string_list,
)
from .providers import RequestFailure
from .source_ids import valid_id

POLICIES = {
    "dryad": ("CC0-1.0", "https://datadryad.org/terms"),
    "openml": ("CC BY (OpenML terms)", "https://www.openml.org/terms"),
    "worldbank": (
        "World Bank API terms",
        "https://data.worldbank.org/summary-terms-of-use",
    ),
    "nasa": (
        "NASA Earthdata use guidance",
        "https://www.earthdata.nasa.gov/engage/open-data-services-software-policies/data-use-guidance",
    ),
    "gbif": ("GBIF publisher attribution", "https://www.gbif.org/terms"),
}
DRYAD_BASE = "https://datadryad.org/api/v2/datasets"
OPENML_BASE = "https://www.openml.org/api/v1/json/data"
NASA_PROVIDERS = {
    "GES_DISC",
    "POCLOUD",
    "LPDAAC_ECS",
    "LPCLOUD",
    "NSIDC_CPRD",
    "NSIDC_ECS",
    "ORNL_DAAC",
}
PACES = {"dryad": 2.2, "openml": 1.1, "worldbank": 1.1, "nasa": 1.1, "gbif": 1.1}


def normalized_doi(value):
    if not isinstance(value, str):
        return None
    value = re.sub(
        r"^(?:doi:\s*|https?://(?:dx\.)?doi\.org/)",
        "",
        value.strip(),
        flags=re.IGNORECASE,
    )
    value = value.casefold()
    return value if re.fullmatch(r"10\.\d{4,9}/[-._;()/:a-z0-9]+", value) else None


def catalog_dois(canonical):
    identifiers = canonical.get("identifiers") or {}
    return {
        doi
        for key in ("doi", "concept_doi")
        if (doi := normalized_doi(identifiers.get(key)))
    }


def source_id(source, value):
    value = str(value) if type(value) is int else value
    if not valid_id(source, value):
        raise Rejection("invalid_identifier")
    return value


def dryad(raw):
    identifier = normalized_doi(raw.get("identifier"))
    current_id = source_id("dryad", raw.get("id"))
    if not identifier or not re.fullmatch(r"10\.5061/dryad\.[a-z0-9.-]+", identifier):
        raise Rejection("invalid_identifier")
    if raw.get("visibility") != "public" or raw.get("curationStatus") != "Published":
        raise Rejection("not_published_public")
    if raw.get("license") not in {
        "https://spdx.org/licenses/CC0-1.0.html",
        "https://creativecommons.org/publicdomain/zero/1.0/",
    }:
        raise Rejection("unverified_metadata_reuse")
    authors = [
        clean(
            " ".join(
                part
                for key in ("firstName", "lastName")
                if isinstance(part := author.get(key), str)
            )
        )
        for author in raw.get("authors") or []
        if isinstance(author, dict)
    ]
    return current_id, {
        "canonical_url": f"https://datadryad.org/dataset/doi:{identifier}",
        "title": clean(raw.get("title")),
        "description": clean(raw.get("abstract"), html=True),
        "creators": [name for name in authors if name] or None,
        "publisher": "Dryad",
        "version": str(raw["versionNumber"])
        if type(raw.get("versionNumber")) is int
        else None,
        "dates": dates_for(
            {
                "published": raw.get("publicationDate"),
                "modified": raw.get("lastModificationDate"),
            }
        ),
        "identifiers": {"doi": identifier},
        "tags": string_list(raw.get("keywords")),
        "byte_size": count(raw.get("storageSize")),
        "access_evidence": {
            "public_metadata": True,
            "visibility": "public",
            "curation_status": "Published",
        },
        "dataset_license": {"label": "CC0-1.0", "url": raw["license"]},
    }


def openml(raw):
    current_id = source_id("openml", raw.get("id", raw.get("did")))
    if raw.get("status") != "active" or raw.get("visibility", "public") != "public":
        raise Rejection("not_active_public")
    if (fmt := clean(raw.get("format"))) is None or fmt.casefold() not in {
        "arff",
        "csv",
        "parquet",
        "tsv",
    }:
        raise Rejection("non_tabular_or_unknown_format")
    quality = {
        item.get("name"): item.get("value")
        for item in raw.get("quality") or []
        if isinstance(item, dict)
    }
    rows = str(quality.get("NumberOfInstances", "")).removesuffix(".0")
    classes = str(quality.get("NumberOfClasses", "")).removesuffix(".0")
    task = (
        ["classification"]
        if classes.isascii() and classes.isdecimal() and int(classes) > 1
        else None
    )
    if classes == "0" and clean(raw.get("default_target_attribute")):
        task = ["regression"]
    tags = string_list(raw.get("tag"))
    task_tags = {
        "regression": "regression",
        "time-series": "time series",
        "timeseries": "time series",
        "time series": "time series",
        "time_series": "time series",
    }
    task = (
        sorted(
            set(task or [])
            | {
                task_tags[tag.casefold()]
                for tag in tags or []
                if tag.casefold() in task_tags
            }
        )
        or None
    )
    license_label = clean(raw.get("licence"))
    creator = clean(raw.get("creator"))
    doi = normalized_doi(raw.get("doi"))
    return current_id, {
        "canonical_url": f"https://www.openml.org/d/{current_id}",
        "title": clean(raw.get("name")),
        "description": clean(raw.get("description"), html=True),
        "creators": [creator] if creator else None,
        "publisher": "OpenML",
        "dates": dates_for(
            {
                "published": raw.get("upload_date"),
                "modified": raw.get("processing_date"),
            }
        ),
        "version": clean(str(raw["version"]))
        if raw.get("version") is not None
        else None,
        "identifiers": {"doi": doi} if doi else {},
        "tags": tags,
        "row_count": count(int(rows)) if re.fullmatch(r"[0-9]{1,18}", rows) else None,
        "modality": ["tabular"],
        "task": task,
        "access_evidence": {
            "public_metadata": True,
            "dataset_status": "active",
            "reported_format": fmt,
        },
        "dataset_license": {"label": license_label} if license_label else None,
        "citation": safe_url(raw.get("citation")) or clean(raw.get("citation")),
    }


def worldbank(raw):
    current_id = source_id("worldbank", raw.get("id"))
    if object_or_empty(raw.get("source")).get("id") != "2":
        raise Rejection("outside_world_development_indicators")
    provider = clean(raw.get("sourceOrganization"))
    note = clean(raw.get("sourceNote"), html=True)
    if note and re.search(
        r"permission required|all rights reserved|may not (?:be reused|redistribute)",
        note,
        re.IGNORECASE,
    ):
        raise Rejection("indicator_reuse_exception")
    # Third-party prose and series values are outside the factual metadata projection.
    own_source = provider is not None and bool(
        re.fullmatch(r"(?:The )?World Bank(?: Group)?(?:\.?)", provider, re.IGNORECASE)
    )
    return current_id, {
        "canonical_url": f"https://data.worldbank.org/indicator/{current_id}",
        "title": clean(raw.get("name")),
        "description": note if own_source else None,
        "publisher": "World Bank",
        "identifiers": {"indicator_code": current_id},
        "subjects": string_list(raw.get("topics"), "value"),
        "access_evidence": {"public_metadata": True},
        "citation": ": ".join(
            filter(None, ("The World Bank", clean(raw.get("name")), provider))
        ),
        "dataset_license": {
            "label": "CC BY 4.0 with World Bank terms",
            "url": POLICIES["worldbank"][1],
        }
        if own_source
        else None,
    }


def nasa(raw):
    meta, umm = object_or_empty(raw.get("meta")), object_or_empty(raw.get("umm"))
    current_id = source_id("nasa", meta.get("concept-id"))
    provider = meta.get("provider-id")
    constraints = object_or_empty(umm.get("UseConstraints"))
    rights = constraints.get("Description")
    rights = rights.lower() if isinstance(rights, str) else ""
    license_url = safe_url(
        object_or_empty(constraints.get("LicenseURL")).get("Linkage")
    )
    if meta.get("deleted") is not False or meta.get("concept-type") != "collection":
        raise Rejection("not_current_collection")
    if provider not in NASA_PROVIDERS or not (
        ("nasa" in rights and ("earthdata.nasa.gov" in rights or "nasa data" in rights))
        or license_url
        and license_url.startswith("https://earthdata.nasa.gov/")
    ):
        raise Rejection("unverified_metadata_reuse")
    identifier = normalized_doi(object_or_empty(umm.get("DOI")).get("DOI"))
    keywords = sorted(
        {
            term
            for row in umm.get("ScienceKeywords") or []
            if isinstance(row, dict)
            for key in ("Category", "Topic", "Term")
            if (term := clean(row.get(key)))
        }
    )
    centers = string_list(umm.get("DataCenters"), "ShortName")
    return current_id, {
        "canonical_url": f"https://search.earthdata.nasa.gov/search/granules?p={current_id}",
        "title": clean(umm.get("EntryTitle")),
        "description": clean(umm.get("Abstract"), html=True),
        "publisher": ", ".join(centers) if centers else provider,
        "version": clean(umm.get("Version")),
        "dates": dates_for({"modified": meta.get("revision-date")}),
        "identifiers": {"doi": identifier} if identifier else {},
        "subjects": keywords or None,
        "citation": next(
            iter(string_list(umm.get("CollectionCitations"), "Title") or []), None
        ),
        "access_evidence": {"public_metadata": True, "provider_id": provider},
        "dataset_license": {
            "label": "Provider use constraints",
            **({"url": license_url} if license_url else {}),
        },
    }


def gbif(raw):
    current_id = source_id("gbif", raw.get("key"))
    if raw.get("deleted"):
        raise Rejection("withdrawn")
    license_url = raw.get("license")
    match = re.fullmatch(
        r"https?://creativecommons[.]org/(publicdomain/zero/1[.]0|licenses/by/4[.]0)(?:/legalcode)?/?",
        license_url or "",
    )
    if not match:
        raise Rejection("unverified_metadata_reuse")
    license_label = "CC0-1.0" if match[1].startswith("publicdomain") else "CC-BY-4.0"
    publisher = clean(raw.get("publishingOrganizationTitle"))
    identifier = normalized_doi(raw.get("doi"))
    citation = clean(object_or_empty(raw.get("citation")).get("text"))
    return current_id, {
        "canonical_url": f"https://www.gbif.org/dataset/{current_id}",
        "title": clean(raw.get("title")),
        "publisher": publisher,
        "dates": dates_for(
            {"published": raw.get("publicationDate"), "modified": raw.get("modified")}
        ),
        "identifiers": {"doi": identifier} if identifier else {},
        "subjects": [kind] if (kind := clean(raw.get("type"))) else None,
        "citation": citation
        or ": ".join(filter(None, (publisher, clean(raw.get("title")), identifier))),
        "access_evidence": {
            "public_metadata": True,
            **(
                {"publishing_country": country}
                if (country := clean(raw.get("publishingCountry")))
                else {}
            ),
        },
        "dataset_license": {
            "label": license_label,
            "url": "https://creativecommons.org/" + match[1] + "/",
        },
    }


MAPPERS = {
    "dryad": dryad,
    "openml": openml,
    "worldbank": worldbank,
    "nasa": nasa,
    "gbif": gbif,
}


def page_rows(source, network, page, size, query):
    offset = (page - 1) * size
    if source == "dryad":
        url = "https://datadryad.org/api/v2/search" if query else DRYAD_BASE
        params = {"page": page, "per_page": size, **({"q": query} if query else {})}
        result = object_or_empty(network.get(url, page, "list", params=params))
        return object_or_empty(result.get("_embedded")).get("stash:datasets", []), url
    if source == "openml":
        filter_path = f"/tag/{quote(query, safe='')}" if query else ""
        url = f"{OPENML_BASE}/list/status/active{filter_path}/limit/{size}/offset/{offset}"
        try:
            result = network.get(url, page, "list")
        except RequestFailure as error:
            if error.code == "http_412":
                return [], url
            raise
        return object_or_empty(object_or_empty(result).get("data")).get(
            "dataset", []
        ), url
    if source == "worldbank":
        if query and not re.fullmatch(r"[0-9]{1,3}", query):
            raise ValueError("World Bank topic must be a numeric topic ID")
        url = (
            f"https://api.worldbank.org/v2/topic/{query}/indicator"
            if query
            else "https://api.worldbank.org/v2/sources/2/indicators"
        )
        response = network.get(
            url, page, "list", params={"format": "json", "page": page, "per_page": size}
        )
        return response[1] if isinstance(response, list) and len(
            response
        ) == 2 else None, url
    if source == "nasa":
        provider, _, keyword = (query or "GES_DISC").partition(":")
        if provider not in NASA_PROVIDERS:
            raise ValueError("Unreviewed NASA CMR provider")
        url = "https://cmr.earthdata.nasa.gov/search/collections.umm_json"
        params = {
            "provider": provider,
            "page_num": page,
            "page_size": size,
            "sort_key": "short_name",
        }
        if keyword:
            params["keyword"] = keyword
        result = object_or_empty(network.get(url, page, "list", params=params))
        return result.get("items"), url
    if source == "gbif":
        url = "https://api.gbif.org/v1/dataset/search"
        params = {"limit": size, "offset": offset}
        if query:
            params["publishingCountry"] = query
        result = object_or_empty(network.get(url, page, "list", params=params))
        return result.get("results"), url
    raise ValueError("Unknown expansion source")
