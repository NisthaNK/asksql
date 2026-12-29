import psycopg
import pytest

from ask import run_query

pytestmark = pytest.mark.db          # every test in this file needs Docker/Postgres running


def test_more_rows_than_limit_is_truncated():
    result = run_query("SELECT generate_series(1, 10)", max_rows=5)   # 10 rows exist
    assert len(result["rows"]) == 5          # only 5 handed back
    assert result["truncated"] is True       # and we're told there were more


def test_exactly_limit_is_not_truncated():
    result = run_query("SELECT generate_series(1, 5)", max_rows=5)    # exactly 5 rows exist
    assert len(result["rows"]) == 5
    assert result["truncated"] is False      # nothing was cut off: the edge case


def test_slow_query_times_out():
    with pytest.raises(psycopg.errors.QueryCanceled):   # the 5-second timeout must kill it
        run_query("SELECT pg_sleep(6)")