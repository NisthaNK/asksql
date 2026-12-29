import pytest

from ask import run_query


def test_run_query_refuses_without_password(monkeypatch):
    monkeypatch.delenv("ANALYST_RO_PASSWORD", raising=False)   # remove it for this test only; raising=False = fine if already missing
    with pytest.raises(RuntimeError, match="ANALYST_RO_PASSWORD"):   # must raise, and the message must name the variable
        run_query("SELECT 1")                                   # fails before touching the DB, so no Docker needed
