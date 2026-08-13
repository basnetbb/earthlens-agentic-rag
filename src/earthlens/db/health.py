"""Database health checks with bounded connection time."""

import time

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from earthlens.config.settings import Settings
from earthlens.db.session import get_engine
from earthlens.schemas.health import DependencyHealth


def check_database(settings: Settings) -> DependencyHealth:
    """Check database reachability without returning connection details."""
    started = time.perf_counter()
    try:
        engine = get_engine(str(settings.database_url), settings.database_connect_timeout_seconds)
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError:
        return DependencyHealth(status="unavailable")

    latency_ms = round((time.perf_counter() - started) * 1000, 2)
    return DependencyHealth(status="healthy", latency_ms=latency_ms)
