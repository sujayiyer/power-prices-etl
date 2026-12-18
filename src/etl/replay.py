"""Record real API responses to disk and replay them in tests (no network in CI)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import httpx

from etl.http import Fetcher


def _name(url: str) -> str:
    host = httpx.URL(url).host.split(".")[-2]
    return f"{host}-{hashlib.sha1(url.encode()).hexdigest()[:16]}.json"


class RecordingFetcher(Fetcher):
    """A real Fetcher that also writes every response under `directory`."""

    def __init__(self, directory: Path, **kw) -> None:
        super().__init__(**kw)
        self.directory = directory
        directory.mkdir(parents=True, exist_ok=True)

    def get_json(self, url, params=None):
        data = super().get_json(url, params)
        key = str(httpx.URL(url, params=params))
        path = self.directory / _name(key)
        path.write_text(json.dumps({"url": key, "body": data}, separators=(",", ":")) + "\n")
        return data


def replay_transport(directory: Path) -> httpx.MockTransport:
    """Serves recorded responses; an unrecorded URL is a 404, so tests fail loudly."""
    recorded = {}
    for path in directory.glob("*.json"):
        item = json.loads(path.read_text())
        recorded[item["url"]] = item["body"]

    def handler(request: httpx.Request) -> httpx.Response:
        body = recorded.get(str(request.url))
        if body is None:
            return httpx.Response(404, json={"error": f"not recorded: {request.url}"})
        return httpx.Response(200, json=body)

    return httpx.MockTransport(handler)


def replay_fetcher(directory: Path) -> Fetcher:
    return Fetcher(httpx.Client(transport=replay_transport(directory)), attempts=1)
