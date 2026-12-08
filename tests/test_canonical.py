import json

import pytest

from datafinder.canonical import Rejection, normalize


def test_zenodo_nullable_precision_concept_and_provenance(zenodo):
    canonical, evidence, fingerprint = normalize("zenodo", "101", zenodo())
    assert canonical["identifiers"] == {
        "doi": "10.1234/dataset.101",
        "concept_doi": "10.1234/dataset.100",
        "concept_record_id": "100",
    }
    assert canonical["dates"] == {
        "published": {"value": "2026-03", "precision": "month"}
    }
    assert canonical["publisher"] is None
    assert canonical["row_count"] is None
    assert canonical["byte_size"] is None
    assert canonical["files"][0]["byte_size"] == 2
    assert evidence["license"]["path"] == "metadata.license.{id,url}"
    assert evidence["files"]["value"] == canonical["files"]
    assert len(fingerprint) == 64


def test_plain_text_and_snapshot_allowlist(figshare):
    raw = figshare(
        description=(
            '<p>First &amp; next</p><p>Second <a href="https://hidden.example/private">page</a>'
            " person&#64;example.org Name%40example.org www.secret.com/a "
            " phone: +1 123 456 7890</p><script>secret script</script>"
        ),
        url_private_html="https://private.example/local",
        custom_fields=[{"name": "confidential", "value": "secret field"}],
        account_id=99123,
        confidential_reason="secret reason",
    )
    canonical, evidence, _ = normalize("figshare", "101", raw)
    assert canonical["description"] == "First & next Second page"
    assert canonical["documentation"] == ["README.md"]
    persisted = json.dumps([canonical, evidence])
    for value in [
        "example.org",
        "private.example",
        "hidden.example",
        "secret",
        "99123",
        "499",
        "456 7890",
    ]:
        assert value not in persisted


def test_stable_content_hash_is_order_insensitive_and_sensitive_to_changes(figshare):
    files = [{"name": "b.csv", "size": 1}, {"name": "a.csv", "size": 2}]
    first = figshare(tags=["beta", "alpha"], files=files)
    second = figshare(tags=["alpha", "beta"], files=files[::-1], account_id=999)
    assert normalize("figshare", "101", first) == normalize("figshare", "101", second)
    assert (
        normalize("figshare", "101", first)[2]
        != normalize("figshare", "101", {**first, "title": "Changed"})[2]
    )


@pytest.mark.parametrize(
    "bad",
    [
        "https://institution.figshare.com/articles/dataset/Sample/101",
        "https://www.figshare.com/articles/dataset/Sample/101",
    ],
)
def test_tenant_exclusion(figshare, bad):
    with pytest.raises(Rejection, match="institutional_tenant"):
        normalize("figshare", "101", figshare(url_public_html=bad))


@pytest.mark.parametrize(
    "field,value,code",
    [
        (
            "url_public_html",
            "https://figshare.com/articles/dataset/Sample/101?private_token=secret",
            "invalid_public_url",
        ),
        ("defined_type", 5, "wrong_dataset_type"),
        ("is_confidential", True, "nonpublic_metadata"),
        ("is_public", False, "nonpublic_metadata"),
        ("id", 555, "invalid_detail_id"),
    ],
)
def test_ineligible_detail(figshare, field, value, code):
    with pytest.raises(Rejection, match=code):
        normalize("figshare", "101", figshare(**{field: value}))


def test_missing_and_unfamiliar_license_access(figshare, zenodo):
    raw = figshare(
        license=None, is_public=None, is_embargoed=None, download_disabled=None
    )
    canonical, _, _ = normalize("figshare", "101", raw)
    assert canonical["license"] is None
    assert canonical["access"] == "unknown"
    raw = zenodo()
    raw["metadata"]["access_right"] = "new_provider_state"
    raw["metadata"]["license"] = {
        "id": "Community Terms",
        "url": "https://private.example/terms",
    }
    canonical, _, _ = normalize("zenodo", "101", raw)
    assert canonical["license"] == {"label": "Community Terms"}
    assert canonical["access"] == "unknown"
    assert canonical["access_evidence"] == {"access_right": "new_provider_state"}
