"""STAC query, normalization, retry, and error behavior."""

import json
from datetime import date
from pathlib import Path

import httpx
import pytest

from earthlens.tools.stac import (
    PlanetaryComputerStacClient,
    StacTimeoutError,
    StacUpstreamError,
    build_search_payload,
    normalize_item,
)


def fixture_item() -> dict[str, object]:
    return json.loads(Path("tests/fixtures/landsat_item.json").read_text())  # type: ignore[no-any-return]


def test_build_search_payload_constrains_collection_platform_cloud_and_limit() -> None:
    payload = build_search_payload(
        bbox=(-122.55, 47.55, -122.50, 47.59),
        start_date=date(2024, 7, 1),
        end_date=date(2024, 8, 1),
        max_cloud_cover=15,
        limit=3,
    )
    assert payload["collections"] == ["landsat-c2-l2"]
    assert payload["query"] == {
        "platform": {"in": ["landsat-8", "landsat-9"]},
        "eo:cloud_cover": {"lte": 15},
    }
    assert payload["limit"] == 3


def test_normalize_item_maps_required_assets_without_signing_urls() -> None:
    item = fixture_item()
    assets = item["assets"]
    assert isinstance(assets, dict)
    preview = assets["rendered_preview"]
    assert isinstance(preview, dict)
    preview["href"] = "https://example.test/preview.png?temporary=true"
    scene = normalize_item(item)
    assert scene.candidate.item_id == "LC09_L2SP_047027_20240716_02_T1"
    assert scene.candidate.platform == "landsat-9"
    assert scene.candidate.required_assets.model_dump() == {
        "red": True,
        "nir": True,
        "qa_pixel": True,
        "qa_radsat": True,
    }
    assert scene.asset_hrefs["nir"].endswith("nir.tif")
    assert scene.asset_keys["nir"] == "nir08"
    assert "?" not in scene.asset_hrefs["nir"]
    assert scene.candidate.preview_url == "https://example.test/preview.png"


def test_stac_client_normalizes_search_response() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/search")
        return httpx.Response(200, json={"type": "FeatureCollection", "features": [fixture_item()]})

    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    client = PlanetaryComputerStacClient(
        "https://example.test/stac", timeout_seconds=1, max_attempts=1, client=http_client
    )
    result = client.search(
        bbox=(-122.55, 47.55, -122.50, 47.59),
        start_date=date(2024, 7, 1),
        end_date=date(2024, 8, 1),
        max_cloud_cover=20,
        limit=1,
    )
    assert len(result) == 1


def test_stac_client_retries_timeout_then_succeeds() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls < 3:
            raise httpx.ReadTimeout("slow", request=request)
        return httpx.Response(200, json={"features": []})

    client = PlanetaryComputerStacClient(
        "https://example.test",
        timeout_seconds=1,
        max_attempts=3,
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    assert (
        client.search(
            bbox=(-1.0, -1.0, 1.0, 1.0),
            start_date=date(2024, 1, 1),
            end_date=date(2024, 1, 2),
            max_cloud_cover=50,
            limit=1,
        )
        == []
    )
    assert calls == 3


def test_stac_client_normalizes_timeout_and_bad_shape() -> None:
    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    timeout_client = PlanetaryComputerStacClient(
        "https://example.test",
        timeout_seconds=1,
        max_attempts=2,
        client=httpx.Client(transport=httpx.MockTransport(timeout_handler)),
    )
    with pytest.raises(StacTimeoutError):
        timeout_client.search(
            bbox=(-1.0, -1.0, 1.0, 1.0),
            start_date=date(2024, 1, 1),
            end_date=date(2024, 1, 2),
            max_cloud_cover=50,
            limit=1,
        )

    bad_client = PlanetaryComputerStacClient(
        "https://example.test",
        timeout_seconds=1,
        max_attempts=1,
        client=httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(200, json={}))),
    )
    with pytest.raises(StacUpstreamError, match="feature list"):
        bad_client.search(
            bbox=(-1.0, -1.0, 1.0, 1.0),
            start_date=date(2024, 1, 1),
            end_date=date(2024, 1, 2),
            max_cloud_cover=50,
            limit=1,
        )
