-- Run with: psql -v analyst_pw="$ANALYST_RO_PASSWORD" -f 03_roles.sql   (the password comes from .env, never written in this file)

SELECT format('CREATE ROLE analyst_ro LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD %L', :'analyst_pw')   -- build the text of a "create user" command, with the password safely quoted
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'analyst_ro')                                        -- only build it if analyst_ro doesn't exist yet, so re-running doesn't crash
-- next line: psql shortcut \gexec runs the text built above as a command (if nothing was built, it does nothing); psql doesn't allow a comment on the same line
\gexec

ALTER ROLE analyst_ro PASSWORD :'analyst_pw';                  -- (re)set the password to the .env value, so a re-run also fixes a changed password

REVOKE CONNECT ON DATABASE olist FROM PUBLIC;                  -- PUBLIC = every user; by default everyone may connect, so take that away
REVOKE TEMPORARY ON DATABASE olist FROM PUBLIC;                -- by default everyone may create temp tables; take that away too
GRANT CONNECT ON DATABASE olist TO analyst_ro;                 -- give back ONLY the right to connect, and only to analyst_ro (TEMPORARY stays off)

REVOKE CREATE ON SCHEMA public FROM PUBLIC;                    -- make sure nobody can create tables in the default "public" schema
GRANT USAGE ON SCHEMA olist TO analyst_ro;                     -- USAGE = may "walk into" the olist schema and see its tables (does not allow reading rows yet)
GRANT SELECT ON ALL TABLES IN SCHEMA olist TO analyst_ro;      -- SELECT = may read rows from every table that exists in olist right now; nothing else
ALTER DEFAULT PRIVILEGES FOR ROLE asksql_admin IN SCHEMA olist GRANT SELECT ON TABLES TO analyst_ro; -- any table asksql_admin creates in olist LATER automatically gets SELECT for analyst_ro, so no need to re-run this file
REVOKE ALL ON SCHEMA app FROM PUBLIC;                         -- make sure the app schema (jobs, conversations) is closed to everyone not named; analyst_ro gets no grant on it
