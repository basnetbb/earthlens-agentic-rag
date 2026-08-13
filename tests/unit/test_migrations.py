"""Migration graph smoke tests that do not require PostgreSQL."""

from alembic.config import Config
from alembic.script import ScriptDirectory


def test_migration_graph_has_one_head() -> None:
    config = Config("alembic.ini")
    scripts = ScriptDirectory.from_config(config)

    assert scripts.get_heads() == ["20260811_0004"]
    assert scripts.get_base() == "20260810_0001"
