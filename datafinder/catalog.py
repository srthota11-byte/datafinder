"""Read-only contracts and SQL shared by the API and retrieval benchmark."""

import re
from time import perf_counter
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_serializer,
)
from sqlalchemy import text

from .broad_sources import searchable_sources_sql
from .canonical import Rejection, SourceDate, doi, figshare_url
from .source_ids import valid_id
from .vector_query import (
    CANDIDATE_DEPTH,
    EMBEDDING_MATCH,
    RRF_K,
    pool_sql,
    vector_literal,
)

Source = Literal[
    "figshare",
    "zenodo",
    "dryad",
    "openml",
    "worldbank",
    "nasa",
    "gbif",
    "uci",
    "harvard",
    "cern",
    "census",
    "pangaea",
    "hydroshare",
]
Access = Literal[
    "open", "restricted", "closed", "embargoed", "metadata_only", "external", "unknown"
]
License = Literal["CC0-1.0", "CC-BY-4.0", "CC-BY-SA-4.0", "MIT", "Apache-2.0"]
Ranker = Literal["substring", "fts", "semantic", "hybrid"]
Sort = Literal["relevance", "title", "size_asc", "size_desc"]
Unknown = Literal["access", "license", "format", "size"]
Format = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        to_lower=True,
        min_length=1,
        max_length=100,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9.+/_-]*$",
    ),
]

LICENSE_ALIASES = {
    "CC0-1.0": ["cc0", "cc0-1.0", "cc-zero"],
    "CC-BY-4.0": ["cc-by-4.0", "cc by 4.0"],
    "CC-BY-SA-4.0": ["cc-by-sa-4.0", "cc by-sa 4.0"],
    "MIT": ["mit", "mit-license", "mit license"],
    "Apache-2.0": ["apache-2.0", "apache2.0", "apache 2.0"],
}


class SearchParams(BaseModel):
    model_config = ConfigDict(extra="forbid")
    q: str = Field("", max_length=200)
    ranker: Ranker = "fts"
    source: list[Source] = Field(default_factory=list, max_length=13)
    access: list[Access] = Field(default_factory=list, max_length=7)
    license: list[License] = Field(default_factory=list, max_length=5)
    format: list[Format] = Field(default_factory=list, max_length=8)
    max_bytes: int | None = Field(None, ge=0, le=2**63 - 1)
    include_unknown: list[Unknown] = Field(default_factory=list, max_length=4)
    sort: Sort = "relevance"
    page: int = Field(1, ge=1, le=1000)
    page_size: int = Field(15, ge=1, le=50)

    @field_validator("q")
    @classmethod
    def safe_query(cls, value):
        if "\0" in value:
            raise ValueError("The query contains a NUL character.")
        return value.strip()


class LicenseEvidence(BaseModel):
    label: str
    reviewed_id: License | None
    scope: Literal["source record"] = "source record"


class DatasetSummary(BaseModel):
    source: Source
    source_record_id: str
    canonical_url: str | None
    title: str
    description: str | None
    published: SourceDate | None
    metadata_reuse: str
    file_license_evidence: LicenseEvidence | None
    access: Access
    size_bytes: int | None
    formats: list[str]


class PublicFile(BaseModel):
    name: str | None
    format: str | None
    size_bytes: int | None
    row_count: int | None
    access: str | None


class DatasetDetail(DatasetSummary):
    metadata_reuse_url: str | None = None
    dataset_license: dict[str, str] | None = None
    citation: str | None = None
    record_kind: str | None = None
    access_evidence: dict[str, str | bool] | None = None

    @model_serializer(mode="wrap")
    def preserve_legacy_detail(self, handler):
        result = handler(self)
        if self.record_kind is None:
            for name in (
                "metadata_reuse_url",
                "dataset_license",
                "citation",
                "record_kind",
                "access_evidence",
            ):
                result.pop(name, None)
        return result

    file_license_status: Literal[
        "declared",
        "unmapped",
        "unknown",
        "unresolved",
        "non_comparable",
        "confirmed_contradiction",
    ]
    creators: list[str] | None
    publisher: str | None
    source_version: str | None
    identifiers: dict[str, str]
    tags: list[str] | None
    subjects: list[str] | None
    row_count: int | None
    modality: list[str] | None
    task: list[str] | None
    documentation_signals: list[str] | None
    files: list[PublicFile] | None


class SearchHit(DatasetSummary):
    record_kind: Literal["dataset", "indicator", "collection"]
    profile_available: bool | None = None
    score: float | None
    match_fields: list[str]
    unknown_filters: list[Unknown]


class SearchPage(BaseModel):
    items: list[SearchHit]
    total: int
    page: int
    page_size: int


class Health(BaseModel):
    status: Literal["ok"]


# A newer revision disqualifies the old one even when the newer value fails a filter.
CURRENT = (
    """
    FROM datasets d JOIN revisions r ON r.dataset_id = d.id
    WHERE NOT EXISTS (
        SELECT 1 FROM revisions newer WHERE newer.dataset_id = r.dataset_id AND newer.ordinal > r.ordinal
    )
    AND (
      (r.canonical->>'metadata_reuse' = 'CC0-1.0' AND d.source_id ~ '^[1-9][0-9]{0,19}$' AND (
        (d.source = 'zenodo' AND r.canonical->>'canonical_url' = 'https://zenodo.org/records/' || d.source_id)
        OR (d.source = 'figshare' AND r.canonical->>'canonical_url' ~ (
            '^https://figshare[.]com/articles/([A-Za-z0-9_.~()-]+/){1,2}' ||
            d.source_id || '(/[1-9][0-9]*)?/?$'
        ) AND r.canonical->>'canonical_url' !~ '/[.]{1,2}/')
      ))
      OR (d.source = 'dryad' AND d.source_id ~ '^[1-9][0-9]{0,19}$'
          AND r.canonical->>'metadata_reuse' = 'CC0-1.0'
          AND r.canonical->>'canonical_url' ~ '^https://datadryad[.]org/dataset/doi:10[.]5061/dryad[.][a-z0-9.-]+$')
      OR (d.source = 'openml' AND d.source_id ~ '^[1-9][0-9]{0,19}$'
          AND r.canonical->>'metadata_reuse' = 'CC BY (OpenML terms)'
          AND r.canonical->>'canonical_url' = 'https://www.openml.org/d/' || d.source_id)
      OR (d.source = 'worldbank' AND d.source_id ~ '^[A-Z0-9]+([._-][A-Z0-9]+)*$'
          AND r.canonical->>'metadata_reuse' = 'World Bank API terms'
          AND r.canonical->>'canonical_url' = 'https://data.worldbank.org/indicator/' || d.source_id)
      OR (d.source = 'nasa' AND d.source_id ~ '^C[0-9]+-[A-Z0-9_]+$'
          AND r.canonical->>'metadata_reuse' = 'NASA Earthdata use guidance'
          AND r.canonical->>'canonical_url' = 'https://search.earthdata.nasa.gov/search/granules?p=' || d.source_id)
      OR (d.source = 'gbif' AND d.source_id ~ '^[a-f0-9]{8}(-[a-f0-9]{4}){3}-[a-f0-9]{12}$'
          AND r.canonical->>'metadata_reuse' = 'GBIF publisher attribution'
          AND r.canonical->>'canonical_url' = 'https://www.gbif.org/dataset/' || d.source_id)
"""
    + searchable_sources_sql()
    + """
    )
    AND NOT coalesce((r.canonical->>'withdrawn')::boolean, false)
"""
)

TEXT_FIELDS = {
    "title": "r.canonical->>'title'",
    "tags": "array_to_string(ARRAY(SELECT jsonb_array_elements_text(NULLIF(r.canonical->'tags', 'null'))), ' ')",
    "subjects": "array_to_string(ARRAY(SELECT jsonb_array_elements_text(NULLIF(r.canonical->'subjects', 'null'))), ' ')",
    "description": "r.canonical->>'description'",
}

SORT_SQL = {
    "relevance": "score DESC NULLS LAST, lower((canonical->>'title') COLLATE pg_catalog.pg_c_utf8) COLLATE \"C\", source, source_id",
    "title": "lower((canonical->>'title') COLLATE pg_catalog.pg_c_utf8) COLLATE \"C\", source, source_id",
    "size_asc": "dataset_bytes ASC NULLS LAST, source, source_id",
    "size_desc": "dataset_bytes DESC NULLS LAST, source, source_id",
}


def identifier_for(query):
    if any(
        valid_id(source, query)
        for source in ("zenodo", "nasa", "gbif", "census", "hydroshare")
    ) or ("." in query and valid_id("worldbank", query)):
        return "id", query
    bare = re.sub(
        r"^(?:doi:\s*|https?://(?:dx\.)?doi\.org/)",
        "",
        query,
        count=1,
        flags=re.IGNORECASE,
    )
    if doi(bare):
        return "doi", bare.casefold()
    return None, query


def ranking(params):
    query = params.q
    identifier, query = identifier_for(query)
    if not query:
        return "TRUE", "NULL::double precision", "ARRAY[]::text[]", query
    if identifier == "id":
        return "d.source_id = :q", "1.0", "ARRAY['source_record_id']", query
    if identifier == "doi":
        match = """(
            lower(r.canonical->'identifiers'->>'doi') = :q OR
            lower(r.canonical->'identifiers'->>'concept_doi') = :q
        )"""
        return match, "1.0", "ARRAY['doi']", query
    if params.ranker == "substring":
        matches = {
            name: f"strpos(lower(coalesce({expr}, '') COLLATE pg_catalog.pg_c_utf8), lower(CAST(:q AS text) COLLATE pg_catalog.pg_c_utf8)) > 0"
            for name, expr in TEXT_FIELDS.items()
        }
        predicate = " OR ".join(matches.values())
        weights = {"title": 8, "tags": 4, "subjects": 4, "description": 1}
        score = " + ".join(
            f"CASE WHEN {expr} THEN {weights[name]} ELSE 0 END"
            for name, expr in matches.items()
        )
    else:
        tsquery = "plainto_tsquery('pg_catalog.english', :q)"
        predicate = f"numnode({tsquery}) > 0 AND r.search_vector @@ {tsquery}"
        score = f"ts_rank(r.search_vector, {tsquery})"
        matches = {
            name: f"""tsvector_to_array(to_tsvector('pg_catalog.english', coalesce({expr}, '')))
                && tsvector_to_array(to_tsvector('pg_catalog.english', :q))"""
            for name, expr in TEXT_FIELDS.items()
        }
    fields = ", ".join(
        f"CASE WHEN {expr} THEN '{name}' END" for name, expr in matches.items()
    )
    return predicate, score, f"array_remove(ARRAY[{fields}], NULL)", query


class ExperimentalUnavailable(Exception):
    pass


def needs_embedding(params):
    return (
        params.ranker in {"semantic", "hybrid"}
        and bool(params.q)
        and identifier_for(params.q)[0] is None
    )


CATALOG_SOURCE_COUNTS = text(f"""
    SELECT d.source, count(*) AS count
    {CURRENT}
    GROUP BY d.source
""")


def source_counts(connection):
    return dict(connection.execute(CATALOG_SOURCE_COUNTS).tuples().all())


def public_profile_attempts(dataset_id, revision_id):
    # Both readers use the latest attempt per file, preferring the current revision.
    return f"""
        SELECT DISTINCT ON (p.file_id) p.file_id, p.file_name, p.file_format,
            p.source_version, p.file_sha256, p.status, p.revision_id,
            p.started_at, p.finished_at, p.report
        FROM profile_attempts p JOIN revisions r ON r.id = p.revision_id
        WHERE r.dataset_id = {dataset_id}
        ORDER BY p.file_id, (p.revision_id = {revision_id}) DESC, r.ordinal DESC,
                 p.started_at DESC, p.id DESC
        LIMIT 12
    """


PROFILE_AVAILABILITY = f"""
    , CASE WHEN paged.id IS NOT NULL THEN
        paged.license_status = 'declared' AND paged.canonical->>'access' = 'open'
        AND EXISTS (
            SELECT 1 FROM ({public_profile_attempts("(SELECT dataset_id FROM revisions WHERE id = paged.id)", "paged.id")}) attempt
            WHERE attempt.revision_id = paged.id AND attempt.status = 'completed'
        )
    END AS profile_available
"""


def search_statement(
    params,
    *,
    vector=None,
    encoder=None,
    candidate_depth=None,
    rrf_k=None,
    include_profile_availability=False,
):
    predicate, score, matches, query = ranking(params)
    binds = {
        "q": query,
        "page_size": params.page_size,
        "offset": (params.page - 1) * params.page_size,
    }
    candidate_join = ""
    distance = ""
    pool = ""
    result_set = "filtered"
    if vector is not None:
        binds.update(
            embedding=vector_literal(vector),
            candidate_depth=candidate_depth or CANDIDATE_DEPTH,
            encoder_key=encoder.key,
            model_revision=encoder.revision,
        )
        candidate_join = f"LEFT JOIN revision_embeddings e ON {EMBEDDING_MATCH}"
        distance = ", (e.embedding <=> CAST(:embedding AS vector(384))) AS distance"
        if params.ranker == "hybrid":
            binds["rrf_k"] = rrf_k or RRF_K
        if params.ranker == "semantic":
            score, matches = "NULL::double precision", "ARRAY[]::text[]"
        else:
            score = f"CASE WHEN {predicate} THEN {score} END"
        predicate = "TRUE"
        pool = pool_sql(params.ranker)
        result_set = "pool"
    license_cases = []
    for index, (license_id, aliases) in enumerate(LICENSE_ALIASES.items()):
        binds[f"aliases_{index}"] = aliases
        # License identifiers come only from the application constant above.
        license_cases.append(f"WHEN label = ANY(:aliases_{index}) THEN '{license_id}'")
    license_case = (
        "CASE WHEN license_status = 'declared' THEN CASE "
        + " ".join(license_cases)
        + " END END"
    )
    filters = []
    unknown_fields = []
    criteria = {
        "source": ("source = ANY(:source)", None, params.source),
        "access": ("access = ANY(:access)", "access = 'unknown'", params.access),
        "license": (
            "reviewed_license = ANY(:license)",
            "reviewed_license IS NULL",
            params.license,
        ),
        "format": (
            "normalized_formats && CAST(:format AS text[])",
            "cardinality(normalized_formats) = 0",
            params.format,
        ),
        "size": ("dataset_bytes <= :size", "dataset_bytes IS NULL", params.max_bytes),
    }
    for key, (check, unknown, selection) in criteria.items():
        if selection is None or selection == []:
            continue
        binds[key] = selection
        if unknown and key in params.include_unknown:
            check = f"({check} OR {unknown})"
            unknown_fields.append(f"CASE WHEN {unknown} THEN '{key}' END")
        filters.append(check)
    checks = " AND ".join(filters) or "TRUE"
    missing = "array_remove(ARRAY[" + ", ".join(unknown_fields) + "]::text[], NULL)"
    order = SORT_SQL[params.sort]
    current = CURRENT.replace(
        "WHERE NOT EXISTS", candidate_join + " WHERE NOT EXISTS", 1
    )
    profile = PROFILE_AVAILABILITY if include_profile_availability else ""
    sql = f"""
        WITH candidates AS (
            SELECT d.source, d.source_id, r.id, r.canonical,
                ({score})::double precision AS score, {matches} AS match_fields,
                lower(trim(r.canonical->'license'->>'label')) AS label,
                datafinder_license_evidence(r.id) AS license_status,
                coalesce(r.canonical->>'access', 'unknown') AS access,
                (r.canonical->>'byte_size')::bigint AS dataset_bytes {distance}
            {current}
            AND ({predicate})
        ), annotated AS (
            SELECT c.*, {license_case} AS reviewed_license,
                ARRAY(SELECT DISTINCT lower(trim(f.format)) FROM revision_files f
                    WHERE f.revision_id = c.id AND trim(f.format) <> ''
                    AND lower(trim(f.format)) NOT IN ('unknown', 'undefined')) AS normalized_formats
            FROM candidates c
        ), filtered AS (
            SELECT *, {missing} AS unknown_filters FROM annotated WHERE {checks}
        ){pool}, paged AS (
            SELECT * FROM {result_set} ORDER BY {order} LIMIT :page_size OFFSET :offset
        )
        SELECT paged.*, totals.total {profile} FROM (SELECT count(*) AS total FROM {result_set}) totals
        LEFT JOIN paged ON true ORDER BY {order}
    """
    # SQLAlchemy accepts extra binds, but avoid them to keep driver calls auditable.
    return text(sql), binds


def reviewed_license(label):
    return next(
        (
            key
            for key, values in LICENSE_ALIASES.items()
            if label.strip().lower() in values
        ),
        None,
    )


# The ingestion adapters keep the provider URL as the catalog identity. Only
# release-reviewed alternatives can replace it in the public projection.
PUBLISHER_PATHS = {
    "ipt.jbrj.gov.br": r"/reflora/resource\?r=[a-zA-Z0-9_-]+",
    "ipt.saiab.ac.za": r"/resource\?r=[a-zA-Z0-9_-]+",
    "ipt.vtatlasoflife.org": r"/resource\?r=[a-zA-Z0-9_-]+",
    "ipt-obis.gbif.us": r"/resource\?r=[a-zA-Z0-9_-]+",
    "ipt.gbif.us": r"/resource\?r=[a-zA-Z0-9_-]+",
    "collections.ala.org.au": r"/public/show/dr[0-9]+",
    "zenodo.org": r"/records/[1-9][0-9]*",
    "tb.plazi.org": r"/GgServer/summary/[A-Fa-f0-9]{32}",
}


def verified_landing_url(source, source_id, value):
    if not isinstance(value, str) or not value.isascii():
        return None
    try:
        parts = urlsplit(value)
    except ValueError:
        return None
    if parts.scheme != "https" or parts.fragment or value != parts.geturl():
        return None
    if (
        source == "worldbank"
        and valid_id(source, source_id)
        and value
        == (
            "https://databank.worldbank.org/metadataglossary/world-development-indicators/series/"
            + source_id
        )
    ):
        return value
    if source == "gbif":
        pattern = PUBLISHER_PATHS.get(parts.netloc)
        path = parts.path + ("?" + parts.query if parts.query else "")
        if pattern and re.fullmatch(pattern, path):
            return value
    return None


def public_summary(source, source_id, canonical, license_status="declared"):
    url = verified_landing_url(source, source_id, canonical.get("verified_landing_url"))
    if url is None:
        url = canonical["canonical_url"]
    if source == "figshare":
        try:
            url = figshare_url(url, source_id)
        except Rejection:
            url = None
    label = (canonical.get("license") or {}).get("label")
    formats = sorted(
        {
            item["format"]
            for item in canonical.get("files") or []
            if item.get("format")
            and item["format"].strip().lower() not in {"undefined", "unknown"}
        },
        key=lambda value: (value.lower(), value),
    )
    return DatasetSummary(
        source=source,
        source_record_id=source_id,
        canonical_url=url,
        title=canonical["title"],
        description=canonical.get("description"),
        published=(canonical.get("dates") or {}).get("published"),
        metadata_reuse=canonical["metadata_reuse"],
        file_license_evidence=LicenseEvidence(
            label=label,
            reviewed_id=reviewed_license(label)
            if license_status == "declared"
            else None,
        )
        if label
        else None,
        access=canonical.get("access", "unknown"),
        size_bytes=canonical.get("byte_size"),
        formats=formats,
    )


def vectors_available(connection, encoder):
    current = CURRENT.replace(
        "WHERE NOT EXISTS",
        f"JOIN revision_embeddings e ON {EMBEDDING_MATCH} WHERE NOT EXISTS",
        1,
    )
    return connection.scalar(
        text(f"SELECT EXISTS (SELECT 1 {current})"),
        {"encoder_key": encoder.key, "model_revision": encoder.revision},
    )


def prepare_vector(params, encoder, timing=None):
    if not needs_embedding(params):
        return None
    if encoder is None:
        raise ExperimentalUnavailable(
            "Experimental ranking requires an enabled local model."
        )
    started = perf_counter()
    try:
        (vector,) = encoder.encode([params.q])
    except Exception as exc:
        raise ExperimentalUnavailable(
            "The local query encoder is unavailable."
        ) from exc
    if timing is not None:
        timing["encoding_ms"] = (perf_counter() - started) * 1000
    return vector


def record_kind(canonical):
    kind = canonical.get("record_kind")
    return kind if kind in ("indicator", "collection") else "dataset"


def search(
    connection,
    params,
    *,
    encoder=None,
    timing=None,
    candidate_depth=None,
    rrf_k=None,
    include_profile_availability=False,
):
    vector = prepare_vector(params, encoder, timing)
    if vector is not None and not vectors_available(connection, encoder):
        raise ExperimentalUnavailable(
            "There are no current embeddings for the active model."
        )
    statement, binds = search_statement(
        params,
        vector=vector,
        encoder=encoder,
        candidate_depth=candidate_depth,
        rrf_k=rrf_k,
        include_profile_availability=include_profile_availability,
    )
    rows = connection.execute(statement, binds).mappings().all()
    return SearchPage(
        items=[
            SearchHit(
                **public_summary(
                    row.source, row.source_id, row.canonical, row.license_status
                ).model_dump(),
                record_kind=record_kind(row.canonical),
                profile_available=row.get("profile_available"),
                score=row.score,
                match_fields=row.match_fields,
                unknown_filters=row.unknown_filters,
            )
            for row in rows
            if row.id is not None
        ],
        total=rows[0].total,
        page=params.page,
        page_size=params.page_size,
    )


DETAIL = text(f"""
    SELECT d.source, d.source_id, r.id AS revision_id, r.dataset_id, r.canonical,
        datafinder_license_evidence(r.id) AS license_status
    {CURRENT}
    AND d.source = :source AND d.source_id = :source_id
""")


def detail(connection, source, source_id):
    row = (
        connection.execute(DETAIL, {"source": source, "source_id": source_id})
        .mappings()
        .one_or_none()
    )
    if row is None:
        return None
    metadata = row.canonical
    summary = public_summary(source, source_id, metadata, row.license_status)
    status = row.license_status
    if status == "declared":
        if summary.file_license_evidence is None:
            status = "unknown"
        elif summary.file_license_evidence.reviewed_id is None:
            status = "unmapped"
    fields = (
        "creators",
        "publisher",
        "tags",
        "subjects",
        "row_count",
        "modality",
        "task",
    )
    raw_files = metadata.get("files")
    return DatasetDetail(
        **summary.model_dump(),
        file_license_status=status,
        **{field: metadata.get(field) for field in fields},
        source_version=metadata.get("version"),
        identifiers={
            key: value
            for key, value in (metadata.get("identifiers") or {}).items()
            if key
            in {
                "doi",
                "concept_doi",
                "concept_record_id",
                "related_resource_doi",
                "indicator_code",
            }
        },
        documentation_signals=metadata.get("documentation"),
        **{
            name: metadata.get(name)
            for name in (
                "metadata_reuse_url",
                "dataset_license",
                "citation",
                "record_kind",
                "access_evidence",
            )
            if name in metadata and "record_kind" in metadata
        },
        files=None
        if raw_files is None
        else [
            PublicFile(
                name=file.get("name"),
                format=file.get("format"),
                size_bytes=file.get("byte_size"),
                row_count=file.get("row_count"),
                access=file.get("access"),
            )
            for file in raw_files
        ],
    )
