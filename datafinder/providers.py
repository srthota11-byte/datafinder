"""Anonymous, bounded list and detail requests. Raw responses stay in memory."""

import json
import math
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import httpx
from pydantic import BaseModel, ConfigDict, Field

from .canonical import object_or_empty, record_id


class RequestFailure(Exception):
    def __init__(self, code, *, transient=False):
        super().__init__(code)
        self.code = code
        self.transient = transient


class Limits(BaseModel):
    model_config = ConfigDict(frozen=True)
    page_size: int = Field(default=15, ge=1, le=25)
    pages: int = Field(default=2, ge=1, le=5)
    request_cap: int = Field(default=120, ge=1, le=120)
    audit_count: int = Field(default=0, ge=0, le=5)


class Provider:
    def __init__(self, host, path, params, page_size_key, pace):
        self.base = f"https://{host}{path}"
        self.params = params
        self.page_size_key = page_size_key
        self.pace = pace

    def query(self, page_size):
        return {**self.params, self.page_size_key: page_size}

    def page(self, network, page, size):
        params = {**self.query(size), "page": page}
        payload = network.get(self.base, page, "list", params=params)
        records = payload
        if self.page_size_key == "size":
            records = object_or_empty(object_or_empty(payload).get("hits")).get("hits")
        if not isinstance(records, list) or len(records) > size:
            raise RequestFailure("invalid_listing")
        return records

    def detail(self, network, page, source_id, *, audit=False):
        if not isinstance(source_id, str) or record_id(source_id) != source_id:
            raise ValueError("invalid_detail_id")
        return network.get(
            f"{self.base}/{source_id}", page, "audit" if audit else "detail", source_id
        )


PROVIDERS = {
    "zenodo": Provider(
        "zenodo.org",
        "/api/records",
        {"q": "resource_type.type:dataset", "sort": "mostrecent"},
        "size",
        2.1,
    ),
    "figshare": Provider(
        "api.figshare.com",
        "/v2/articles",
        {"item_type": 3, "order": "published_date", "order_direction": "desc"},
        "page_size",
        1.05,
    ),
}

RESPONSE_CAP = 4 * 1024 * 1024
REQUEST_TIMEOUT = httpx.Timeout(15, connect=5, pool=5)
REQUEST_DEADLINE = 25
RETRIES = 2
MAX_INLINE_WAIT = 30
TRANSIENT_HTTP = {408, 425, 429, 500, 502, 503, 504}


def retry_delay(headers, now):
    value = headers.get("retry-after", "").strip()
    try:
        if value.isdecimal():
            delay = float(value)
        elif value:
            date = parsedate_to_datetime(value)
            delay = (date - now).total_seconds()
        else:
            delay = max(0, float(headers.get("x-ratelimit-reset", 0)) - now.timestamp())
        return max(0, delay) if math.isfinite(delay) else 0
    except (OverflowError, TypeError, ValueError):
        return 0


def read_body(response, started, monotonic):
    if response.headers.get("content-encoding", "identity").lower() != "identity":
        raise RequestFailure("unsupported_content_encoding")
    length = response.headers.get("content-length", "")
    if length.isdecimal() and int(length) > RESPONSE_CAP:
        raise RequestFailure("response_too_large")
    payload = bytearray()
    for part in response.iter_bytes():
        if monotonic() - started > REQUEST_DEADLINE:
            raise RequestFailure("request_deadline", transient=True)
        if len(payload) + len(part) > RESPONSE_CAP:
            raise RequestFailure("response_too_large")
        payload.extend(part)
    return payload


def decode_json(payload):
    try:
        return json.loads(payload)
    except (ValueError, RecursionError):
        raise RequestFailure("invalid_json") from None


class Network:
    def __init__(
        self,
        client,
        pace,
        journal,
        *,
        monotonic=time.monotonic,
        sleep=time.sleep,
        now=lambda: datetime.now(timezone.utc),
    ):
        self.client = client
        self.pace = pace
        self.journal = journal
        self.monotonic = monotonic
        self.sleep = sleep
        self.now = now
        self.ready = 0.0

    def get(
        self, url, page, operation, source_id=None, *, params=None, decoder=decode_json
    ):
        for attempt in range(RETRIES + 1):
            delay = max(
                self.ready - self.monotonic(), self.journal.cooldown(self.now())
            )
            if delay > MAX_INLINE_WAIT:
                raise RequestFailure("retry_after_pending", transient=True)
            if delay > 0:
                self.sleep(delay)
            mark = self.journal.start(page, operation, source_id, self.now(), self.pace)
            started = self.monotonic()
            self.ready = started + self.pace
            retry_at = 0
            try:
                with self.client.stream(
                    "GET", url, params=params, follow_redirects=False
                ) as response:
                    status = response.status_code
                    if status != 200:
                        if status in TRANSIENT_HTTP:
                            headers = response.headers
                            if status != 429 and "retry-after" not in headers:
                                headers = {}
                            retry_at = retry_delay(headers, self.now())
                        raise RequestFailure(
                            f"http_{status}", transient=status in TRANSIENT_HTTP
                        )
                    content = decoder(read_body(response, started, self.monotonic))
            except (
                httpx.TimeoutException,
                httpx.NetworkError,
                httpx.RemoteProtocolError,
                httpx.ProxyError,
            ):
                failure = RequestFailure("transport_error", transient=True)
            except httpx.HTTPError:
                failure = RequestFailure("request_error")
            except RequestFailure as error:
                failure = error
            else:
                self.journal.finish(mark, "ok", self.now(), 0)
                return content
            wait = max(2**attempt, retry_at) if failure.transient else 0
            self.journal.finish(mark, failure.code, self.now(), wait)
            if not failure.transient or attempt == RETRIES or wait > MAX_INLINE_WAIT:
                raise failure
