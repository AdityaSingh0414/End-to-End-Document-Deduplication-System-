"""
tests/conftest.py
-----------------
Global pytest configuration.

The production application stores its SQLite database in `data/dedup.db`. The test
suite must never write into it, otherwise every `pytest` run would pollute the
Streamlit sidebar with junk sessions. We therefore point the database layer at a
throw-away file *before* `database.db` is imported anywhere.
"""

import os
import sys
import tempfile

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

# Must be set before `database.db` is imported by any test module.
_TEST_DB_DIR = tempfile.mkdtemp(prefix="dedup_test_db_")
os.environ.setdefault("DEDUP_DATABASE_URL", f"sqlite:///{os.path.join(_TEST_DB_DIR, 'test_dedup.db')}")
