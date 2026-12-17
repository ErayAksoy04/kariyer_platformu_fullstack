"""SQLAlchemy 2.0 AsyncEngine ve AsyncSession yapılandırması (PostgreSQL + pgvector)."""

from contextlib import asynccontextmanager
from typing import AsyncGenerator, Optional

from app.config import settings
from app.db.models import SQLALCHEMY_AVAILABLE

engine = None
async_session_factory = None

if SQLALCHEMY_AVAILABLE and not settings.use_inmemory_fallback:
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    engine = create_async_engine(
        settings.database_url,
        pool_pre_ping=True,
        pool_size=10,
        max_overflow=20,
    )
    async_session_factory = async_sessionmaker(
        engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )


async def get_db_session() -> AsyncGenerator[Optional[object], None]:
    """FastAPI dependency: PostgreSQL aktifse AsyncSession, değilse None (fallback) döner."""
    if async_session_factory is None:
        yield None
        return
    async with async_session_factory() as session:
        yield session


@asynccontextmanager
async def get_worker_db_session() -> AsyncGenerator[Optional[object], None]:
    """
    Celery sync worker içinde asyncio.run() ile güvenli çalışan izole NullPool AsyncSession.
    Event loop kapanması kaynaklı asyncpg 'Event loop is closed' hatasını önler.
    """
    if not (SQLALCHEMY_AVAILABLE and not settings.use_inmemory_fallback):
        yield None
        return
    worker_engine = create_async_engine(settings.database_url, poolclass=NullPool)
    worker_factory = async_sessionmaker(worker_engine, class_=AsyncSession, expire_on_commit=False)
    try:
        async with worker_factory() as session:
            yield session
    finally:
        await worker_engine.dispose()
