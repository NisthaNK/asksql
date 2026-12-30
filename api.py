from datetime import datetime
from typing import Annotated, Any

import psycopg
import ollama
from fastapi import FastAPI, HTTPException, Path
from pydantic import BaseModel, Field

from ask import ask                      # your Piece 5 function
from jobs import create_job, get_job     # Week 2: the job queue (as app_rw)

app = FastAPI(title="AskSQL")            # the API itself; uvicorn runs this

BIGINT_MAX = 2**63 - 1                   # biggest value app.jobs.id (BIGINT) can hold


# ORDER FORM: what a request must contain
class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=500)   # reject empty or huge questions


# RECEIPT: what every response looks like
class AskResponse(BaseModel):
    question: str
    ok: bool
    attempts: int
    sql: str | None = None               # may be missing if it failed
    columns: list[str] = []
    rows: list[list[Any]] = []
    truncated: bool = False
    error: str | None = None


@app.get("/health")                      # GET /health → "is the server alive?"
def health():
    return {"status": "ok"}


@app.post("/ask", response_model=AskResponse)   # POST /ask with {"question": "..."}
def ask_endpoint(body: AskRequest):
    # Run the core loop; turn "service is down" problems into a clear 503
    try:
        result = ask(body.question)
    except psycopg.OperationalError:
        raise HTTPException(status_code=503, detail="Database is not reachable. Is Docker running?") from None
    except ConnectionError:
        raise HTTPException(status_code=503, detail="Ollama is not reachable. Is the Ollama app running?") from None
    except ollama.ResponseError as e:                  # Ollama is running but refused, e.g. model not pulled
        raise HTTPException(
            status_code=503,
            detail=f"Ollama error: {e.error}. If the model is missing, try: ollama pull qwen2.5-coder:7b",
        ) from None

    # Success: flatten the inner result dict into the receipt
    if result["ok"]:
        data = result["result"]
        return AskResponse(
            question=result["question"],
            ok=True,
            attempts=result["attempts"],
            sql=result["sql"],
            columns=data["columns"],
            rows=[list(row) for row in data["rows"]],   # tuples → lists for JSON
            truncated=data["truncated"],
        )

    # The AI couldn't produce working SQL: still 200, but ok=false with the reason
    return AskResponse(
        question=result["question"],
        ok=False,
        attempts=result["attempts"],
        sql=result["sql"],
        error=result["error"],
    )


# ===== Week 2: async jobs =====

# RECEIPT for POST /queries: "got it, here's your ticket number"
class JobCreated(BaseModel):
    id: int
    status: str
    created_at: datetime


# STATUS PAGE for GET /queries/{id}; everything after finished_at stays None until the worker fills it
class JobStatus(BaseModel):
    id: int
    status: str
    question: str
    attempts: int
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None
    sql: str | None = None
    columns: list[str] | None = None
    rows: list[list[Any]] | None = None
    truncated: bool | None = None
    error: str | None = None


@app.post("/queries", response_model=JobCreated, status_code=202)   # 202 = accepted, work not done yet
def create_query(body: AskRequest):                                  # same 3–500 char validation as /ask
    try:
        return create_job(body.question)
    except psycopg.OperationalError:
        raise HTTPException(status_code=503, detail="Database is not reachable. Is Docker running?") from None


@app.get("/queries/{job_id}", response_model=JobStatus)
def get_query(job_id: Annotated[int, Path(ge=1, le=BIGINT_MAX)]):   # "abc" or out-of-range ids -> 422
    try:
        job = get_job(job_id)
    except psycopg.OperationalError:
        raise HTTPException(status_code=503, detail="Database is not reachable. Is Docker running?") from None

    if job is None:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")

    result = job.pop("result") or {}     # the worker will store run_query's dict: {"columns", "rows", "truncated"}
    return JobStatus(
        **job,                           # id, status, question, attempts, timestamps, sql, error
        columns=result.get("columns"),
        rows=result.get("rows"),
        truncated=result.get("truncated"),
    )
