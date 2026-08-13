"""Replaceable Microsoft Planetary Computer STAC client."""

import time
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Protocol
from urllib.parse import urlsplit, urlunsplit

import httpx

from earthlens.schemas.geospatial import BBox, RequiredAssets, SceneCandidate

COLLECTION_ID = "landsat-c2-l2"
SUPPORTED_PLATFORMS = frozenset({"landsat-8", "landsat-9"})
ASSET_ALIASES: dict[str, tuple[str, ...]] = {
    "red": ("red",),
    "nir": ("nir08", "nir"),
    "qa_pixel": ("qa_pixel",),
    "qa_radsat": ("qa_radsat",),
}


class StacError(RuntimeError):
    """Base error for normalized upstream STAC failures."""


class StacTimeoutError(StacError):
    """The STAC API did not respond before bounded retries ended."""


class StacUpstreamError(StacError):
    """The STAC API returned an invalid or unsuccessful response."""


class SceneNotFoundError(StacError):
    """A requested Landsat scene does not exist in the supported collection."""


@dataclass(frozen=True)
class StacScene:
    """Normalized scene plus ephemeral asset URLs used only within a tool run."""

    candidate: SceneCandidate
    asset_hrefs: dict[str, str]
    asset_keys: dict[str, str]


class StacClient(Protocol):
    def search(
        self,
        *,
        bbox: BBox,
        start_date: date,
        end_date: date,
        max_cloud_cover: float,
        limit: int,
    ) -> list[StacScene]: ...

    def get_item(self, item_id: str) -> StacScene: ...


def build_search_payload(
    *,
    bbox: BBox,
    start_date: date,
    end_date: date,
    max_cloud_cover: float,
    limit: int,
) -> dict[str, object]:
    """Build the constrained STAC request sent to Planetary Computer."""
    return {
        "collections": [COLLECTION_ID],
        "bbox": list(bbox),
        "datetime": f"{start_date.isoformat()}T00:00:00Z/{end_date.isoformat()}T23:59:59Z",
        "query": {
            "platform": {"in": sorted(SUPPORTED_PLATFORMS)},
            "eo:cloud_cover": {"lte": max_cloud_cover},
        },
        "sortby": [{"field": "properties.datetime", "direction": "desc"}],
        "limit": limit,
    }


def _asset(assets: dict[str, Any], aliases: tuple[str, ...]) -> tuple[str, str] | None:
    for alias in aliases:
        asset = assets.get(alias)
        if isinstance(asset, dict) and isinstance(asset.get("href"), str):
            return alias, str(asset["href"])
    return None


def _unsigned_reference(href: str) -> str:
    parts = urlsplit(href)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))


def normalize_item(item: dict[str, Any]) -> StacScene:
    """Normalize one STAC item and retain no assumptions about signed URL lifetime."""
    try:
        properties = item["properties"]
        assets = item["assets"]
        raw_bbox = item["bbox"]
        item_id = str(item["id"])
        collection = str(item["collection"])
        platform = str(properties["platform"])
        acquired_at = datetime.fromisoformat(str(properties["datetime"]).replace("Z", "+00:00"))
        bbox: BBox = tuple(float(value) for value in raw_bbox)  # type: ignore[assignment]
    except (KeyError, TypeError, ValueError) as exc:
        raise StacUpstreamError("STAC item is missing required metadata") from exc
    if len(bbox) != 4:
        raise StacUpstreamError("STAC item bbox must contain four coordinates")
    if collection != COLLECTION_ID or platform not in SUPPORTED_PLATFORMS:
        raise StacUpstreamError("STAC item is outside the supported collection or platforms")

    resolved = {
        logical_name: asset
        for logical_name, aliases in ASSET_ALIASES.items()
        if (asset := _asset(assets, aliases)) is not None
    }
    hrefs = {logical_name: asset[1] for logical_name, asset in resolved.items()}
    asset_keys = {logical_name: asset[0] for logical_name, asset in resolved.items()}
    preview_asset = _asset(assets, ("rendered_preview", "thumbnail"))
    preview_url = _unsigned_reference(preview_asset[1]) if preview_asset else None
    cloud_cover_value = properties.get("eo:cloud_cover")
    cloud_cover = float(cloud_cover_value) if cloud_cover_value is not None else None
    candidate = SceneCandidate(
        item_id=item_id,
        platform=platform,
        acquired_at=acquired_at,
        collection_id=collection,
        cloud_cover=cloud_cover,
        bbox=bbox,
        required_assets=RequiredAssets(
            red="red" in hrefs,
            nir="nir" in hrefs,
            qa_pixel="qa_pixel" in hrefs,
            qa_radsat="qa_radsat" in hrefs,
        ),
        preview_url=preview_url,
    )
    return StacScene(candidate=candidate, asset_hrefs=hrefs, asset_keys=asset_keys)


class PlanetaryComputerStacClient:
    """Synchronous HTTP adapter with explicit timeouts and bounded retries."""

    def __init__(
        self,
        base_url: str,
        *,
        timeout_seconds: float,
        max_attempts: int,
        client: httpx.Client | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.max_attempts = max_attempts
        self.client = client or httpx.Client(timeout=timeout_seconds)
        self._owns_client = client is None

    def close(self) -> None:
        if self._owns_client:
            self.client.close()

    def search(
        self,
        *,
        bbox: BBox,
        start_date: date,
        end_date: date,
        max_cloud_cover: float,
        limit: int,
    ) -> list[StacScene]:
        payload = build_search_payload(
            bbox=bbox,
            start_date=start_date,
            end_date=end_date,
            max_cloud_cover=max_cloud_cover,
            limit=limit,
        )
        data = self._request("POST", f"{self.base_url}/search", json=payload)
        features = data.get("features")
        if not isinstance(features, list):
            raise StacUpstreamError("STAC search response does not contain a feature list")
        return [normalize_item(item) for item in features]

    def get_item(self, item_id: str) -> StacScene:
        url = f"{self.base_url}/collections/{COLLECTION_ID}/items/{item_id}"
        try:
            data = self._request("GET", url)
        except SceneNotFoundError:
            raise
        return normalize_item(data)

    def _request(
        self, method: str, url: str, *, json: dict[str, object] | None = None
    ) -> dict[str, Any]:
        last_timeout: Exception | None = None
        for attempt in range(1, self.max_attempts + 1):
            try:
                response = self.client.request(method, url, json=json)
                if response.status_code == 404:
                    raise SceneNotFoundError("requested Landsat scene was not found")
                if response.status_code in {429, 502, 503, 504} and attempt < self.max_attempts:
                    time.sleep(0.05 * attempt)
                    continue
                response.raise_for_status()
                parsed = response.json()
                if not isinstance(parsed, dict):
                    raise StacUpstreamError("STAC response must be a JSON object")
                return parsed
            except httpx.TimeoutException as exc:
                last_timeout = exc
                if attempt < self.max_attempts:
                    time.sleep(0.05 * attempt)
                    continue
            except httpx.HTTPError as exc:
                raise StacUpstreamError("STAC API request failed") from exc
            except ValueError as exc:
                raise StacUpstreamError("STAC API returned invalid JSON") from exc
        raise StacTimeoutError("STAC API timed out after bounded retries") from last_timeout
