from functools import lru_cache

from sqlalchemy import create_engine, inspect, text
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


# Columnas añadidas después de la primera versión. Parche temporal hasta usar Alembic:
# create_all no modifica tablas existentes.
_ADDED_COLUMNS = [
    ("chat_messages", "events", "JSON"),
    ("users", "is_admin", "BOOLEAN NOT NULL DEFAULT FALSE"),
    ("products", "active", "BOOLEAN NOT NULL DEFAULT TRUE"),
    ("support_tickets", "response", "TEXT NOT NULL DEFAULT ''"),
]


def ensure_columns(engine) -> None:
    insp = inspect(engine)
    for table, column, ddl in _ADDED_COLUMNS:
        if insp.has_table(table) and column not in {c["name"] for c in insp.get_columns(table)}:
            with engine.begin() as c:
                c.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}"))
