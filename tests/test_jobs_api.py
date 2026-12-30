import pytest
from fastapi.testclient import TestClient

from api import app

client = TestClient(app)        # a fake browser: calls the API in memory, no server needed


# ----- these need the database (Docker) -----

@pytest.mark.db
def test_post_returns_202_and_id():
    r = client.post("/queries", json={"question": "[pytest] How many orders are there?"})
    assert r.status_code == 202
    body = r.json()
    assert isinstance(body["id"], int)
    assert body["status"] == "queued"


@pytest.mark.db
def test_get_new_job_shows_queued():
    job_id = client.post("/queries", json={"question": "[pytest] How many sellers are there?"}).json()["id"]
    r = client.get(f"/queries/{job_id}")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "queued"
    assert body["question"] == "[pytest] How many sellers are there?"
    assert body["sql"] is None and body["rows"] is None and body["error"] is None   # worker hasn't run
    assert "worker_id" not in body and "locked_until" not in body                   # internal fields stay hidden


@pytest.mark.db
def test_get_missing_job_returns_404():
    r = client.get("/queries/999999999")
    assert r.status_code == 404


# ----- validation fails before any database code runs, so these work without Docker -----

def test_post_too_short_question_returns_422():
    r = client.post("/queries", json={"question": "hi"})
    assert r.status_code == 422


def test_get_non_numeric_id_returns_422():
    r = client.get("/queries/abc")
    assert r.status_code == 422
