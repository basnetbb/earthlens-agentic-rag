"""Lazy SQLAlchemy engine and session construction."""

from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker


@lru_cache
def get_engine(database_url: str, connect_timeout_seconds: int) -> Engine:
    """Create one pooled engine per immutable connection configuration."""
    return create_engine(
        database_url,
        pool_pre_ping=True,
        connect_args={"connect_timeout": connect_timeout_seconds},
    )


def create_session_factory(
    database_url: str, connect_timeout_seconds: int
) -> sessionmaker[Session]:
    """Create a typed session factory for repositories."""
    engine = get_engine(database_url, connect_timeout_seconds)
    return sessionmaker(bind=engine, expire_on_commit=False)
