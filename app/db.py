from __future__ import annotations

import logging
import os
import threading
import time

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.env import load_environment

load_environment()

logger = logging.getLogger(__name__)

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg2://postgres:postgres@localhost:5432/clinical_qc",
)

_engine: Engine | None = None
_engine_lock = threading.Lock()


def get_engine() -> Engine:
    """Return the SQLAlchemy engine, creating it lazily on first call.

    Retries up to 5 times with exponential backoff (1s, 2s, 4s, 8s, 16s) to
    handle transient connection failures that are common in containerised
    environments where the database may not be ready immediately.
    """
    global _engine
    if _engine is not None:
        return _engine

    with _engine_lock:
        # Double-checked locking: another thread may have initialised it
        # while we were waiting for the lock.
        if _engine is not None:
            return _engine

        max_attempts = 5
        for attempt in range(1, max_attempts + 1):
            try:
                candidate = create_engine(
                    DATABASE_URL, pool_pre_ping=True, future=True
                )
                # Verify the connection is actually reachable before accepting
                # the engine so that a broken pool is never stored.
                with candidate.connect():
                    pass
                _engine = candidate
                logger.info("Database engine initialised successfully (attempt %d).", attempt)
                return _engine
            except Exception as exc:
                wait = 2 ** (attempt - 1)  # 1, 2, 4, 8, 16 seconds
                if attempt < max_attempts:
                    logger.warning(
                        "Database connection attempt %d/%d failed: %s. "
                        "Retrying in %ds…",
                        attempt,
                        max_attempts,
                        exc,
                        wait,
                    )
                    time.sleep(wait)
                else:
                    raise RuntimeError(
                        f"Could not connect to the database after {max_attempts} attempts."
                    ) from exc

    # Unreachable, but satisfies the type checker.
    raise RuntimeError("Engine initialisation failed unexpectedly.")


def _get_session_local() -> sessionmaker:  # type: ignore[type-arg]
    """Return a sessionmaker bound to the lazily-initialised engine."""
    return sessionmaker(
        bind=get_engine(), autoflush=False, autocommit=False, future=True
    )


class _LazySessionLocal:
    """Proxy that behaves like a ``sessionmaker`` but defers engine creation.

    Calling an instance (e.g. ``SessionLocal()``) or using it as a context
    manager (``with SessionLocal() as db``) both work transparently.
    """

    def __call__(self, **kwargs):  # type: ignore[override]
        return _get_session_local()(**kwargs)

    def __enter__(self):
        raise TypeError(
            "Use 'with SessionLocal() as db' (call first, then context-manage the session)."
        )

    def __exit__(self, *args):
        pass


SessionLocal = _LazySessionLocal()


class Base(DeclarativeBase):
    pass


def init_db() -> None:
    from app import models  # noqa: F401

    Base.metadata.create_all(bind=get_engine())

