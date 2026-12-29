from typing import Any

import psycopg
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from ask import ask                      # your Piece 5 function

app = FastAPI(title="AskSQL")            # the API itself; uvicorn runs this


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
        raise HTTPException(status_code=503, detail="Database is not reachable. Is Docker running?")
    except ConnectionError:
        raise HTTPException(status_code=503, detail="Ollama is not reachable. Is the Ollama app running?")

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