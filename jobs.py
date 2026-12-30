import os

import psycopg
from psycopg.rows import dict_row
from dotenv import load_dotenv

load_dotenv()   # reads .env so os.getenv(...) can see APP_RW_PASSWORD


def connect() -> psycopg.Connection:
    # The API and worker log in as app_rw: it can read/add/change app.jobs and nothing else.
    password = os.getenv("APP_RW_PASSWORD")                  # read fresh on every call (testable, like run_query)
    if not password:
        raise RuntimeError("APP_RW_PASSWORD is not set — check your .env file")
    return psycopg.connect(
        host="localhost",
        port=5432,
        dbname="olist",
        user="app_rw",
        password=password,
        options="-c statement_timeout=5000",                 # kill any query running over 5 seconds
        row_factory=dict_row,                                # each row comes back as a dict: {"id": 1, ...}
    )


def create_job(question: str) -> dict:
    # Add a new job (status defaults to 'queued') and hand back what the client needs
    with connect() as conn:                                  # the with-block commits when it ends without an error
        return conn.execute(
            "INSERT INTO app.jobs (question) VALUES (%s) RETURNING id, status, created_at",
            (question,),                                     # psycopg fills %s safely; never build SQL with f-strings
        ).fetchone()


def get_job(job_id: int) -> dict | None:
    # Fetch one job, or None if that id doesn't exist. worker_id and locked_until are deliberately not selected.
    with connect() as conn:
        return conn.execute(
            """
            SELECT id, status, question, attempts, created_at, started_at, finished_at,
                   sql, result, error
            FROM app.jobs
            WHERE id = %s
            """,
            (job_id,),
        ).fetchone()                                         # fetchone() gives None when no row matched
