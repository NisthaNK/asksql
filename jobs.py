import json
import os

import psycopg
from psycopg.rows import dict_row
from dotenv import load_dotenv

load_dotenv()   # reads .env so os.getenv(...) can see APP_RW_PASSWORD

LEASE_SECONDS = 120   # a claimed job belongs to its worker for 2 minutes; after that the janitor may re-queue it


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


# ===== Week 2 Piece 3: used by the worker =====

def claim_job(worker_id: str, conn: psycopg.Connection | None = None) -> dict | None:
    # Grab the oldest queued job and mark it running, in ONE statement.
    # FOR UPDATE locks the chosen row; SKIP LOCKED = "if another worker holds a lock on a row, skip it, don't wait".
    # Pass conn to keep the transaction open (the SKIP LOCKED test does this); otherwise it commits right away.
    sql = """
        UPDATE app.jobs
        SET status       = 'running',
            attempts     = attempts + 1,
            worker_id    = %s,
            started_at   = COALESCE(started_at, now()),          -- keep the FIRST pickup time
            locked_until = now() + make_interval(secs => %s)     -- the lease
        WHERE id = (
            SELECT id FROM app.jobs
            WHERE status = 'queued'
            ORDER BY created_at                                  -- oldest first (uses the partial index)
            LIMIT 1
            FOR UPDATE SKIP LOCKED
        )
        RETURNING id, question, attempts
    """
    params = (worker_id, LEASE_SECONDS)
    if conn is not None:
        return conn.execute(sql, params).fetchone()              # caller decides when to commit
    with connect() as conn:
        return conn.execute(sql, params).fetchone()              # None if the queue is empty


def complete_job(job_id: int, worker_id: str, attempts: int, sql: str, result: dict) -> bool:
    # Save a success, but ONLY if this worker still owns this attempt of the job (the guard).
    payload = json.dumps(result, default=str)                    # Decimal/date -> string (keeps money exact)
    with connect() as conn:
        cur = conn.execute(
            """
            UPDATE app.jobs
            SET status = 'succeeded', sql = %s, result = %s::jsonb,
                finished_at = now(), locked_until = NULL
            WHERE id = %s AND status = 'running' AND worker_id = %s AND attempts = %s
            """,
            (sql, payload, job_id, worker_id, attempts),
        )
        return cur.rowcount == 1                                 # False = someone else owns it now


def fail_job(job_id: int, worker_id: str, attempts: int, error: str, sql: str | None = None) -> bool:
    # Save a final failure (the AI couldn't write working SQL). Same guard as complete_job.
    with connect() as conn:
        cur = conn.execute(
            """
            UPDATE app.jobs
            SET status = 'failed', sql = %s, error = %s,
                finished_at = now(), locked_until = NULL
            WHERE id = %s AND status = 'running' AND worker_id = %s AND attempts = %s
            """,
            (sql, error, job_id, worker_id, attempts),
        )
        return cur.rowcount == 1


def requeue_job(job_id: int, worker_id: str, attempts: int, error: str) -> bool:
    # Infrastructure problem (DB/Ollama down): give the job back, or fail it if it's out of attempts. Same guard.
    with connect() as conn:
        cur = conn.execute(
            """
            UPDATE app.jobs
            SET status      = CASE WHEN attempts < max_attempts THEN 'queued' ELSE 'failed' END,
                finished_at = CASE WHEN attempts < max_attempts THEN NULL ELSE now() END,
                error = %s, worker_id = NULL, locked_until = NULL
            WHERE id = %s AND status = 'running' AND worker_id = %s AND attempts = %s
            """,
            (error, job_id, worker_id, attempts),
        )
        return cur.rowcount == 1


def requeue_expired() -> int:
    # The janitor: a running job whose lease is in the past belongs to a dead worker. Rescue it.
    with connect() as conn:
        cur = conn.execute(
            """
            UPDATE app.jobs
            SET status      = CASE WHEN attempts < max_attempts THEN 'queued' ELSE 'failed' END,
                error       = CASE WHEN attempts < max_attempts THEN error ELSE 'lease expired' END,
                finished_at = CASE WHEN attempts < max_attempts THEN NULL ELSE now() END,
                worker_id = NULL, locked_until = NULL
            WHERE status = 'running' AND locked_until < now()      -- uses the janitor's partial index
            """
        )
        return cur.rowcount                                      # how many jobs were rescued
