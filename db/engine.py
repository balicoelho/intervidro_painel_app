"""Engine SQLite assíncrono com aiosqlite."""

import os
from pathlib import Path

from sqlalchemy import inspect, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    f"sqlite+aiosqlite:///{Path(__file__).parent.parent / 'intervidro.db'}",
)

engine = create_async_engine(DATABASE_URL, echo=False)
AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


async def create_tables() -> None:
    """Cria todas as tabelas no banco de dados."""
    from db.models import PasswordResetToken, PesquisaSatisfacao, ProducaoWebhookLog, Session, User  # noqa: F401
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        columns = await conn.run_sync(
            lambda sync_conn: [col["name"] for col in inspect(sync_conn).get_columns("users")]
        )
        if "role" not in columns:
            await conn.execute(
                text("ALTER TABLE users ADD COLUMN role VARCHAR(32) NOT NULL DEFAULT 'pcp'")
            )


async def get_db():
    """Dependency FastAPI que provê uma AsyncSession."""
    async with AsyncSessionLocal() as session:
        yield session
