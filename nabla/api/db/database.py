from functools import lru_cache
from typing import AsyncIterator, Final

import orjson
import psycopg_pool
from databases import Database
from sqlalchemy import Engine, create_engine
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

# With PostgreSQL
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlmodel import Session as SQLModelSession

from nabla.config_settings import get_settings
from nabla.db_config import get_sqlalchemy_psycopg_connect_args
from nabla.utils.logger import logger

_settings = get_settings()
# Runtime: app URL from POSTGRES_* (e.g. Supabase pooler). Migrations: build_migration_connection_string().
DB_URL: Final[str] = _settings.build_app_connection_string()
MIGRATION_DB_URL: Final[str] = _settings.build_migration_connection_string()

logger.info("🛢️ Postgres configuration")
logger.info(
    "Postgres app host=%s db=%s (migration host=%s)",
    _settings.postgres_host,
    _settings.postgres_db,
    _settings.postgres_migration_host or _settings.postgres_host,
)
logger.debug("Postgres driver=%s", _settings.postgres_driver)


def orjson_serializer(obj):
    """
    Note that `orjson.dumps()` return byte array, while sqlalchemy expects string, thus `decode()` call.
    """
    return orjson.dumps(obj, option=orjson.OPT_SERIALIZE_NUMPY | orjson.OPT_NAIVE_UTC).decode()


# Create a psycopg_pool connection pool
db_pool = psycopg_pool.ConnectionPool(
    # conninfo=DB_URL.render_as_string(True),
    conninfo=DB_URL,
    min_size=0,
    max_size=1,
    max_idle=5,
    open=False,
    kwargs={"prepare_threshold": None},
)


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    # Create a SQLAlchemy engine without connection pool
    # Used by pytest
    # Sync engine uses migration URL (direct session when POSTGRES_MIGRATION_* set).
    connection_query = _settings.postgres_migration_query or _settings.postgres_query
    connect_args = get_sqlalchemy_psycopg_connect_args(connection_query)
    return create_engine(
        url=MIGRATION_DB_URL,
        json_serializer=orjson_serializer,
        json_deserializer=orjson.loads,
        connect_args=connect_args,
    )


# SQLAlchemy
engine = get_engine()

Base = declarative_base()


async def init_db():
    Base.metadata.create_all(engine)


# Fix AttributeError: 'Session' object has no attribute 'exec'
# https://github.com/fastapi/sqlmodel/issues/75
SessionLocal = sessionmaker(class_=SQLModelSession, autocommit=False, autoflush=False, bind=engine)


# Sync engine only: an AsyncSession bound to it fails at the first query.
async def get_session() -> AsyncIterator[SQLModelSession]:
    with SessionLocal() as session:
        yield session


@lru_cache(maxsize=1)
def get_async_engine() -> AsyncEngine:
    # fastapi-users attend une AsyncSession (await session.execute) : moteur
    # asynchrone dédié, même URL psycopg que le moteur sync, créé à la demande.
    connection_query = _settings.postgres_migration_query or _settings.postgres_query
    return create_async_engine(
        url=MIGRATION_DB_URL,
        json_serializer=orjson_serializer,
        json_deserializer=orjson.loads,
        connect_args=get_sqlalchemy_psycopg_connect_args(connection_query),
    )


async def get_async_session() -> AsyncIterator[AsyncSession]:
    async with AsyncSession(get_async_engine(), expire_on_commit=False) as session:
        yield session


# Databases query builder

database = Database(DB_URL, max_inactive_connection_lifetime=300)
