-- Week 2, Piece 1: the job queue table and the app's own database role (app_rw).
-- Run with: psql -v app_rw_pw="$APP_RW_PASSWORD" -f 04_jobs.sql   (scripts/rebuild.sh does this; the password comes from .env, never written here)

-- ===== 1. The jobs table: one row per question someone asked =====
CREATE TABLE IF NOT EXISTS app.jobs (                                             -- create the table only if it isn't there yet, so a re-run doesn't crash
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,                -- job number 1, 2, 3... picked by Postgres; nobody can type their own; unique
    question      TEXT NOT NULL,                                                  -- the English question the user asked; a job without one makes no sense
    status        TEXT NOT NULL DEFAULT 'queued'                                  -- where the job is in its life; new jobs start as 'queued'
                  CHECK (status IN ('queued', 'running', 'succeeded', 'failed')), -- Postgres refuses any other word, e.g. a typo like 'sucess'
    sql           TEXT,                                                           -- the SQL the AI wrote; empty until the worker gets that far
    result        JSONB,                                                          -- the answer (columns + rows) stored as JSON; empty until it succeeds
    error         TEXT,                                                           -- why it failed, if it failed; empty otherwise
    attempts      INT NOT NULL DEFAULT 0,                                         -- how many times a worker has picked this job up so far
    max_attempts  INT NOT NULL DEFAULT 3,                                         -- give up (status 'failed') once attempts reaches this number
    worker_id     TEXT,                                                           -- which worker is handling it right now, e.g. 'worker-1'; helps debugging
    locked_until  TIMESTAMPTZ,                                                    -- the worker's "lease": it owns the job until this time; after that the janitor may re-queue it
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),                             -- when the job was created; filled in automatically
    started_at    TIMESTAMPTZ,                                                    -- when a worker first picked it up
    finished_at   TIMESTAMPTZ                                                     -- when it ended (succeeded or failed)
);                                                                                -- end of the table definition

-- ===== 2. Partial indexes: small "shortcut lists" that cover only the rows each program searches =====
CREATE INDEX IF NOT EXISTS jobs_queued_idx                                        -- shortcut list for the worker
    ON app.jobs (created_at)                                                      -- sorted by creation time, so "oldest waiting job" is instant
    WHERE status = 'queued';                                                      -- only waiting jobs are in the list; finished jobs take no space here

CREATE INDEX IF NOT EXISTS jobs_running_lease_idx                                 -- shortcut list for the janitor
    ON app.jobs (locked_until)                                                    -- sorted by lease end time, so "leases that already ran out" is instant
    WHERE status = 'running';                                                     -- only jobs a worker is currently handling

-- ===== 3. app_rw: the role the API and worker log in as =====
SELECT format('CREATE ROLE app_rw LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD %L', :'app_rw_pw')   -- build the text of a "create user" command, with the password safely quoted
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_rw')                                       -- only build it if app_rw doesn't exist yet, so re-running doesn't crash
-- next line: psql shortcut \gexec runs the text built above (if nothing was built, it does nothing); psql doesn't allow a comment on the same line
\gexec

ALTER ROLE app_rw PASSWORD :'app_rw_pw';                          -- (re)set the password to the .env value, so a re-run also fixes a changed password

GRANT CONNECT ON DATABASE olist TO app_rw;                        -- 03_roles.sql took CONNECT away from everyone, so give it back to app_rw by name
GRANT USAGE ON SCHEMA app TO app_rw;                              -- USAGE = may "walk into" the app schema and see its tables (does not allow touching rows yet)
REVOKE ALL ON app.jobs FROM PUBLIC;                               -- extra lock: nobody gets anything on app.jobs unless named below (keeps analyst_ro out)
GRANT SELECT, INSERT, UPDATE ON app.jobs TO app_rw;               -- read, add and change jobs; no DELETE, no DROP, and no grant on olist at all
