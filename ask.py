import os
import psycopg
from dotenv import load_dotenv

load_dotenv()   # reads your .env file so os.getenv(...) can see the values


def run_query(sql: str, max_rows: int = 100) -> dict:
    with psycopg.connect(
        host="localhost",
        port=5432,
        dbname="olist",
        user="analyst_ro",
        password=os.getenv("ANALYST_RO_PASSWORD"),
    ) as conn:
        with conn.cursor() as cur:                              # open a cursor (creates `cur`)
            cur.execute(sql)                                    # run the SQL we were given
            columns = [col.name for col in cur.description]    # column names, e.g. ['count']
            rows = cur.fetchmany(max_rows)                      # at most max_rows rows
            return {"columns": columns, "rows": rows}           # hand the result back


if __name__ == "__main__":
    # this block only runs when you do: python ask.py
    print(run_query("SELECT order_id, order_status FROM olist.orders", max_rows=3))