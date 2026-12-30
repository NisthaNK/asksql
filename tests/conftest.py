# conftest.py = shared fixtures; pytest loads it automatically for every test in this folder.
import os

import psycopg
import pytest
from dotenv import load_dotenv

load_dotenv()

TEST_PREFIX = "[pytest]"   # every test job's question starts with this, so we can find and delete them


def admin_connect() -> psycopg.Connection:
    # The admin user (from .env) can DELETE; app_rw deliberately can't. Used ONLY for test cleanup/isolation.
    return psycopg.connect(
        host="localhost",
        port=5432,
        dbname=os.environ["POSTGRES_DB"],
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
    )


def delete_pytest_rows() -> None:
    with admin_connect() as conn:
        conn.execute("DELETE FROM app.jobs WHERE question LIKE %s", (TEST_PREFIX + "%",))


@pytest.fixture(scope="session")
def _clean_session():
    delete_pytest_rows()      # before the first db test
    yield
    delete_pytest_rows()      # after the whole run


@pytest.fixture(autouse=True)
def _clean_session_for_db_tests(request):
    # autouse = runs for every test; but it only touches the DB for tests marked db,
    # so `pytest -m "not db"` still works with Docker off.
    if request.node.get_closest_marker("db"):
        request.getfixturevalue("_clean_session")


@pytest.fixture
def isolated_queue():
    # Make the queue look like it holds ONLY this test's jobs:
    # 1) delete leftover [pytest] rows; 2) lock every other queued row in an open admin transaction.
    # claim_job uses SKIP LOCKED, so it can't see the locked rows (e.g. your manual /docs jobs).
    delete_pytest_rows()
    with admin_connect() as admin:
        admin.execute(
            "SELECT id FROM app.jobs WHERE status = 'queued' AND question NOT LIKE %s FOR UPDATE",
            (TEST_PREFIX + "%",),
        )
        yield
        admin.rollback()      # release the locks; nothing was changed
