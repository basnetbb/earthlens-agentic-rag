"""Offline API integration using pinned STAC metadata and deterministic arrays."""

import json
from datetime import date
from pathlib import Path

import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from earthlens.api.dependencies import get_ndvi_service, get_stac_client
from earthlens.config.settings import Settings
from earthlens.main import create_app
from earthlens.schemas.geospatial import BBox
from earthlens.tools.ndvi import NdviService
from earthlens.tools.raster import RasterInputs
from earthlens.tools.stac import StacScene, normalize_item


class PinnedStacClient:
    def __init__(self) -> None:
        item: dict[str, object] = json.loads(Path("tests/fixtures/landsat_item.json").read_text())
        self.scene = normalize_item(item)

    def search(
        self,
        *,
        bbox: BBox,
        start_date: date,
        end_date: date,
        max_cloud_cover: float,
        limit: int,
    ) -> list[StacScene]:
        del bbox, start_date, end_date, max_cloud_cover, limit
        return [self.scene]

    def get_item(self, item_id: str) -> StacScene:
        assert item_id == self.scene.candidate.item_id
        return self.scene


class KnownArrayReader:
    def read(self, asset_hrefs: dict[str, str], bbox: BBox) -> RasterInputs:
        assert set(asset_hrefs) == {"red", "nir", "qa_pixel", "qa_radsat"}
        red = np.full((3, 4), 10000, dtype=np.uint16)
        nir = np.full((3, 4), 20000, dtype=np.uint16)
        qa_pixel = np.zeros((3, 4), dtype=np.uint16)
        qa_pixel[0, 0] = 1 << 3
        qa_radsat = np.zeros((3, 4), dtype=np.uint16)
        masks = tuple(np.zeros((3, 4), dtype=np.bool_) for _ in range(4))
        return RasterInputs(
            red=red,
            nir=nir,
            qa_pixel=qa_pixel,
            qa_radsat=qa_radsat,
            source_masks=masks,
            bounds=bbox,
            crs="EPSG:4326",
            transform=(0.01, 0.0, bbox[0], 0.0, -0.01, bbox[3]),
        )


def test_scene_search_and_ndvi_are_offline_and_reproducible(tmp_path: Path) -> None:
    settings = Settings(
        environment="test",
        log_level="ERROR",
        database_url="postgresql+psycopg://earthlens:test@localhost:55432/earthlens",
        artifact_dir=tmp_path / "artifacts",
    )
    app = create_app(settings)
    assert isinstance(app, FastAPI)
    stac = PinnedStacClient()
    service = NdviService(
        stac_client=stac,
        raster_reader=KnownArrayReader(),  # type: ignore[arg-type]
        artifact_dir=settings.artifact_dir,
        stac_api=settings.stac_api_url,
    )
    app.dependency_overrides[get_stac_client] = lambda: stac
    app.dependency_overrides[get_ndvi_service] = lambda: service

    with TestClient(app) as client:
        search = client.post(
            "/api/v1/scenes/search",
            json={
                "bbox": [-122.55, 47.55, -122.50, 47.59],
                "start_date": "2024-07-01",
                "end_date": "2024-08-01",
                "max_cloud_cover": 20,
                "limit": 1,
            },
        )
        assert search.status_code == 200
        assert search.json()["scenes"][0]["required_assets"] == {
            "red": True,
            "nir": True,
            "qa_pixel": True,
            "qa_radsat": True,
        }

        analysis = client.post(
            "/api/v1/analysis/ndvi",
            json={
                "item_id": stac.scene.candidate.item_id,
                "bbox": [-122.55, 47.55, -122.50, 47.59],
            },
        )
        assert analysis.status_code == 200
        body = analysis.json()
        assert body["valid_pixel_count"] == 11
        assert body["statistics"]["mean"] == pytest.approx(body["statistics"]["median"])
        assert body["provenance"]["algorithm_version"] == "landsat-c2-l2-ndvi-v1"
        assert body["source_assets"]["nir"] == "nir08"
        assert body["provenance"]["raster_shape"] == [3, 4]
        artifact = client.get(body["png_artifact"])
        assert artifact.status_code == 200
        assert artifact.headers["content-type"] == "image/png"
        assert artifact.content.startswith(b"\x89PNG")


def test_geospatial_api_rejects_oversized_aoi(tmp_path: Path) -> None:
    settings = Settings(
        environment="test",
        log_level="ERROR",
        database_url="postgresql+psycopg://earthlens:test@localhost:55432/earthlens",
        artifact_dir=tmp_path / "artifacts",
    )
    app = create_app(settings)
    app.dependency_overrides[get_stac_client] = PinnedStacClient
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/scenes/search",
            json={
                "bbox": [-122.8, 47.3, -122.2, 47.9],
                "start_date": "2024-07-01",
                "end_date": "2024-08-01",
            },
        )
    assert response.status_code == 422
    assert "exceeds" in response.json()["detail"]
