import httpx
import pytest
from tenacity import wait_none

from etl.http import Fetcher


def _fetcher(handler) -> Fetcher:
    return Fetcher(
        httpx.Client(transport=httpx.MockTransport(handler)), attempts=4, wait=wait_none()
    )


def test_retries_5xx_then_succeeds():
    calls = []

    def handler(request):
        calls.append(request)
        if len(calls) < 3:
            return httpx.Response(503)
        return httpx.Response(200, json={"ok": True})

    assert _fetcher(handler).get_json("https://example.test/x") == {"ok": True}
    assert len(calls) == 3


def test_retries_timeouts():
    calls = []

    def handler(request):
        calls.append(request)
        if len(calls) == 1:
            raise httpx.ReadTimeout("slow", request=request)
        return httpx.Response(200, json=[1])

    assert _fetcher(handler).get_json("https://example.test/x") == [1]
    assert len(calls) == 2


def test_4xx_fails_without_retry():
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(404)

    with pytest.raises(httpx.HTTPStatusError):
        _fetcher(handler).get_json("https://example.test/missing")
    assert len(calls) == 1


def test_5xx_gives_up_after_max_attempts():
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(500)

    with pytest.raises(httpx.HTTPStatusError):
        _fetcher(handler).get_json("https://example.test/broken")
    assert len(calls) == 4


def test_responses_are_cached():
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(200, json={"n": len(calls)})

    f = _fetcher(handler)
    assert f.get_json("https://example.test/a", {"q": 1}) == {"n": 1}
    assert f.get_json("https://example.test/a", {"q": 1}) == {"n": 1}
    assert len(calls) == 1


def test_429_rate_limit_is_retried():
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(429) if len(calls) == 1 else httpx.Response(200, json={})

    assert _fetcher(handler).get_json("https://example.test/x") == {}
    assert len(calls) == 2
