import os
from collections.abc import AsyncGenerator
from urllib.parse import quote_plus

from fastapi import FastAPI
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase



mysql_user = os.environ["MYSQL_USER"]
mysql_pwd = quote_plus(os.environ["MYSQL_PWD"])
mysql_host = os.environ["MYSQL_HOST"]
mysql_database = os.environ["MYSQL_DATABASE"]

if mysql_host.startswith("/cloudsql/"):
    # Cloud Run → Cloud SQL（ソケットで接続）
    DATABASE_URL = (
        f"mysql+asyncmy://{mysql_user}:{mysql_pwd}@/{mysql_database}"
        f"?unix_socket={mysql_host}&charset=utf8mb4"
    )
else:
    # ローカル → docker の MySQL（ホスト名で接続）
    DATABASE_URL = (
        f"mysql+asyncmy://{mysql_user}:{mysql_pwd}@{mysql_host}:3306/{mysql_database}"
        f"?charset=utf8mb4"
    )


engine = create_async_engine(
    DATABASE_URL,
    echo=True,
    pool_pre_ping=True,
)


AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    autoflush=False,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    pass


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as db:
        yield db


async def lifespan(app: FastAPI):
    from api.seed import seed_categories

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    await seed_categories()

    yield

    await engine.dispose()