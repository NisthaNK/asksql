import os
import psycopg
import ollama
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


SYSTEM_PROMPT = """You are an expert PostgreSQL analyst.
Rules:
- Write ONE PostgreSQL SELECT query that answers the question.
- Use ONLY the tables and columns in the schema below. Always write schema-qualified names like olist.orders.
- Use the Relationships section to join tables correctly.
- Return ONLY the SQL. No explanation, no markdown."""


def generate_sql(question: str, schema_text: str) -> str:
    # 1. Build the message: the schema first, then the question
    user_message = f"Schema:\n{schema_text}\n\nQuestion: {question}"

    # 2. Send it to the local AI. Two messages: the rules (system) and the request (user)
    response = ollama.chat(
        model="qwen2.5-coder:7b",
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_message},
        ],
        options={"temperature": 0},     # 0 = consistent answers, same question → same SQL
    )

    # 3. Take the text of the AI's reply
    text = response["message"]["content"]

    # 4. Clean it: remove ```sql and ``` fences, then extra spaces/newlines
    text = text.replace("```sql", "").replace("```", "").strip()

    # 5. Hand back the clean SQL
    return text

if __name__ == "__main__":
    print(run_query("SELECT count(*) FROM olist.orders"))
    print(run_query("SELECT * FROM olist.order_items;", max_rows=3))
    try:
        run_query("SELECT pg_sleep(6)")
    except Exception as e:
        print("Timeout works:", e)
    print(get_schema())

    schema_text = get_schema()          # ← this line creates schema_text BEFORE the loop uses it
    for q in ["Which city has the most customers?",
              "Average order value by payment type",
              "Top 5 product categories in English by number of items sold",
              "Which sellers have the highest average review score? Only sellers with at least 50 reviews",
              "How many orders were delivered late (after the estimated date)?"]:
        sql = generate_sql(q, schema_text)
        print("\nQ:", q)
        print("SQL:", sql)
        try:
            print("Result:", run_query(sql)["rows"][:5])
        except Exception as e:
            print("FAILED:", e)