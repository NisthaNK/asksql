from datetime import date
from decimal import Decimal

import pytest

from jobs import claim_job, complete_job, connect, create_job, get_job, requeue_expired, requeue_job

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("isolated_queue")]   # every test: needs DB + isolated queue

EMPTY_RESULT = {"columns": [], "rows": [], "truncated": False}


def test_two_workers_never_get_the_same_job():
    j1 = create_job("[pytest] skip locked 1")["id"]
    j2 = create_job("[pytest] skip locked 2")["id"]

    with connect() as conn_a, connect() as conn_b:
        a = claim_job("worker-A", conn=conn_a)   # A's transaction stays OPEN: it still holds the row lock
        b = claim_job("worker-B", conn=conn_b)   # B claims while A holds the lock -> must skip A's row

        assert a is not None and b is not None
        assert a["id"] != b["id"]                # never the same job
        assert {a["id"], b["id"]} == {j1, j2}    # and between them they took exactly our two jobs

        conn_a.rollback()                        # undo both claims; cleanup deletes the rows later
        conn_b.rollback()


def test_complete_with_wrong_worker_changes_nothing():
    job_id = create_job("[pytest] guard")["id"]
    claimed = claim_job("worker-right")
    assert claimed["id"] == job_id

    assert complete_job(job_id, "worker-wrong", claimed["attempts"], "SELECT 1", EMPTY_RESULT) is False

    job = get_job(job_id)
    assert job["status"] == "running"            # untouched
    assert job["sql"] is None and job["result"] is None


def test_complete_with_right_worker_stores_result():
    job_id = create_job("[pytest] complete")["id"]
    claimed = claim_job("worker-right")
    result = {"columns": ["price", "day"], "rows": [(Decimal("19.90"), date(2018, 1, 2))], "truncated": False}

    assert complete_job(job_id, "worker-right", claimed["attempts"], "SELECT 1", result) is True

    job = get_job(job_id)
    assert job["status"] == "succeeded" and job["finished_at"] is not None
    assert job["result"]["rows"] == [["19.90", "2018-01-02"]]   # Decimal and date stored as exact strings


def test_janitor_requeues_expired_lease():
    job_id = create_job("[pytest] janitor")["id"]
    assert claim_job("worker-that-crashed")["id"] == job_id
    with connect() as conn:                      # pretend the worker died 1 minute after its lease ended
        conn.execute("UPDATE app.jobs SET locked_until = now() - interval '1 minute' WHERE id = %s", (job_id,))

    assert requeue_expired() >= 1                # >= because it may also rescue other genuinely stale jobs

    job = get_job(job_id)
    assert job["status"] == "queued"
    assert job["attempts"] == 1                  # the attempt is still counted


def test_requeue_at_max_attempts_fails_the_job():
    job_id = create_job("[pytest] out of attempts")["id"]
    with connect() as conn:                      # 1 attempt allowed, so the first requeue is the last
        conn.execute("UPDATE app.jobs SET max_attempts = 1 WHERE id = %s", (job_id,))
    claimed = claim_job("worker-x")
    assert claimed["id"] == job_id and claimed["attempts"] == 1

    assert requeue_job(job_id, "worker-x", 1, "database unreachable") is True

    job = get_job(job_id)
    assert job["status"] == "failed"
    assert job["error"] == "database unreachable"
    assert job["finished_at"] is not None
