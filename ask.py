import os
import psycopg
from dotenv import load_dotenv

load_dotenv()   # reads your .env file so os.getenv(...) can see the values

password = os.getenv("ANALYST_RO_PASSWORD")
if not password:
    raise RuntimeError("ANALYST_RO_PASSWORD is not set — check your .env file")

def run_query(sql: str, max_rows: int = 1000) -> dict:
    inner = sql.strip().rstrip(";").strip()                     # drop spaces and a trailing semicolon
    wrapped = f"SELECT * FROM (\n{inner}\n) AS q LIMIT {max_rows + 1}"  # Postgres stops after max_rows+1 rows

    with psycopg.connect(
        host="localhost",
        port=5432,
        dbname="olist",
        user="analyst_ro",
        password=password,
        options="-c statement_timeout=5000",                    # kill any query running over 5 seconds
    ) as conn:
        with conn.cursor() as cur:                              # open a cursor (creates `cur`)
            cur.execute(wrapped)                                # run the wrapped, limited SQL
            columns = [col.name for col in cur.description]    # column names, e.g. ['count']
            rows = cur.fetchall()                               # at most max_rows+1 rows, safe to take all
            truncated = len(rows) > max_rows                    # an extra row came back -> there was more
            return {"columns": columns, "rows": rows[:max_rows], "truncated": truncated}  # hand the result back


if __name__ == "__main__":
    print(run_query("SELECT count(*) FROM olist.orders"))
    print(run_query("SELECT * FROM olist.order_items;", max_rows=3))
    try:
        run_query("SELECT pg_sleep(6)")          # a query that takes 6 seconds
    except Exception as e:
        print("Timeout works:", e)