from functools import lru_cache
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import get_settings


class Base(DeclarativeBase):
    pass


@lru_cache
def get_engine():
    return create_engine(get_settings().database_url, pool_pre_ping=True)


@lru_cache
def _session_factory():
    return sessionmaker(bind=get_engine(), expire_on_commit=False)


def get_db():
    db = _session_factory()()
    try:
        yield db
    finally:
        db.close()


def migrate(url: str | None = None) -> None:
    """Lleva la base de datos a la última migración (equivale a `alembic upgrade head`)."""
    cfg = Config(str(Path(__file__).resolve().parent.parent / "alembic.ini"))
    if url:
        cfg.attributes["url"] = url
    command.upgrade(cfg, "head")
