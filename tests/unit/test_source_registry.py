"""Source license-gate tests."""

from pathlib import Path

import pytest

from earthlens.ingestion.source_registry import SourceRegistryError, load_source_registry


def _write_registry(path: Path, license_status: str) -> None:
    path.write_text(
        f"""
schema_version: 1
sources:
  - id: source_one
    title: Source One
    owner: Example Agency
    url: https://example.com/source
    kind: html
    enabled: true
    license_status: {license_status}
    license_name: Public Domain
    license_url: https://example.com/license
    attribution: Example Agency
    intended_use: authoritative_document_rag
""".strip()
        + "\n",
        encoding="utf-8",
    )


def test_enabled_verified_source_is_loaded(tmp_path: Path) -> None:
    registry_path = tmp_path / "sources.yaml"
    _write_registry(registry_path, "verified_public_domain")

    sources = load_source_registry(registry_path)

    assert [source.id for source in sources] == ["source_one"]


def test_enabled_unverified_source_is_rejected(tmp_path: Path) -> None:
    registry_path = tmp_path / "sources.yaml"
    _write_registry(registry_path, "verification_required")

    with pytest.raises(SourceRegistryError, match="does not have a verified license"):
        load_source_registry(registry_path)
