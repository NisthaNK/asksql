import os
import socket
import time

import ollama
import psycopg

from ask import ask
from jobs import claim_job, complete_job, fail_job, requeue_expired, requeue_job

WORKER_ID = f"{socket.gethostname()}-{os.getpid()}"   # e.g. "my-mac-12345": unique per running worker
IDLE_SLEEP = 1                                        # seconds to wait when the queue is empty
BACKOFF_SLEEP = 5                                     # seconds to wait after an infrastructure error

# Problems that are NOT the job's fault: retry the job later (requeue)
INFRA_ERRORS = (psycopg.OperationalError, ConnectionError, ollama.ResponseError)


def log(message: str) -> None:
    print(f"{time.strftime('%H:%M:%S')} [{WORKER_ID}] {message}", flush=True)   # flush = show it immediately


def handle(job: dict) -> None:
    job_id, question, attempts = job["id"], job["question"], job["attempts"]
    log(f"job {job_id}: claimed (attempt {attempts}): {question!r}")

    try:
        answer = ask(question)                        # generate -> guard -> run, with its own self-correcting retries
    except INFRA_ERRORS as e:
        log(f"job {job_id}: infrastructure error, requeueing: {str(e).splitlines()[0]}")
        if not requeue_job(job_id, WORKER_ID, attempts, str(e)):
            log(f"job {job_id}: taken over by another worker; nothing changed")
        time.sleep(BACKOFF_SLEEP)                     # give the DB/Ollama a moment before the next job
        return

    if answer["ok"]:
        saved = complete_job(job_id, WORKER_ID, attempts, answer["sql"], answer["result"])
        outcome = f"succeeded ({len(answer['result']['rows'])} rows)"
    else:
        # No job-level retry: ask() already retried, so trying again would likely fail the same way
        saved = fail_job(job_id, WORKER_ID, attempts, answer["error"], answer["sql"])
        outcome = "failed (AI could not produce working SQL)"

    if saved:
        log(f"job {job_id}: {outcome}")
    else:
        log(f"job {job_id}: taken over by another worker (lease expired); result discarded")


def main() -> None:
    log("worker started")
    waiting = False                                   # so "queue empty" is printed once, not every second
    try:
        while True:
            try:
                rescued = requeue_expired()           # janitor first: rescue jobs from dead workers
                if rescued:
                    log(f"janitor: re-queued or failed {rescued} job(s) with expired leases")

                job = claim_job(WORKER_ID)
                if job is None:
                    if not waiting:
                        log("queue empty, waiting...")
                        waiting = True
                    time.sleep(IDLE_SLEEP)
                    continue

                waiting = False
                handle(job)
            except psycopg.OperationalError as e:     # DB down during janitor/claim/save: don't crash, wait and retry
                log(f"database unreachable: {str(e).splitlines()[0]}; retrying in {BACKOFF_SLEEP}s")
                time.sleep(BACKOFF_SLEEP)
    except KeyboardInterrupt:
        log("stopped (Ctrl+C). A job in progress stays 'running'; the janitor re-queues it after its lease expires.")


if __name__ == "__main__":
    main()
