"""Provider identities used by search, details and portability."""

import re

NUMERIC_ID = r"[1-9][0-9]{0,19}"
ID_PATTERNS = {
    "zenodo": NUMERIC_ID,
    "figshare": NUMERIC_ID,
    "uci": NUMERIC_ID,
    "harvard": r"[A-Z0-9]{6}",
    "cern": NUMERIC_ID,
    "census": r"[0-9]{4}(?:[.][a-z0-9_-]+)+",
    "pangaea": NUMERIC_ID,
    "hydroshare": r"[a-f0-9]{32}",
    "dryad": NUMERIC_ID,
    "openml": NUMERIC_ID,
    "worldbank": r"[A-Z0-9]+(?:[._-][A-Z0-9]+)*",
    "nasa": r"C[0-9]+-[A-Z0-9_]+",
    "gbif": r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}",
}
PATH_ID = r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$"


def valid_id(source, value):
    return (
        isinstance(value, str)
        and len(value) <= 64
        and bool(source in ID_PATTERNS and re.fullmatch(ID_PATTERNS[source], value))
    )
