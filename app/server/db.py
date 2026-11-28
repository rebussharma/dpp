"""Lakebase connection pool.

Connection settings come from the standard libpq variables (PGHOST, PGUSER, PGDATABASE,
PGPORT, PGSSLMODE), which the app's Lakebase resource injects. Lakebase OAuth tokens
expire after one hour, so each new connection gets a fresh token, and connections are
recycled well before the hour.
"""

import threading
from contextlib import contextmanager

import psycopg
from psycopg_pool import ConnectionPool

from server.config import Config

_TOKEN_LIFETIME_MARGIN_S = 45 * 60

_pool: ConnectionPool | None = None
_pool_lock = threading.Lock()


def _oauth_connection_class(endpoint_name: str) -> type[psycopg.Connection]:
    from databricks.sdk import WorkspaceClient

    workspace = WorkspaceClient()

    class OAuthConnection(psycopg.Connection):
        @classmethod
        def connect(cls, conninfo: str = "", **kwargs):
            credential = workspace.postgres.generate_database_credential(endpoint=endpoint_name)
            kwargs["password"] = credential.token
            return super().connect(conninfo, **kwargs)

    return OAuthConnection


def init_pool(config: Config) -> ConnectionPool:
    """Create the pool once per process. Opening is lazy so the app boots without a DB."""
    global _pool
    with _pool_lock:
        if _pool is None:
            connection_class = (
                _oauth_connection_class(config.endpoint_name)
                if config.endpoint_name
                else psycopg.Connection
            )
            _pool = ConnectionPool(
                conninfo="",
                connection_class=connection_class,
                min_size=1,
                max_size=config.pool_max_size,
                max_lifetime=_TOKEN_LIFETIME_MARGIN_S,
                # Scale-to-zero closes idle connections; check before handing one out.
                check=ConnectionPool.check_connection,
                timeout=10,
                open=False,
            )
        return _pool


def get_pool() -> ConnectionPool:
    if _pool is None:
        raise RuntimeError("init_pool() was not called")
    if _pool.closed:
        with _pool_lock:
            if _pool.closed:
                _pool.open(wait=False)
    return _pool


@contextmanager
def connection():
    """A pooled connection. Commits on success and rolls back on error (psycopg default)."""
    with get_pool().connection() as conn:
        yield conn
