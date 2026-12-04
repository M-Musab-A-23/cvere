"""The test environment, set before any test package is imported.

pytest loads this file first. The settings in backend/app/config.py are read once, when the module
is first imported, and agents/tests imports it (through backend.app) before backend/tests is
collected. Setting the environment in backend/tests/conftest.py was therefore too late on a full
run: the backend tests ran against the development database (cvere.db), with secure cookies and
the real model address.
"""

import os
from pathlib import Path

# The tests run on a throwaway database that is built by the Alembic migrations, the same way a
# real database is, so every run checks that the migrations produce the schema the models need
# (and `alembic check` in CI checks that no model change is missing a migration). The default is a
# SQLite file; TEST_DATABASE_URL points the run at another database, such as PostgreSQL in CI.
# Whatever it is, it is emptied first, so its name must say it is for tests.
TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL", "sqlite:///./test_cvere.db")
if TEST_DATABASE_URL.startswith("sqlite"):
    Path("test_cvere.db").unlink(missing_ok=True)
elif "test" not in TEST_DATABASE_URL.rsplit("/", 1)[-1].lower():
    raise RuntimeError("TEST_DATABASE_URL must name a database with 'test' in its name")
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["LLM_BASE_URL"] = "http://127.0.0.1:1"
# Most tests script the model with holistic-style answers; others select a mode themselves.
os.environ["ASSESSMENT_MODE"] = "holistic"
# Verification is off unless a test turns it on, and never reaches the network or the real cache.
os.environ["VERIFICATION_MODE"] = "off"
os.environ["GITHUB_TOKEN"] = ""
os.environ["HTTP_CACHE_DIR"] = "data/cache/test_http"
os.environ["HTTP_RATE_INTERVAL"] = "0"
os.environ["VERIFICATION_RESOLVE_HOSTS"] = "false"
# The two background workers do not run in tests (see _run_queue_inline).
os.environ["JOB_WORKERS"] = "false"
# The tests talk to http://testserver; the cookie must travel over plain http.
os.environ["COOKIE_SECURE"] = "false"
