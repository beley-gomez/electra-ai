from alembic import context
from sqlalchemy import create_engine, pool

from app import models  # noqa: F401  (registra las tablas en Base.metadata)
from app.config import get_settings
from app.db import Base

url = context.config.attributes.get("url") or get_settings().database_url
engine = create_engine(url, poolclass=pool.NullPool)
with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata, compare_type=True, render_as_batch=True)
    with context.begin_transaction():
        context.run_migrations()
engine.dispose()
