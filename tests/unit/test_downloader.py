"""Conditional cache and checksum tests."""

from pathlib import Path

import httpx

from earthlens.ingestion.downloader import DocumentDownloader
from earthlens.schemas.documents import SourceSpec


def _source() -> SourceSpec:
    return SourceSpec(
        id="official_doc",
        title="Official Doc",
        owner="Agency",
        url="https://example.com/doc",
        kind="html",
        enabled=True,
        license_status="verified_public_domain",
        license_name="Public Domain",
        license_url="https://example.com/license",
        attribution="Agency",
        intended_use="authoritative_document_rag",
    )


def test_downloader_uses_etag_and_cached_content(tmp_path: Path) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if len(requests) == 1:
            return httpx.Response(200, content=b"official text", headers={"ETag": '"v1"'})
        assert request.headers["If-None-Match"] == '"v1"'
        return httpx.Response(304)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    downloader = DocumentDownloader(tmp_path, timeout_seconds=1, max_attempts=1, client=client)

    first = downloader.download(_source())
    second = downloader.download(_source())

    assert first.content == b"official text"
    assert first.from_cache is False
    assert second.content == first.content
    assert second.sha256 == first.sha256
    assert second.from_cache is True
