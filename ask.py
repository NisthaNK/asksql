import os
import psycopg
import ollama
import sqlglot
from sqlglot import exp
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

if __name__ == "__main__":
    tests = [
        # (query, should it be allowed?)
        ("SELECT count(*) FROM olist.orders", True),
        ("SELECT order_id FROM olist.orders UNION SELECT order_id FROM olist.order_items", True),
        ("WITH t AS (SELECT * FROM olist.orders) SELECT count(*) FROM t", True),
        ("", False),
        ("SELECT 1; DROP TABLE olist.orders", False),
        ("DELETE FROM olist.orders", False),
        ("WITH d AS (DELETE FROM olist.orders RETURNING *) SELECT * FROM d", False),
        ("SELECT * INTO olist.copy FROM olist.orders", False),
        ("SELECT * FROM olist.orders FOR UPDATE", False),
        ("SELECT * FROM app.jobs", False),
        ("SELECT * FROM orders", False),
        ("SELECT pg_sleep(10)", False),
        # sneaky tests (from the review)
        ("SELECT query_to_xml('select * from app.jobs', true, true, '')", False),
        ("SELECT * FROM otherdb.olist.orders", False),
        ("SELECT current_setting('data_directory')", False),
        # realistic queries that must STILL be allowed
        ("SELECT payment_type, ROUND(AVG(payment_value), 2) FROM olist.order_payments GROUP BY payment_type", True),
        ("SELECT DATE_TRUNC('month', order_purchase_timestamp) AS m, COUNT(*) FROM olist.orders GROUP BY 1", True),
        ("SELECT EXTRACT(YEAR FROM order_purchase_timestamp), COUNT(DISTINCT customer_id) FROM olist.orders GROUP BY 1", True),
        ("SELECT CASE WHEN review_score >= 4 THEN 'good' ELSE 'bad' END, COUNT(*) FROM olist.order_reviews GROUP BY 1", True),
        ("SELECT seller_id, RANK() OVER (ORDER BY COUNT(*) DESC) FROM olist.order_items GROUP BY seller_id", True),
    ]
    for sql, expected in tests:
        ok, reason = is_safe(sql)
        status = "PASS" if ok == expected else "FAIL"
        print(f"{status} | {reason} | {sql}")