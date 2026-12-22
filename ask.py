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


def get_schema(schema: str = "olist") -> str:
    sql = f"""
        SELECT table_name, column_name, data_type
        FROM information_schema.columns
        WHERE table_schema = 'olist'
        ORDER BY table_name, ordinal_position
    """
    result = run_query(sql)

    if result["truncated"]: 
        raise RuntimeError("schema was cut off - increase max_rows")
    
    tables = {}                                   # empty dict: table name → list of columns
    for table, column, dtype in result["rows"]:             # unpack each row into 3 variables
        if table not in tables:
            tables[table] = []                    # first time seeing this table: start an empty list
        tables[table].append(f"{column} {dtype}") # add "id integer" to that table's list
    lines = []
    for table, cols in tables.items():             # .items() gives (key, value) pairs
        lines.append(f"{schema}.{table}({', '.join(cols)})")

    return "\n".join(lines)

if __name__ == "__main__":
    print(get_schema())