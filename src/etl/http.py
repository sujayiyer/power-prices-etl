"""HTTP fetcher: retries with backoff on 5xx and timeouts, fails at once on 4xx, caches per run."""

from __future__ import annotations

import logging
from typing import Any

import httpx
from tenacity import (
    Retrying,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential,
)
from tenacity.wait import wait_base

log = logging.getLogger(__name__)

USER_AGENT = "de-power-market-etl/0.1 (batch ETL; +https://github.com)"


def is_retryable(exc: BaseException) -> bool:
    """5xx, 429 (rate limit) and network errors are retried; any other 4xx fails at once."""
    if isinstance(exc, httpx.HTTPStatusError):
        code = exc.response.status_code
        return code >= 500 or code == 429
    return isinstance(exc, httpx.TimeoutException | httpx.TransportError)


class Fetcher:
    """GET JSON with retries. Responses are cached for the life of the object, so a backfill
    that asks for many days fetches each weekly/monthly file once."""

    def __init__(
        self,
        client: httpx.Client | None = None,
        attempts: int = 7,
        wait: wait_base | None = None,
    ) -> None:
        self.client = client or httpx.Client(
            timeout=httpx.Timeout(30.0), headers={"User-Agent": USER_AGENT}
        )
        self.attempts = attempts
        self.wait = wait if wait is not None else wait_exponential(multiplier=1, min=2, max=120)
        self._cache: dict[str, Any] = {}
        self.calls = 0

    def get_json(self, url: str, params: dict[str, Any] | None = None) -> Any:
        key = str(httpx.URL(url, params=params))
        if key in self._cache:
            return self._cache[key]
        retrying = Retrying(
            retry=retry_if_exception(is_retryable),
            stop=stop_after_attempt(self.attempts),
            wait=self.wait,
            reraise=True,
        )
        for attempt in retrying:
            with attempt:
                self.calls += 1
                resp = self.client.get(key)
                resp.raise_for_status()  # 4xx: not retryable, fails the run loudly
        data = resp.json()
        self._cache[key] = data
        return data

    def close(self) -> None:
        self.client.close()
