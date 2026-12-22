import os
import psycopg
from dotenv import load_dotenv

load_dotenv()   # reads your .env file so os.getenv(...) can see the values

password = os.getenv("ANALYST_RO_PASSWORD")
if not password:
    raise RuntimeError("ANALYST_RO_PASSWORD is not set — check your .env file")

def run_query(sql: str, max_rows: int = 1000, params: tuple | None = None) -> dict:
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
            cur.execute(wrapped, params)                        # run the wrapped, limited SQL; psycopg fills each %s safely from params
            columns = [col.name for col in cur.description]    # column names, e.g. ['count']
            rows = cur.fetchall()                               # at most max_rows+1 rows, safe to take all
            truncated = len(rows) > max_rows                    # an extra row came back -> there was more
            return {"columns": columns, "rows": rows[:max_rows], "truncated": truncated}  # hand the result back


def get_schema(schema: str = "olist") -> str:
    sql = """
        SELECT table_name, column_name, data_type
        FROM information_schema.columns
        WHERE table_schema = %s
        ORDER BY table_name, ordinal_position
    """
    result = run_query(sql, params=(schema,))      # (schema,) is a 1-item tuple; the comma makes it a tuple

    if result["truncated"]:
        raise RuntimeError("schema was cut off - increase max_rows")
    if not result["rows"]:
        raise RuntimeError(f"no columns found for schema '{schema}' - typo, or no access?")

    tables = {}                                   # empty dict: table name → list of columns
    for table, column, dtype in result["rows"]:             # unpack each row into 3 variables
        tables.setdefault(table, []).append(f"{column} {dtype}")
    lines = []
    for table, cols in tables.items():             # .items() gives (key, value) pairs
        lines.append(f"{schema}.{table}({', '.join(cols)})")

    # --- Relationships (foreign keys) ---
    fk_sql = """
        SELECT conrelid::regclass::text, pg_get_constraintdef(oid)
        FROM pg_constraint
        WHERE contype = 'f'
          AND connamespace = %s::regnamespace
        ORDER BY 1
    """
    fk_result = run_query(fk_sql, params=(schema,))   # same query as your test, but for whichever schema was asked

    lines.append("")                                  # a blank line to separate tables from relationships
    lines.append("Relationships:")                    # a heading so the AI knows what follows
    for table, definition in fk_result["rows"]:       # each row is like ('olist.orders', 'FOREIGN KEY (...) REFERENCES ...')
        lines.append(f"{table}: {definition}")        # one readable line per relationship

    return "\n".join(lines)

if __name__ == "__main__":
    print(run_query("SELECT count(*) FROM olist.orders"))            # expect 99441
    print(run_query("SELECT * FROM olist.order_items;", max_rows=3)) # expect 3 rows, truncated True
    try:
        run_query("SELECT pg_sleep(6)")                               # expect timeout
    except Exception as e:
        print("Timeout works:", e)
    print(get_schema())                                               # expect 9 table lines
