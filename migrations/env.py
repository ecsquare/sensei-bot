"""Alembic runs from a dev machine against Supabase Postgres (the app itself uses the REST connector).

    set -a; . ./.env; set +a; alembic upgrade head
"""
import os
import sys
from logging.config import fileConfig
from pathlib import Path

from alembic import context
from sqlalchemy import create_engine, pool

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sensei.db import metadata  # noqa: E402

if context.config.config_file_name:
    fileConfig(context.config.config_file_name)

url = os.environ.get("DATABASE_URL")
if not url:
    sys.exit("DATABASE_URL is not set. Put Supabase's session pooler URL in .env, then: set -a; . ./.env; set +a")
url = url.replace("postgresql://", "postgresql+psycopg://", 1)  # accept the URI exactly as Supabase shows it


def include_object(obj, name, type_, reflected, compare_to):
    return type_ != "table" or obj.schema in (None, "public")  # leave Supabase's own schemas alone


if context.is_offline_mode():
    context.configure(url=url, target_metadata=metadata, literal_binds=True, include_object=include_object)
    with context.begin_transaction():
        context.run_migrations()
else:
    with create_engine(url, poolclass=pool.NullPool).connect() as connection:
        context.configure(connection=connection, target_metadata=metadata, include_object=include_object)
        with context.begin_transaction():
            context.run_migrations()
