import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from datafinder.catalog import SearchParams, search
from datafinder.harvest import (
    OAI,
    decode_xml,
    discover,
    discover_figshare_rest,
    harvest,
)
from datafinder.ingest import summary
from datafinder.providers import RequestFailure
from datafinder.schema import Checkpoint, Run
from tests.catalog_fixture import article, seed

START = "2023-02-01"
END = "2023-02-14"


def header(source_id, deleted=False):
    status = 'status="deleted"' if deleted else ""
    return (
        f"<header {status}><identifier>oai:figshare.com:article/{source_id}</identifier>"
        "<datestamp>2023-02-11T13:00:00Z</datestamp><setSpec>item_type_3</setSpec></header>"
    )


def listing(rows, token=""):
    return (
        "<ListIdentifiers>"
        + "".join(rows)
        + f"<resumptionToken>{token}</resumptionToken></ListIdentifiers>"
    )


def packet(fragment):
    return f'<OAI-PMH xmlns="{OAI[1:-1]}">{fragment}</OAI-PMH>'.encode()


def test_expired_token_replays_same_window_with_deduplication():
    class NetworkFixture:
        params = []
        payloads = iter(
            [
                listing([header(101)], "expired"),
                '<error code="badResumptionToken">expired</error>',
                listing([header(101)], "next"),
                listing([header(101), header(102)]),
            ]
        )

        def get(self, _, page, operation, *, params, decoder):
            self.params.append(params)
            return decoder(packet(next(self.payloads)))

    network = NetworkFixture()
    entries, stats = discover(network, "figshare", START, END, 3)
    assert [entry["id"] for entry in entries] == ["101", "102"]
    assert network.params[0] == network.params[2]
    assert stats["duplicate_header"] == stats["token_replays"] == 1
    assert stats["stop"] == "feed_end"
    with pytest.raises(RequestFailure, match="invalid_oai_xml"):
        decode_xml(b'<!DOCTYPE a [<!ENTITY x SYSTEM "file:///secret">]><a>&x;</a>')


def test_figshare_dated_rest_checkpoint_prefilters_and_bounds():
    class NetworkFixture:
        def get(self, _, page, operation, *, params):
            assert operation == "dated_list" and params["page_size"] == 100
            if page == 1:
                return [
                    {
                        **article(101, "Fixture"),
                        "published_date": "2023-02-01T01:00:00Z",
                    },
                    {
                        **article(102, "Fixture"),
                        "published_date": "2023-02-01T02:00:00Z",
                        "url_public_html": "https://tenant.example/articles/dataset/x/102",
                    },
                ]
            return [
                {**article(101, "Fixture"), "published_date": "2023-02-01T01:00:00Z"},
                {**article(103, "Fixture"), "published_date": "2023-02-15T02:00:00Z"},
            ]

    entries, stats = discover_figshare_rest(NetworkFixture(), START, END, 5)
    assert [x["id"] for x in entries] == ["101"]
    assert stats["listing_institutional_tenant"] == stats["duplicate_listing_id"] == 1
    assert stats["stop"] == "upper_bound"


def test_durable_replay_tenant_and_confirmed_withdrawal_vs_absence(engine, timing):
    seed(engine)
    should_fail = True

    def handler(request):
        if request.url.path == "/v2/oai":
            return httpx.Response(
                200,
                content=packet(listing([header(101, True), header(120), header(121)])),
            )
        source_id = int(request.url.path.split("/")[-1])
        if source_id == 120 and should_fail:
            return httpx.Response(503)
        return httpx.Response(
            200,
            json={
                **article(source_id, "new fixture"),
                **(
                    {"url_public_html": "https://tenant.example/articles/dataset/x/121"}
                    if source_id == 121
                    else {}
                ),
            },
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        scope = harvest(
            engine,
            "figshare",
            START,
            client,
            target=5,
            audit_count=0,
            network_factory=timing.network,
        )
        paused = summary(engine, "figshare", scope)
        assert paused["status"] == "paused"
        assert paused["reasons"] == {"confirmed_withdrawal": 1}
        should_fail = False
        assert (
            harvest(
                engine,
                "figshare",
                START,
                client,
                target=5,
                audit_count=0,
                network_factory=timing.network,
            )
            == scope
        )
        complete = summary(engine, "figshare", scope)
        assert complete["status"] == "complete"
        assert complete["http_attempts_by_operation"]["oai"] == 1
        assert complete["reasons"] == {
            "confirmed_withdrawal": 1,
            "institutional_tenant": 1,
        }
    with engine.connect() as connection:
        using = search(connection, SearchParams(source=["figshare"], page_size=50))
        assert {row.source_record_id for row in using.items} == {
            "102",
            "103",
            "104",
            "105",
            "120",
        }
        assert (
            connection.scalar(
                text("SELECT count(*) FROM revisions WHERE canonical ? 'withdrawal'")
            )
            == 1
        )
    with Session(engine) as session:
        run = session.query(Run).filter_by(scope=scope).one()
        assert session.get(Checkpoint, run.id).next_page == 4


def test_expansion_stops_immediately_on_detail_access_denial(engine, timing):
    seen = []

    def handler(request):
        seen.append(request.url.path)
        if request.url.path == "/v2/oai":
            return httpx.Response(
                200, content=packet(listing([header(120), header(121)]))
            )
        return httpx.Response(403)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        scope = harvest(
            engine,
            "figshare",
            START,
            client,
            target=5,
            audit_count=0,
            network_factory=timing.network,
        )
    report = summary(engine, "figshare", scope)
    assert report["status"] == "blocked"
    assert report["stop_reason"] == "http_403"
    assert report["http_attempt_denominator"] == 2
    assert seen == ["/v2/oai", "/v2/articles/120"]
