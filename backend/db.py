"""
db.py — database engine and session management.

The server stores public government data only: circulars, their derived
classifications, and the category lookup. There are no user tables, so there
is nothing here that needs per-user access control.

Defaults to SQLite so the prototype runs with no infrastructure. Set
DATABASE_URL to a Postgres URL for deployment; the models are written against
SQLAlchemy Core types that work on both.
"""
import os
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from models import Base

BACKEND_DIR = Path(__file__).parent
DEFAULT_SQLITE = f"sqlite:///{BACKEND_DIR / 'normify.db'}"

DATABASE_URL = os.getenv("DATABASE_URL", DEFAULT_SQLITE)

# check_same_thread is a SQLite-only concern; passing it to Postgres errors.
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(DATABASE_URL, connect_args=connect_args, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


def _add_missing_columns() -> None:
    """
    Adds columns that exist on a model but not yet in the database.

    create_all() creates missing tables and never touches an existing one,
    so adding a field to a model leaves every database created before that
    change broken: the table is there, the column is not, and every query
    naming it fails with "no such column". For a prototype with no
    migration tool, silently losing the developer's crawled data to a
    schema change is far worse than a narrow ALTER on startup.

    Deliberately limited to adding nullable columns. It never drops,
    renames or retypes anything, so it cannot destroy data. Anything beyond
    that needs a real migration, and a deployment on Postgres should be
    using Alembic rather than this.
    """
    from sqlalchemy import inspect, text

    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())

    with engine.begin() as connection:
        for table in Base.metadata.sorted_tables:
            if table.name not in existing_tables:
                continue  # create_all handles a brand new table
            present = {col["name"] for col in inspector.get_columns(table.name)}
            for column in table.columns:
                if column.name in present or column.primary_key:
                    continue
                if not column.nullable and column.default is None:
                    # Cannot be back-filled safely; leave it for a real
                    # migration rather than guessing a value.
                    print(f"[db] {table.name}.{column.name} is missing and "
                          f"NOT NULL; skipping. A migration is needed.")
                    continue
                type_sql = column.type.compile(dialect=engine.dialect)
                connection.execute(text(
                    f"ALTER TABLE {table.name} ADD COLUMN "
                    f"{column.name} {type_sql}"
                ))
                print(f"[db] added column {table.name}.{column.name}")


def init_db() -> None:
    """Creates tables if they do not exist. Safe to call repeatedly."""
    Base.metadata.create_all(bind=engine)
    _add_missing_columns()


def get_session():
    """FastAPI dependency yielding a session and always closing it."""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
