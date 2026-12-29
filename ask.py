import os
import psycopg
import ollama
import sqlglot
from sqlglot import exp
from dotenv import load_dotenv

load_dotenv()   # reads your .env file so os.getenv(...) can see the values

def run_query(sql: str, max_rows: int = 1000, params: tuple | None = None) -> dict:
    password = os.getenv("ANALYST_RO_PASSWORD")                 # read the password fresh on every call
    if not password:                                            # missing or empty -> refuse before connecting
        raise RuntimeError("ANALYST_RO_PASSWORD is not set — check your .env file")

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


def generate_sql(question: str, schema_text: str,
                 previous_sql: str | None = None, error: str | None = None) -> str:
    # Normal message: schema + question
    user_message = f"Schema:\n{schema_text}\n\nQuestion: {question}"

    # NEW: on a retry, show the AI its last attempt and what went wrong
    if previous_sql and error:
        user_message += (
            f"\n\nYour previous SQL was:\n{previous_sql}\n\n"
            f"It failed with this error:\n{error}\n\n"
            "Write a corrected query. Use only tables and columns from the schema, "
            "and follow the Relationships section for joins."
        )

    response = ollama.chat(
        model="qwen2.5-coder:7b",
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_message},
        ],
        options={"temperature": 0},
    )
    text = response["message"]["content"]
    text = text.replace("```sql", "").replace("```", "").strip()
    return text


ALLOWED_SCHEMA = "olist"

# Allow-list: ONLY these functions may appear. Everything else is blocked.
ALLOWED_FUNCTIONS = {
    # counting and maths
    "COUNT", "SUM", "AVG", "MIN", "MAX", "ROUND", "ABS", "CEIL", "FLOOR",
    "STDDEV", "STDDEV_SAMP", "STDDEV_POP", "VARIANCE",
    # text
    "LOWER", "UPPER", "LENGTH", "TRIM", "SUBSTRING", "CONCAT", "REPLACE",
    # dates
    "EXTRACT", "DATE_TRUNC", "TIMESTAMP_TRUNC", "DATE_PART", "AGE", "NOW",
    "CURRENT_DATE", "CURRENT_TIMESTAMP", "TO_CHAR",
    # logic and types
    "COALESCE", "NULLIF", "CAST", "TRY_CAST", "CASE", "IF", "GREATEST", "LEAST",
    # ranking
    "ROW_NUMBER", "RANK", "DENSE_RANK", "PERCENTILE_CONT", "PERCENTILE_DISC",
}


def function_name(func: exp.Func) -> str:
    # sqlglot stores functions it doesn't know (like pg_sleep) as "Anonymous" with the real name in .name;
    # functions it knows (like COUNT) give their SQL name through sql_name()
    if isinstance(func, exp.Anonymous):
        return func.name.upper()
    return func.sql_name().upper()


def is_safe(sql: str) -> tuple[bool, str]:
    # Check 1: empty input
    if not sql or not sql.strip():
        return False, "empty query"

    # Check 2: can sqlglot understand it? (builds the tree)
    try:
        statements = [s for s in sqlglot.parse(sql, read="postgres") if s is not None]
    except sqlglot.errors.ParseError as e:
        return False, f"could not parse SQL: {e}"

    # Check 3: exactly one command
    if len(statements) != 1:
        return False, f"expected exactly 1 statement, got {len(statements)}"
    tree = statements[0]

    # Check 4: must be a read query (SELECT, or UNION of SELECTs)
    if not isinstance(tree, exp.Query):
        return False, f"only SELECT queries are allowed, got {tree.key.upper()}"

    # Check 5: no write hidden anywhere inside
    if tree.find(exp.Insert, exp.Update, exp.Delete, exp.Merge):
        return False, "query contains a hidden write (INSERT/UPDATE/DELETE/MERGE)"

    # Check 6: no SELECT ... INTO and no FOR UPDATE
    for select in tree.find_all(exp.Select):
        if select.args.get("into"):
            return False, "SELECT ... INTO creates a table; not allowed"
        if select.args.get("locks"):
            return False, "SELECT ... FOR UPDATE/SHARE locks rows; not allowed"

    # Check 7: every table must be exactly olist.<table>
    cte_names = {cte.alias_or_name for cte in tree.find_all(exp.CTE)}
    for table in tree.find_all(exp.Table):
        if table.catalog:                                   # NEW: blocks otherdb.olist.orders
            return False, f"table '{table.sql()}' uses a 3-part name; use {ALLOWED_SCHEMA}.<table>"
        if not table.db and table.name in cte_names:
            continue                                        # a temporary WITH-name, allowed
        if table.db != ALLOWED_SCHEMA:
            return False, f"table '{table.sql()}' is not allowed; use {ALLOWED_SCHEMA}.<table>"

    # Check 8 (NEW): every function must be on the allow-list
    for func in tree.find_all(exp.Func):                   # exp.Func = ALL functions, known or unknown
        name = function_name(func)
        if name not in ALLOWED_FUNCTIONS:
            return False, f"function {name} is not allowed"

    return True, "ok"


def ask(question: str, max_attempts: int = 3) -> dict:
    schema_text = get_schema()                 # get the schema ONCE, before the loop
    previous_sql, error = None, None           # nothing to correct on the first attempt

    for attempt in range(1, max_attempts + 1): # attempt = 1, 2, 3
        sql = generate_sql(question, schema_text, previous_sql, error)

        # Early stop: same SQL as last time means the AI is stuck, so retrying won't help
        if sql == previous_sql:
            print(f"  attempt {attempt}: model repeated the same SQL, stopping")
            return {"question": question, "ok": False, "attempts": attempt,
                    "sql": sql, "error": "model repeated the same SQL"}

        # Safety guard: if blocked, tell the AI why and try again
        ok, reason = is_safe(sql)
        if not ok:
            print(f"  attempt {attempt} blocked: {reason}")
            previous_sql, error = sql, f"Blocked by safety check: {reason}"
            continue                           # skip to the next attempt

        # Run it: if Postgres errors, tell the AI the error and try again
        try:
            result = run_query(sql)
            return {"question": question, "ok": True, "attempts": attempt,
                    "sql": sql, "result": result}
        except psycopg.errors.QueryCanceled as e:      # timeout: AI can try a cheaper query (must come first: it's a subclass of OperationalError)
            print(f"  attempt {attempt} timed out: {str(e).splitlines()[0]}")
            previous_sql, error = sql, str(e)
        except psycopg.OperationalError:               # connection lost / DB down: not the AI's fault
            raise                                      # let api.py turn it into a 503
        except psycopg.Error as e:                     # bad SQL (wrong column, etc.): AI can fix it
            print(f"  attempt {attempt} failed: {str(e).splitlines()[0]}")
            previous_sql, error = sql, str(e)

    # All attempts used up: return a clear failure (don't crash)
    return {"question": question, "ok": False, "attempts": max_attempts,
            "sql": previous_sql, "error": error}


if __name__ == "__main__":
    questions = [
        "Top 5 states by number of customers",
        "Which city has the most customers?",
        "Average order value by payment type",
        "Top 5 product categories in English by number of items sold",
        "Which sellers have the highest average review score? Only sellers with at least 50 reviews",
        "How many orders were delivered late (after the estimated date)?",
    ]
    for q in questions:
        print("\nQ:", q)
        answer = ask(q)
        print("OK:", answer["ok"], "| attempts:", answer["attempts"])
        print("SQL:", answer["sql"])
        if answer["ok"]:
            print("Rows:", answer["result"]["rows"][:5])
        else:
            print("Last error:", answer["error"].splitlines()[0])