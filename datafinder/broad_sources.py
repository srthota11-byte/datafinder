"""Bounded metadata discovery and review for additional local catalog sources."""

import hashlib
import json
import re
from urllib.parse import urlsplit

from .canonical import DatasetMetadata, Rejection, clean, dates_for, doi, string_list
from .source_ids import ID_PATTERNS, valid_id

DATACITE = "https://api.datacite.org/dois"
DATACITE_TERMS = "https://support.datacite.org/docs/harvesting-datacite-doi-metadata"
POLICIES = {
    "uci": ("DataCite DOI metadata (CC0)", DATACITE_TERMS),
    "harvard": ("DataCite DOI metadata (CC0)", DATACITE_TERMS),
    "cern": ("CC0-1.0", "https://opendata.cern.ch/docs/terms-of-use"),
    "census": (
        "U.S. Census public-use statement",
        "https://www.census.gov/about/policies/citation.html",
    ),
    "pangaea": ("DataCite DOI metadata (CC0)", DATACITE_TERMS),
    "hydroshare": ("DataCite DOI metadata (CC0)", DATACITE_TERMS),
}
PREFIXES = {
    "uci": "10.24432",
    "harvard": "10.7910",
    "pangaea": "10.1594",
    "hydroshare": "10.4211",
}
TOPICS = {
    "uci": (
        "classification",
        "regression",
        '"time series"',
        "environment",
        "energy",
        "recognition",
        "traffic",
        "electricity",
        "weather",
        "sensor",
        "air quality",
        "concrete",
        "wine",
        "music",
        "financial",
        "forest",
    ),
    "harvard": ("agriculture", "education", "economics", "environment", "government"),
    "pangaea": ("ocean", "soil", "atmosphere", "pollen", "temperature"),
    "hydroshare": ("groundwater", "streamflow", "flood", "snow", "water quality"),
}
LANDINGS = {
    "uci": "https://archive.ics.uci.edu/dataset/",
    "harvard": "https://dataverse.harvard.edu/dataset.xhtml?persistentId=doi:10.7910/DVN/",
    "cern": "https://opendata.cern.ch/record/",
    "pangaea": "https://doi.pangaea.de/10.1594/PANGAEA.",
    "hydroshare": "https://www.hydroshare.org/resource/",
    "census": "https://api.census.gov/data/",
}


def landing_url(source, source_id):
    if not valid_id(source, source_id):
        raise Rejection("invalid_source_id")
    base = LANDINGS[source]
    if source == "census":
        return base + source_id.replace(".", "/") + ".html"
    return base + source_id + ("/" if source == "hydroshare" else "")


def matching_landing(source, source_id, value):
    if not isinstance(value, str) or not value.isascii():
        return False
    expected = landing_url(source, source_id)
    if source == "uci":
        # UCI redirects the ID-only link to the human-readable resource slug.
        return bool(re.fullmatch(re.escape(expected) + r"(?:/[a-zA-Z0-9+_-]+)?", value))
    return value == expected


def searchable_sources_sql():
    """Use the same identity/landing templates for reviewed catalog reads."""
    clauses = []
    for source, base in LANDINGS.items():
        identity = "d.source_id"
        suffix = "/" if source == "hydroshare" else ""
        if source == "census":
            identity = "replace(d.source_id, '.', '/')"
            suffix = ".html"
        url = f"r.canonical->>'canonical_url' = '{base}' || {identity} || '{suffix}'"
        if source == "uci":
            escaped = base.replace(".", "[.]")
            url = (
                f"r.canonical->>'canonical_url' ~ ('^{escaped}' || "
                "d.source_id || '(/[a-zA-Z0-9+_-]+)?$')"
            )
        clauses.append(
            f"OR (d.source = '{source}' AND d.source_id ~ '^{ID_PATTERNS[source]}$' "
            f"AND r.canonical->>'metadata_reuse' = '{POLICIES[source][0]}' AND ({url}))"
        )
    return "\n".join(clauses)


def requests_for(source):
    if source in PREFIXES:
        for topic in TOPICS[source]:
            yield (
                DATACITE,
                {
                    "query": f"prefix:{PREFIXES[source]} AND types.resourceTypeGeneral:Dataset AND ({topic})",
                    "page[size]": 32,
                },
            )
    elif source == "cern":
        for experiment in ("ALICE", "ATLAS", "CMS", "LHCb", "OPERA"):
            for page in (1, 2):
                yield (
                    "https://opendata.cern.ch/api/records/",
                    {
                        "type": "Dataset",
                        "experiment": experiment,
                        "size": 8,
                        "page": page,
                    },
                )
    elif source == "census":
        for year in (2024, 2023):
            yield f"https://api.census.gov/data/{year}.json", {}


def dataset_license(rights):
    for right in rights or []:
        value = right.get("rightsUri", "")
        match = re.fullmatch(
            r"https?://creativecommons[.]org/(licenses/(by|by-sa|by-nc|by-nc-sa)/4[.]0|publicdomain/zero/1[.]0)/?",
            value,
        )
        if match:
            label = "CC0-1.0" if match[2] is None else f"CC-{match[2].upper()}-4.0"
            return {"label": label, "url": f"https://creativecommons.org/{match[1]}/"}
    return None


def citation(creators, title, publisher, year, identifier):
    return ". ".join(
        filter(None, [", ".join(creators or []), year, title, publisher, identifier])
    )


def map_datacite(source, row):
    raw = row["attributes"]
    identifier = doi(raw.get("doi"))
    if not identifier or raw.get("state") != "findable":
        raise Rejection("doi_not_findable")
    upstream = urlsplit(raw.get("url") or "")
    prefix = {
        "harvard": ("dataverse.harvard.edu", r"10[.]7910/dvn/([a-z0-9]{6})"),
        "pangaea": ("doi.pangaea.de", r"10[.]1594/pangaea[.]([1-9][0-9]*)"),
        "hydroshare": ("www.hydroshare.org", r"10[.]4211/hs[.]([a-f0-9]{32})"),
    }
    if source == "uci":
        identity = re.fullmatch(r"/dataset/([1-9][0-9]*)(?:/[^/]+)?", upstream.path)
        host = "archive.ics.uci.edu"
    else:
        host, pattern = prefix[source]
        identity = re.fullmatch(pattern, identifier)
    if upstream.hostname != host or not identity:
        raise Rejection("wrong_repository_or_id")
    source_id = identity[1].upper() if source == "harvard" else identity[1]
    if source == "harvard" and not upstream.query.upper().endswith(identifier.upper()):
        raise Rejection("wrong_repository_or_id")
    if source == "hydroshare" and upstream.path.rstrip("/") != f"/resource/{source_id}":
        raise Rejection("wrong_repository_or_id")
    if source == "pangaea" and upstream.path.lower() != f"/{identifier}":
        raise Rejection("wrong_repository_or_id")
    publisher_raw = raw.get("publisher")
    publisher = clean(
        publisher_raw.get("name") if isinstance(publisher_raw, dict) else publisher_raw
    )
    creators = list(
        dict.fromkeys(
            filter(
                None, (clean(person.get("name")) for person in raw.get("creators", []))
            )
        )
    )
    title = clean(raw["titles"][0]["title"])
    year = str(raw.get("publicationYear") or "")
    terms = POLICIES[source][1]
    return source_id, {
        "title": title,
        "creators": creators or None,
        "publisher": publisher,
        "identifiers": {"doi": identifier},
        "citation": citation(creators, title, publisher, year, identifier),
        "dataset_license": dataset_license(raw.get("rightsList")),
        "dates": dates_for({"published": year, "updated": raw.get("updated")}),
        "version": clean(raw.get("version")),
        "subjects": string_list(raw.get("subjects"), "subject"),
        "description": next(
            (
                clean(entry.get("description"))
                for entry in raw.get("descriptions", [])
                if entry.get("descriptionType") == "Abstract"
            ),
            None,
        ),
        "metadata_reuse_url": terms,
    }


def map_cern(row):
    raw = row["metadata"]
    if raw.get("type", {}).get("primary") != "Dataset":
        raise Rejection("not_dataset")
    source_id = str(row["id"])
    title = clean(raw.get("title"))
    identifier = doi(raw.get("doi"))
    creators = string_list(raw.get("authors"), "name")
    collaborators = raw.get("collaboration")
    if isinstance(collaborators, list):
        creators = (
            creators or string_list(collaborators, "name") or string_list(collaborators)
        )
    if isinstance(collaborators, dict):
        name = clean(collaborators.get("name"))
        creators = creators or ([name] if name else None)
    year = str(raw.get("publication_year") or "")
    fields = {
        "title": title,
        "creators": creators,
        "publisher": "CERN Open Data",
        "identifiers": {"doi": identifier} if identifier else {},
        "dates": dates_for({"published": year, "updated": row.get("updated")}),
        "citation": citation(creators, title, "CERN Open Data", year, identifier),
        "dataset_license": dataset_license(
            [{"rightsUri": "https://creativecommons.org/publicdomain/zero/1.0/"}]
        ),
    }
    experiment = clean(raw.get("experiment"))
    if experiment:
        fields["subjects"] = [experiment]
    return source_id, fields


def map_census(raw, endpoint):
    year = endpoint.rsplit("/", 1)[-1].removesuffix(".json")
    path = raw.get("c_dataset", [])
    provider_id = raw.get("identifier", "")
    source_id = ".".join([year, *path])
    if (
        raw.get("rights") != "public"
        or raw.get("c_isMicrodata") is True
        or raw.get("c_isAvailable") is False
        or not re.fullmatch(
            r"https://api[.]census[.]gov/data/id/[A-Z0-9]+", provider_id
        )
        or not any(
            item.get("accessURL")
            == landing_url("census", source_id).removesuffix(".html")
            for item in raw.get("distribution", [])
        )
    ):
        raise Rejection("not_public_aggregate_api_record")
    title = clean(raw.get("title"))
    return source_id, {
        "title": title,
        "description": clean(raw.get("description")),
        "creators": ["U.S. Census Bureau"],
        "publisher": "U.S. Census Bureau",
        "citation": citation(
            ["U.S. Census Bureau"], title, None, year, provider_id.rsplit("/", 1)[-1]
        ),
        "identifiers": {"census": provider_id.rsplit("/", 1)[-1]},
        "version": year,
        "dates": dates_for(
            {"issued": raw.get("issued"), "updated": raw.get("modified")}
        ),
        "subjects": string_list(raw.get("keyword")),
    }


def discovered(source, raw, endpoint):
    if source == "cern":
        source_id, metadata = map_cern(raw)
    elif source == "census":
        source_id, metadata = map_census(raw, endpoint)
    else:
        source_id, metadata = map_datacite(source, raw)
    if not metadata["title"]:
        raise Rejection("missing_title")
    url = landing_url(source, source_id)
    metadata["dates"] = {
        name: value.model_dump() for name, value in metadata["dates"].items()
    }
    return {
        "source": source,
        "source_id": source_id,
        "url": url,
        "title": metadata["title"],
        "doi": metadata["identifiers"].get("doi"),
        "metadata": metadata,
        "endpoint": endpoint,
        "reuse_url": POLICIES[source][1],
    }


def reviewed_dataset_license(source, declared, rights):
    """Use explicit dataset declarations and preserve conditional or conflicting evidence."""
    if source == "uci":
        if any("cc by-sa" in line.casefold() for line in rights):
            return None
        if any(
            "this dataset is licensed under a creative commons attribution 4.0 international"
            in line.casefold()
            for line in rights
        ):
            return dataset_license(
                [{"rightsUri": "https://creativecommons.org/licenses/by/4.0/"}]
            )
    elif source == "pangaea":
        if any("moratorium" in line.casefold() for line in rights):
            return None
        for version, label in (("4.0", "International"), ("3.0", "Unported")):
            if (
                f"Creative Commons Attribution {version} {label} (CC-BY-{version})"
                in rights
            ):
                return {
                    "label": f"CC-BY-{version}",
                    "url": f"https://creativecommons.org/licenses/by/{version}/",
                }
    elif source == "hydroshare" and any(
        line.startswith("No reuse license is specified here.") for line in rights
    ):
        return None
    return declared


def reviewed_record(source, row):
    source_id = row["source_id"]
    review = row["review"]
    final_url = review.get("final_url")
    if (
        row["source"] != source
        or review.get("result") != "page_opened"
        or review.get("status") != 200
        or review.get("title_match") is not True
        or not matching_landing(source, source_id, final_url)
        or row["url"] != landing_url(source, source_id)
        or row["reuse_url"] != POLICIES[source][1]
    ):
        raise Rejection("unverified_landing_or_reuse")
    evidence = {
        "endpoint": row["endpoint"],
        "original_source_url": row["url"],
        "metadata_reuse_url": POLICIES[source][1],
        "metadata_only": True,
        "landing_review": review,
    }
    allowed = (
        "title",
        "description",
        "creators",
        "publisher",
        "identifiers",
        "version",
        "subjects",
        "dates",
    )
    metadata = DatasetMetadata(
        source=source,
        source_id=source_id,
        canonical_url=final_url,
        metadata_reuse=POLICIES[source][0],
        access_evidence={"public_metadata": True, "metadata_url": final_url},
        **{
            field: row["metadata"][field]
            for field in allowed
            if field in row["metadata"]
        },
    ).model_dump()
    license_at_dataset_level = reviewed_dataset_license(
        source, row["metadata"].get("dataset_license"), review.get("rights", [])
    )
    metadata.update(
        citation=row["metadata"]["citation"],
        dataset_license=license_at_dataset_level,
        metadata_reuse_url=POLICIES[source][1],
        record_kind="dataset",
    )
    fingerprint = hashlib.sha256(
        json.dumps(metadata, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()
    return source_id, metadata, evidence, fingerprint


def discover(engine, source, scope, client):
    """Collect an ordered shortlist using the ingestion request journal."""
    from itertools import zip_longest
    from types import SimpleNamespace

    from sqlalchemy import select

    from .expansion_sources import catalog_dois
    from .freeze import catalog_rows
    from .ingest import RequestJournal, source_writer, utc_now
    from .providers import Network, RequestFailure
    from .schema import Run

    # DataCite serves multiple sources through one shared host budget and pace.
    cap = 24
    with source_writer(engine, "expansion") as session:
        journal_source = "datacite" if source in PREFIXES else source
        run = session.scalar(select(Run).filter_by(source=journal_source, scope=scope))
        requests = list(requests_for(source))
        config = {
            "source": source,
            "requests": [[url, params] for url, params in requests],
            "request_cap": cap,
        }
        if run is None:
            run = Run(source=journal_source, scope=scope, config=config)
            session.add(run)
            session.commit()
        elif run.config != config:
            raise ValueError("resume_config_mismatch")
        network = Network(
            client, 1.2, RequestJournal(session, run, SimpleNamespace(request_cap=cap))
        )
        baseline = list(catalog_rows(session))
        ids = {(row.source, row.source_id) for row in baseline}
        dois = {
            identifier for row in baseline for identifier in catalog_dois(row.canonical)
        }

        def title_key(title):
            return re.sub(r"[\W_]+", "", title.casefold())

        titles = {title_key(row.canonical["title"]) for row in baseline}
        excluded, pages, attempts = [], [], []
        for page, (endpoint, params) in enumerate(requests, 1):
            try:
                payload = network.get(endpoint, page, "discovery", params=params)
            except RequestFailure as error:
                attempts.append(
                    {"url": endpoint, "params": params, "result": error.code}
                )
                if error.code in {"retry_after_pending", "request_cap", "http_429"}:
                    break
                continue
            rows = (
                payload["hits"]["hits"]
                if source == "cern"
                else payload["dataset"]
                if source == "census"
                else payload["data"]
            )
            attempts.append(
                {"url": endpoint, "params": params, "result": "ok", "rows": len(rows)}
            )
            mapped = []
            for raw in rows:
                try:
                    record = discovered(source, raw, endpoint)
                except (Rejection, KeyError, TypeError, AttributeError) as error:
                    excluded.append(
                        {
                            "reason": str(error)
                            if isinstance(error, Rejection)
                            else "invalid_metadata",
                            "upstream_id": raw.get("id", raw.get("identifier")),
                        }
                    )
                else:
                    mapped.append(record)
            pages.append(mapped)
        shortlist = []
        for group in zip_longest(*pages):
            for record in filter(None, group):
                key = (source, record["source_id"])
                identifier = record["doi"]
                title = title_key(record["title"])
                if key in ids:
                    reason = "duplicate_source_id"
                elif identifier and identifier in dois:
                    reason = "duplicate_doi"
                elif title in titles:
                    reason = "uncertain_title_overlap"
                elif re.search(
                    r"\b(?:test dataset|test data set|dummy data|probe fn)\b",
                    record["title"],
                    re.IGNORECASE,
                ):
                    reason = "test_or_placeholder"
                else:
                    reason = None
                if reason:
                    excluded.append(
                        {
                            "reason": reason,
                            **{
                                field: record[field]
                                for field in ("source_id", "title", "doi", "url")
                            },
                        }
                    )
                    continue
                ids.add(key)
                titles.add(title)
                if identifier:
                    dois.add(identifier)
                shortlist.append(record)
        run.status = "complete" if shortlist else "blocked"
        run.stopped_at = utc_now()
        session.commit()
        return {
            "source": source,
            "scope": scope,
            "attempt_count": run.request_count,
            "requests": attempts,
            "excluded": excluded,
            "shortlist": shortlist,
        }
