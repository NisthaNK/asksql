import pytest
from ask import is_safe

# Each row: (sql, should it be allowed?)
CASES = [
    # --- must be ALLOWED ---
    ("SELECT count(*) FROM olist.orders", True),
    ("SELECT order_id FROM olist.orders UNION SELECT order_id FROM olist.order_items", True),
    ("WITH t AS (SELECT * FROM olist.orders) SELECT count(*) FROM t", True),
    ("SELECT payment_type, ROUND(AVG(payment_value), 2) FROM olist.order_payments GROUP BY payment_type", True),
    ("SELECT DATE_TRUNC('month', order_purchase_timestamp) AS m, COUNT(*) FROM olist.orders GROUP BY 1", True),
    ("SELECT EXTRACT(YEAR FROM order_purchase_timestamp), COUNT(DISTINCT customer_id) FROM olist.orders GROUP BY 1", True),
    ("SELECT CASE WHEN review_score >= 4 THEN 'good' ELSE 'bad' END, COUNT(*) FROM olist.order_reviews GROUP BY 1", True),
    ("SELECT seller_id, RANK() OVER (ORDER BY COUNT(*) DESC) FROM olist.order_items GROUP BY seller_id", True),
    # --- must be BLOCKED ---
    ("", False),
    ("SELECT 1; DROP TABLE olist.orders", False),
    ("DELETE FROM olist.orders", False),
    ("WITH d AS (DELETE FROM olist.orders RETURNING *) SELECT * FROM d", False),
    ("SELECT * INTO olist.copy FROM olist.orders", False),
    ("SELECT * FROM olist.orders FOR UPDATE", False),
    ("SELECT * FROM app.jobs", False),
    ("SELECT * FROM orders", False),
    ("SELECT pg_sleep(10)", False),
    ("SELECT query_to_xml('select * from app.jobs', true, true, '')", False),
    ("SELECT * FROM otherdb.olist.orders", False),
    ("SELECT current_setting('data_directory')", False),
]


@pytest.mark.parametrize("sql, expected", CASES, ids=[sql[:40] or "<empty>" for sql, _ in CASES])
def test_is_safe(sql, expected):
    ok, reason = is_safe(sql)
    assert ok == expected, f"is_safe said {ok} ({reason}) for: {sql}"