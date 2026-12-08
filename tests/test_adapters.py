from collections import Counter

import httpx
import pytest

from datafinder.providers import PROVIDERS, RequestFailure


class Journal:
    def __init__(self):
        self.times = []
        self.results = []
        self.deadline = 0.0

    def cooldown(self, now):
        return self.deadline - now.timestamp()

    def start(self, page, operation, source_id, now, pace):
        self.times.append(now.timestamp())
        return len(self.times)

    def finish(self, mark, code, now, wait):
        self.deadline = now.timestamp() + wait
        self.results.append(code)


def mocked_network(timing, handler, pace):
    journal = Journal()
    client = httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True)
    return timing.network(client, pace, journal), journal


@pytest.mark.parametrize("name", ["zenodo", "figshare"])
def test_shallow_pagination_and_empty_page(name, timing):
    provider = PROVIDERS[name]
    seen = []

    def handler(request):
        assert request.method == "GET"
        assert str(request.url).startswith(provider.base)
        page = int(request.url.params["page"])
        assert request.url.params[provider.page_size_key] == "3"
        assert dict(request.url.params) == {
            key: str(value)
            for key, value in {
                **provider.query(3),
                "page": page,
            }.items()
        }
        seen.append(page)
        rows = [{"id": 123}, {"id": 123}] if page == 1 else []
        payload = {
            "hits": {"hits": rows},
            "links": {"next": "https://unexpected.example/"},
        }
        return httpx.Response(200, json=payload if name == "zenodo" else rows)

    network, journal = mocked_network(timing, handler, provider.pace)
    assert provider.page(network, 1, 3) == [{"id": 123}, {"id": 123}]
    assert provider.page(network, 2, 3) == []
    assert seen == [1, 2]
    assert journal.times[1] - journal.times[0] == pytest.approx(
        provider.pace, abs=0.000001
    )


@pytest.mark.parametrize("name", ["zenodo", "figshare"])
def test_malformed_page(name, timing):
    provider = PROVIDERS[name]
    network, _ = mocked_network(
        timing, lambda req: httpx.Response(200, json={"hits": None}), provider.pace
    )
    with pytest.raises(RequestFailure, match="invalid_listing"):
        provider.page(network, 1, 3)


def test_rate_limit_and_transient_backoff(timing):
    statuses = iter([429, 503, 200])

    def handler(request):
        status = next(statuses)
        return httpx.Response(
            status,
            headers={"retry-after": "4"} if status == 429 else {},
            json={"id": 11},
        )

    provider = PROVIDERS["figshare"]
    network, journal = mocked_network(timing, handler, provider.pace)
    assert provider.detail(network, 1, "11") == {"id": 11}
    assert journal.results == ["http_429", "http_503", "ok"]
    first, second, third = journal.times
    assert second - first == 4
    assert third - second == 2


def test_long_retry_after_defers_and_persists_cooldown(timing):
    def handler(request):
        return httpx.Response(429, headers={"retry-after": "42"})

    network, journal = mocked_network(timing, handler, 1.05)
    with pytest.raises(RequestFailure, match="http_429"):
        network.get("https://api.figshare.com/v2/articles", 1, "list")
    with pytest.raises(RequestFailure, match="retry_after_pending"):
        network.get("https://api.figshare.com/v2/articles", 1, "list")
    assert journal.results == ["http_429"]


@pytest.mark.parametrize(
    ("response", "code"),
    [
        (httpx.Response(404, text="person@example.org"), "http_404"),
        (
            httpx.Response(
                302, headers={"location": "https://elsewhere.example/private"}
            ),
            "http_302",
        ),
        (httpx.Response(200, content=b"{{"), "invalid_json"),
        (
            httpx.Response(200, headers={"content-length": "5000000"}, content=b"[]"),
            "response_too_large",
        ),
    ],
)
def test_permanent_detail_failure_is_sanitized_and_not_retried(timing, response, code):
    provider = PROVIDERS["figshare"]
    network, journal = mocked_network(timing, lambda request: response, provider.pace)
    with pytest.raises(RequestFailure, match=f"^{code}$") as caught:
        provider.detail(network, 1, "11")
    assert not caught.value.transient
    assert journal.results == [code]


def test_detail_id_must_be_valid_before_any_request(timing):
    counts = Counter()

    def handler(request):
        counts["requests"] += 1
        return httpx.Response(200, json={})

    provider = PROVIDERS["figshare"]
    network, _ = mocked_network(timing, handler, provider.pace)
    with pytest.raises(ValueError, match="invalid_detail_id"):
        provider.detail(network, 1, "../other")
    assert counts["requests"] == 0
