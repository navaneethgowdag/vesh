import time
import re
from typing import Generator, Optional

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import declarative_base, sessionmaker, Session

from app.core.config import settings, _without_query_param

# --- Engine construction ----------------------------------------------------
# The resolved URL may carry a pinned `hostaddr=<ip>`. If that IP ever goes
# away (pooler rotation, network change), we transparently fall back to a
# hostname-only engine so the API never hard-fails on a stale DNS answer.


_RESOLVED_URL = settings.sync_database_url
_HOSTNAME_URL = _without_query_param(_RESOLVED_URL, "hostaddr")
# Only worth a second engine if pinning actually happened.
_HAS_PINNED_IP = _HOSTNAME_URL != _RESOLVED_URL


def _build_engine(url: str) -> Engine:
    return create_engine(
        url,
        pool_pre_ping=True,      # transparently recycle dead connections
        pool_recycle=300,        # Neon closes idle pooled connections
        pool_size=5,
        max_overflow=10,
        pool_timeout=30,
        echo=False,
        connect_args={
            "application_name": "stylesphere-api",
            "connect_timeout": 10,
        },
    )


engine = _build_engine(_RESOLVED_URL)
_fallback_engine: Optional[Engine] = None
_using_fallback = False


def get_engine() -> Engine:
    """Return the engine currently known to be reachable."""
    return _fallback_engine if (_using_fallback and _fallback_engine is not None) else engine


SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def _rebuild_session_factory() -> None:
    """Rebind SessionLocal to whichever engine is currently active."""
    SessionLocal.configure(bind=get_engine())


def _activate_fallback() -> None:
    """Switch to the hostname-only engine after a connectivity failure."""
    global _fallback_engine, _using_fallback
    if _using_fallback:
        return
    print("Database: pinned host address failed, falling back to hostname resolution.")
    if _fallback_engine is None:
        _fallback_engine = _build_engine(_HOSTNAME_URL)
    _using_fallback = True
    _rebuild_session_factory()


def _activate_primary() -> None:
    """Switch back to the primary engine once it recovers."""
    global _using_fallback
    if not _using_fallback:
        return
    print("Database: primary connection restored.")
    _using_fallback = False
    _rebuild_session_factory()


def _connect_with_failover(retries: int = 2, backoff: float = 1.0) -> None:
    """
    Open a connection, switching engines on failure.

    Tries the pinned-IP engine first, then the hostname-only engine. Raises the
    last OperationalError if neither could connect.
    """
    global _fallback_engine

    # Only two distinct URLs exist when an IP was pinned; otherwise one engine
    # is enough.
    attempts: list = [(False, engine)]
    if _HAS_PINNED_IP:
        attempts.append((True, _fallback_engine or _build_engine(_HOSTNAME_URL)))

    # Try the currently-active configuration first.
    if _using_fallback and len(attempts) > 1:
        attempts.reverse()

    last_error: Optional[Exception] = None
    for use_hostname, candidate in attempts:
        for attempt in range(retries):
            try:
                with candidate.connect() as conn:
                    conn.execute(text("SELECT 1")).scalar()
                if use_hostname:
                    _fallback_engine = candidate
                    _activate_fallback()
                else:
                    _activate_primary()
                return
            except OperationalError as exc:
                last_error = exc
                if attempt < retries - 1:
                    time.sleep(backoff * (attempt + 1))

    raise last_error if last_error is not None else RuntimeError("Could not establish a database connection.")


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency for yielding database sessions.

    Avoids issuing an unnecessary COMMIT round-trip on read-only requests.
    """
    db = SessionLocal()
    try:
        yield db
        if db.new or db.dirty or db.deleted:
            db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


_SCHEMA_TABLE_CACHE: dict[int, frozenset[str]] = {}


def get_known_tables(bind) -> frozenset[str]:
    """Return cached table names for the given SQLAlchemy Engine/Connection."""
    if bind is None:
        return frozenset()
    engine_obj = getattr(bind, "engine", bind)
    key = id(engine_obj)
    cached = _SCHEMA_TABLE_CACHE.get(key)
    if cached is not None:
        return cached
    from sqlalchemy import inspect as sa_inspect
    tables = frozenset(sa_inspect(engine_obj).get_table_names())
    if len(_SCHEMA_TABLE_CACHE) >= 32:
        _SCHEMA_TABLE_CACHE.clear()
    _SCHEMA_TABLE_CACHE[key] = tables
    return tables


def has_table(db_or_bind, table_name: str) -> bool:
    """Cached table existence check avoiding repeated pg_catalog inspections."""
    bind = getattr(db_or_bind, "bind", None) or (
        db_or_bind.get_bind() if hasattr(db_or_bind, "get_bind") else db_or_bind
    )
    if bind is None:
        return False
    return table_name in get_known_tables(bind)


def _sanitize_db_error(msg: str) -> str:
    """Strip database passwords and sensitive credentials from error strings."""
    return re.sub(r"://([^:]+):([^@]+)@", "://***:***@", str(msg))


def verify_database_connection(fast: bool = True) -> bool:
    """
    Verify Neon PostgreSQL connectivity via SELECT 1 (with failover).
    In fast mode (used during startup & readiness checks), runs 1 attempt
    so startup is never blocked.
    """
    try:
        retries = 1 if fast else 2
        _connect_with_failover(retries=retries, backoff=0.5)
        return True
    except Exception as e:
        clean_err = _sanitize_db_error(str(e))
        print(f"Database connection verification error: {clean_err}")
        return False

