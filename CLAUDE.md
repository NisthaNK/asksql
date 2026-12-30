# AskSQL: context for Claude Code

## Who I am
- Nistha, IIT KGP '26 (Chemical). Working at Standard Chartered, moving into SDE / backend roles.
- I'm LEARNING backend engineering through this project. The goal is understanding, not speed.
- Mac (Apple chip), VS Code, Python 3, Docker Desktop, GitHub CLI.

## How to work with me (most important)
- Do NOT write feature code unless I explicitly say "write it".
- When I ask how to do something: explain the concept first (what, why, tiny example),
  then give hints and point to official docs. Let me write the code.
- When I share code: review it by severity (bug > security > design > style). Don't rewrite it.
- You MAY write: boilerplate (Dockerfile, compose, CI YAML, requirements.txt deps), test data, seed SQL, tests I ask for.
- I'm new to SQL and Postgres. For database setup (schemas, tables, load scripts, roles) you may write the SQL yourself, but put a plain-English comment on every line, and after each step explain it like I'm a beginner using small examples. Keep other replies short.
- Explain every command before running it. Never run destructive commands without my OK.
- Plain language. Define new terms. Short answers. One question at a time.
- If I'm about to over-engineer, say so.

## The project
AskSQL: natural-language business analytics API. User asks in English, gets a correct, safe answer.
Flow: question -> schema + metric definitions -> LLM writes SQL -> safety guard -> read-only DB -> result (+ chart hint).

## Stack
Python 3, FastAPI, PostgreSQL 16 (Docker), psycopg, sqlglot, Ollama (local LLM).
Later: Redis, pytest, k6, Langfuse.
Also: Docker Compose, GitHub Actions, AWS later. No LangChain/LangGraph. Conversation state in Postgres.

## Architecture (see docs/design.md)
- API: POST /queries -> jobId, GET /queries/{id}, GET /schema
- Job queue: Postgres table, SELECT ... FOR UPDATE SKIP LOCKED
- Worker: retrieve schema + metrics -> generate -> guard -> execute -> store
- LLM client interface with Ollama implementation (Strategy pattern)
- Semantic layer: metrics.yml (metric definitions, SQL snippets, synonyms)
- Target DB: Olist Brazilian e-commerce dataset (Kaggle)
- Later: Redis cache, token-bucket rate limiter, JWT, conversations table, chartHint + CSV

## Safety rules (never break)
1. Generated SQL runs only under a read-only DB role.
2. Parser-based SELECT-only guard.
3. statement_timeout + row limit on every query.
4. LLM sees schema and metrics, never row data.
5. Log tokens, latency, cost per LLM call.

## Roadmap stages
1 Python foundations | 2 Design (LLD) | 3 FastAPI | 4 Databases | 5 Security + testing
6 Caching + messaging | 7 Ship it | 8 System design | 9 AI engineering | 10 Extras

## Current status
v1 Week 1: sync POST /ask

## v1 plan
- Week 1: sync POST /ask + pytest
- Week 2: async POST /queries, GET /queries/{id}, worker with SKIP LOCKED + leases (jobs table in app schema)
- Week 3: eval set ~30 questions with gold SQL + hostile/injection cases; baseline accuracy
- Week 4: metrics.yml + few-shot + join hints; re-measure
- Week 5: GitHub Actions CI + one-command docker compose (db, api, worker)
- Week 6: README with diagram, demo GIF, accuracy before/after, p95 latency, 0/N unsafe

## v2 (later)
- JWT
- Redis rate limiter
- Row-level security
- Langfuse
- MCP
- k6
- Follow-up questions

After v1: Java ledger project.

## Current milestone
Week 1: api.py done; now pytest for is_safe and run_query. I write the code; you teach and review.

Keep replies short: max ~10 lines unless I ask for detail. No recaps of what I already know. Give hints as bullets.

## Decisions
- sql/01_schema.sql = schemas + ALL tables (no separate tables file)
- sql/02_load.sql = TRUNCATE + COPY, wrapped in a transaction
- sql/03_roles.sql = read-only role analyst_ro + grants + REVOKE TEMPORARY and CONNECT FROM PUBLIC
- Timestamps: TIMESTAMP (no TZ — source data has none)
- Before /clear: update Progress log + Decisions
- Money (Decimal) is returned as a JSON string to keep exact precision.
- sql/04_jobs.sql = app.jobs + partial indexes + role app_rw. Separate role because the API/worker must write jobs, but the AI's SQL runs as analyst_ro; keeping them apart means a bad query can never touch the queue, and a bug in app code can never touch olist.
- No user_id on app.jobs yet: there are no users until auth (JWT) in v2; add it then.
- App timestamps use TIMESTAMPTZ (our own data); the TIMESTAMP rule is only for Olist source data.
- Worker retries: no job-level retry when the AI fails (ask() already self-corrects up to 3 times; retrying would repeat the same failure) -> fail_job. Infrastructure failures (DB down, Ollama down, model missing) -> requeue_job, up to max_attempts (3), then failed.
- Lease = 2 minutes (LEASE_SECONDS in jobs.py), longer than a normal ask(). No lease renewal (heartbeat) yet; if a job outlives its lease, the guard (status + worker_id + attempts) discards the stale result.
- Test isolation: test jobs start with "[pytest]"; conftest deletes them as the admin user (app_rw can't DELETE). isolated_queue locks all other queued rows so SKIP LOCKED hides them from claim_job.
- AskSQL is Python/FastAPI end to end. Java/Spring Boot is reserved for a separate future project (event-driven microservices saga).

## Progress log
- All 9 Olist tables built and loaded; full rebuild test passed; pushed (a82461a).
- Notes: no FK products→translation (13 products, 2 missing categories) — use LEFT JOIN; geolocation uses generated id.
- 03_roles.sql done: analyst_ro (password from .env ANALYST_RO_PASSWORD, passed with psql -v). SELECT only on olist; no access to app; no TEMP; ALTER DEFAULT PRIVILEGES covers future olist tables (verified).
- sql/tests/roles_test.sql: 1 success + 6 expected refusals. scripts/rebuild.sh = down -v, up, 01, 02, 03, tests (PASS/FAIL). Full run passed.
- Gotchas: psql ignores trailing comments after \gexec (put on own line); connecting to localhost INSIDE the container skips the password (pg_hba trust), so tests use the container IP.
- Piece 1 run_query done: SQL-level LIMIT wrap with truncated flag, 5s timeout via options, clear error if password missing; tested.
- Piece 2 get_schema done: parameterized, errors on empty/truncated, includes FK relationships from pg_constraint.
- Piece 3 generate_sql done; first eval run: 2/6 ran correctly; failures are hallucinated columns, wrong table, wrong join path, and a silent semantic bug (customer_id vs customer_unique_id).
- Piece 4 is_safe done with sqlglot: 8 checks, 12 test cases pass.
- is_safe review fixes: function allow-list (exp.Func + sql_name) instead of block-list; 3-part names blocked via table.catalog; added 3 sneaky tests + 5 realistic must-pass queries. 20/20 pass (e397e65).
- Piece 5 done: ask() with self-correcting retries and early stop on repeated SQL. Eval run 2: ran 5/6, correct 2/6. Lessons in evals/notes.md.
- Week 1 api.py: POST /ask (Pydantic AskRequest/AskResponse), GET /health. 503 when DB/Ollama down; 200 + ok=false when AI can't produce working SQL (request was valid). Sync def (ask() blocks).
- api.py review fixes: ask() retries on QueryCanceled + bad SQL but re-raises other OperationalError (DB down -> 503); api.py maps ollama.ResponseError (e.g. model not pulled) to 503; HTTPExceptions use "from None".
- pytest added: tests/test_is_safe.py (20 parametrized cases, ids, assert message), pytest.ini (pythonpath = ., "db" marker). 20/20 pass (def204a).
- Password check moved from import time into run_query (os.getenv per call), so it's testable and importing ask.py no longer needs .env.
- tests/test_run_query.py (@pytest.mark.db): truncated, exact-limit edge case, 5s timeout. tests/test_config.py (not db): run_query refuses without password (monkeypatch.delenv). 24/24 pass. Run without Docker: pytest -m "not db".
- Week 1 done (sync POST /ask + pytest, --strict-markers).
- Week 2 Piece 1: sql/04_jobs.sql (app.jobs, CHECK on status, partial indexes for worker + janitor, app_rw with SELECT/INSERT/UPDATE only). roles_test.sql now 11 tests (adds analyst_ro can't write jobs; app_rw can insert/update/select, can't read olist, can't delete). rebuild.sh: 7 steps, expects 9 refusals, fails early if a password is missing. Full rebuild PASS; pytest 24/24.
- Gotcha: psql \c :'var' keeps the quotes literally; pass a no-space URI (postgresql://user:pw@host/db) and use \c :var.
- Week 2 Piece 2: jobs.py (connect() as app_rw with dict_row + 5s timeout, password checked per call; create_job, get_job). api.py: POST /queries -> 202 {id, status, created_at}; GET /queries/{job_id} -> 200/404, unpacks result jsonb into columns/rows/truncated, hides worker_id/locked_until; job_id limited to 1..BIGINT max (else 422, not 500); 503 if DB down. tests/test_jobs_api.py: 3 db + 2 validation tests. pytest 29/29.
- Contract: worker stores result jsonb as run_query's dict {"columns", "rows", "truncated"}.
- Week 2 Piece 3: jobs.py claim_job (UPDATE ... WHERE id = (SELECT ... FOR UPDATE SKIP LOCKED), optional conn), complete_job / fail_job / requeue_job (guarded: status='running' AND worker_id AND attempts; return bool), requeue_expired (janitor). worker.py: janitor -> claim -> ask -> complete/fail/requeue, DB-down backoff 5s, Ctrl+C clean exit. tests/conftest.py (admin cleanup of [pytest] rows, db tests only; isolated_queue). tests/test_worker_sql.py: SKIP LOCKED, guard wrong/right worker (Decimal/date stored as strings), janitor, out of attempts. pytest 34/34; -m "not db" 23 pass. Worker not run yet.
- Don't run pytest while a worker is running (it could claim test jobs).
- Next: run worker.py by hand end to end (POST /queries -> worker -> GET shows succeeded); then Week 3 eval set.