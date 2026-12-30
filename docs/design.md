# AskSQL: design doc (v0.1)

## Problem
Non-technical people can't query databases. AskSQL lets a user ask a question in
plain English ("top 10 customers by spend last month") and returns the answer,
by generating SQL with an LLM, checking it is safe, and running it.

## Goals
- Turn an English question into correct SQL for a known database.
- Never modify data: only read-only (SELECT) queries ever run.
- Handle slow queries without blocking the API (async jobs).
- Measure quality: execution accuracy on an evaluation set.
- Run at ₹0 using local models (Ollama).

## Non-goals (for now)
- Charts/dashboards, a polished frontend.
- Multiple databases at once; write queries of any kind.
- Training or fine-tuning a model.

## Users and main flow
1. User logs in and submits a question.
2. API creates a job (status QUEUED) and returns a job ID immediately.
3. A worker picks the job, sends the question + relevant schema to the LLM.
4. LLM returns SQL → safety guard checks it is a single SELECT.
5. SQL runs under a read-only database role, with a timeout and row limit.
6. On SQL error: send the error back to the LLM and retry (max 2).
7. Result is stored; user polls GET /queries/{id} for status + rows.

## Components
- API (Spring Boot): auth, submit/poll endpoints, validation.
- Job queue: a Postgres table claimed with SELECT ... FOR UPDATE SKIP LOCKED.
- Worker: runs the pipeline (retrieve schema → generate → guard → execute).
- LLM client: Ollama locally (pluggable, so other providers can be swapped in).
- Safety guard: SQL parser (JSqlParser) allowing only SELECT.
- Target database: sample DB (<Pagila or Chinook>) in Postgres.
- Cache (Redis, later): answers to repeated questions.
- Rate limiter (Redis, later): token bucket per user.

## Data model (first draft)
- users(id, email, password_hash, role, created_at)
- app.jobs(id, question, status, sql, result, error, attempts, max_attempts,
  worker_id, locked_until, created_at, started_at, finished_at)
  - status: queued | running | succeeded | failed. Built in sql/04_jobs.sql.
  - Partial indexes: (created_at) WHERE status = 'queued' for the worker;
    (locked_until) WHERE status = 'running' for the janitor.
  - Accessed only by role app_rw (SELECT, INSERT, UPDATE). user_id comes in v2 with auth.

## API (first draft)
- POST /queries        {question} → {jobId}
- GET  /queries/{id}   → {status, sql, rows, error}
- GET  /schema         → tables and columns available

## Safety
- Two layers: SELECT-only guard + read-only DB role.
- statement_timeout and row limit on every generated query.
- The LLM sees the schema, never the data (except error messages on retry).

## How we'll measure success
- Execution accuracy on 30–50 hand-written questions (target: <decide later>).
- p50 / p95 latency for cached vs uncached questions.
- Cost per query (₹0 locally; tokens logged).
- 0 non-SELECT queries executed, ever.

## Open questions
- Which sample DB, and which local model fits my Mac's RAM?
- How to pick "relevant" tables for big schemas (keywords vs embeddings)?
- How long to keep results?

## Milestones
Follow the roadmap stages: crude end-to-end → job queue → API → DB safety →
auth + tests → cache + rate limit → Docker/CI → load test → LLM quality.