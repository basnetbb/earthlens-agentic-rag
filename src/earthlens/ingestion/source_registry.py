"""Load and license-gate the declarative source registry."""

from pathlib import Path

import yaml

from earthlens.schemas.documents import SourceRegistryData, SourceSpec

APPROVED_LICENSE_STATUSES = frozenset({"verified_public_domain", "verified_open_license"})


class SourceRegistryError(ValueError):
    """Raised when enabled source metadata is incomplete or unsafe."""


def load_source_registry(path: Path) -> list[SourceSpec]:
    """Return enabled, license-verified sources from a YAML registry."""
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    registry = SourceRegistryData.model_validate(raw)
    enabled = [source for source in registry.sources if source.enabled]

    duplicate_ids = {source.id for source in enabled if sum(s.id == source.id for s in enabled) > 1}
    if duplicate_ids:
        joined = ", ".join(sorted(duplicate_ids))
        raise SourceRegistryError(f"duplicate enabled source IDs: {joined}")

    for source in enabled:
        if source.license_status not in APPROVED_LICENSE_STATUSES:
            raise SourceRegistryError(
                f"enabled source {source.id!r} does not have a verified license status"
            )
        if source.license_name is None or source.license_url is None or source.attribution is None:
            raise SourceRegistryError(
                f"enabled source {source.id!r} is missing license or attribution metadata"
            )
    return enabled
