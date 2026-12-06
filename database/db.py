"""Create the SQLAlchemy engine and provide safe, transaction-scoped DB sessions."""

import os
from contextlib import contextmanager
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, scoped_session
from config.settings import DB_PATH, DATA_DIR
from database.models import Base

os.makedirs(DATA_DIR, exist_ok=True)

# Allow the database location to be overridden (used by the test-suite so that
# running `pytest` never pollutes the real application database).
DATABASE_URL = os.environ.get("DEDUP_DATABASE_URL") or f"sqlite:///{DB_PATH}"

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {},
    echo=False,
)

SessionLocal = scoped_session(
    sessionmaker(autocommit=False, autoflush=False, expire_on_commit=False, bind=engine)
)

# Columns added after the initial release; applied to pre-existing SQLite files
# so that upgrading the project never requires deleting a user's analysis history.
_ADDED_COLUMNS = {
    "upload_sessions": {
        "total_comparisons": "INTEGER DEFAULT 0",
        "akaze_comparisons": "INTEGER DEFAULT 0",
    },
}


def _migrate_existing_schema():
    """Adds any missing columns to an already-created SQLite database (idempotent)."""
    if not DATABASE_URL.startswith("sqlite"):
        return
    with engine.begin() as conn:
        for table, columns in _ADDED_COLUMNS.items():
            rows = conn.exec_driver_sql(f"PRAGMA table_info({table})").fetchall()
            if not rows:
                continue  # Table does not exist yet; create_all() will handle it.
            existing = {row[1] for row in rows}
            for column, ddl in columns.items():
                if column not in existing:
                    conn.exec_driver_sql(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")


def init_db():
    """Initializes the database by creating all tables defined in models.py."""
    Base.metadata.create_all(bind=engine)
    _migrate_existing_schema()


@contextmanager
def get_db():
    """Yield one transaction; commit on success, roll back on error, and always close it."""
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

