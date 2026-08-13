"""HTTP downloader with conditional caching, retries, and checksums."""

import hashlib
import json
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

from earthlens.schemas.documents import DownloadedDocument, SourceSpec

USER_AGENT = "EarthLens/0.1 (+https://github.com/earthlens; documentation-ingestion)"


class DocumentDownloadError(RuntimeError):
    """Raised when a registered source cannot be downloaded or recovered."""


class DocumentDownloader:
    """Download registered sources and reuse content through HTTP validators."""

    def __init__(
        self,
        cache_dir: Path,
        *,
        timeout_seconds: float,
        max_attempts: int,
        client: httpx.Client | None = None,
    ) -> None:
        self.cache_dir = cache_dir
        self.max_attempts = max_attempts
        self._owns_client = client is None
        self.client = client or httpx.Client(
            timeout=httpx.Timeout(timeout_seconds),
            follow_redirects=True,
            headers={"User-Agent": USER_AGENT},
        )

    def close(self) -> None:
        if self._owns_client:
            self.client.close()

    def __enter__(self) -> "DocumentDownloader":
        return self

    def __exit__(self, exc_type: object, exc_value: object, traceback: object) -> None:
        self.close()

    def download(self, source: SourceSpec, *, force: bool = False) -> DownloadedDocument:
        """Download one source, using ETag/Last-Modified and a stable local cache."""
        content_path = self.cache_dir / f"{source.id}.bin"
        metadata_path = self.cache_dir / f"{source.id}.json"
        cached_metadata = self._read_metadata(metadata_path)
        headers: dict[str, str] = {}
        if not force and content_path.exists():
            if etag := cached_metadata.get("etag"):
                headers["If-None-Match"] = str(etag)
            if modified := cached_metadata.get("last_modified"):
                headers["If-Modified-Since"] = str(modified)

        last_error: Exception | None = None
        for attempt in range(self.max_attempts):
            try:
                response = self.client.get(str(source.url), headers=headers)
                if response.status_code == 304 and content_path.exists():
                    return self._cached_result(source, content_path, cached_metadata)
                response.raise_for_status()
                return self._save_result(source, response, content_path, metadata_path)
            except (httpx.HTTPError, OSError) as exc:
                last_error = exc
                if attempt + 1 < self.max_attempts:
                    time.sleep(2**attempt)

        if not force and content_path.exists():
            return self._cached_result(source, content_path, cached_metadata)
        raise DocumentDownloadError(
            f"failed to download registered source {source.id!r}"
        ) from last_error

    def _save_result(
        self,
        source: SourceSpec,
        response: httpx.Response,
        content_path: Path,
        metadata_path: Path,
    ) -> DownloadedDocument:
        content = response.content
        checksum = hashlib.sha256(content).hexdigest()
        retrieved_at = datetime.now(UTC)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        content_path.write_bytes(content)
        metadata = {
            "source_id": source.id,
            "url": str(source.url),
            "sha256": checksum,
            "retrieved_at": retrieved_at.isoformat(),
            "etag": response.headers.get("etag"),
            "last_modified": response.headers.get("last-modified"),
        }
        metadata_path.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
        return DownloadedDocument(
            source=source,
            content=content,
            sha256=checksum,
            retrieved_at=retrieved_at,
            etag=response.headers.get("etag"),
            last_modified=response.headers.get("last-modified"),
        )

    @staticmethod
    def _read_metadata(path: Path) -> dict[str, Any]:
        if not path.exists():
            return {}
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return {}
        return value if isinstance(value, dict) else {}

    @staticmethod
    def _cached_result(
        source: SourceSpec, content_path: Path, metadata: dict[str, Any]
    ) -> DownloadedDocument:
        content = content_path.read_bytes()
        checksum = hashlib.sha256(content).hexdigest()
        retrieved_raw = metadata.get("retrieved_at")
        try:
            retrieved_at = datetime.fromisoformat(str(retrieved_raw))
        except ValueError:
            retrieved_at = datetime.fromtimestamp(content_path.stat().st_mtime, tz=UTC)
        return DownloadedDocument(
            source=source,
            content=content,
            sha256=checksum,
            retrieved_at=retrieved_at,
            etag=str(metadata["etag"]) if metadata.get("etag") else None,
            last_modified=(
                str(metadata["last_modified"]) if metadata.get("last_modified") else None
            ),
            from_cache=True,
        )
