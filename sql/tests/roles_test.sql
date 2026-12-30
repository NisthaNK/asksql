-- Safety tests for analyst_ro and app_rw. Run AS analyst_ro (scripts/rebuild.sh does this); before test 9 it switches to app_rw.
-- Expected: tests 1 and 9 succeed; the other 9 are refused. Needs -v rw_conn=... (rebuild.sh passes it).

\echo '--- Test 1: read orders'
-- EXPECTED: succeeds and shows a row count (99441 with the full Olist data)
SELECT count(*) FROM olist.orders;

\echo '--- Test 2: INSERT'
-- EXPECTED: ERROR: permission denied for table customers
INSERT INTO olist.customers VALUES ('x', 'x', '00000', 'x', 'SP');

\echo '--- Test 3: DELETE'
-- EXPECTED: ERROR: permission denied for table orders
DELETE FROM olist.orders WHERE order_id = 'does-not-exist';

\echo '--- Test 4: DROP TABLE'
-- EXPECTED: ERROR: must be owner of table orders
DROP TABLE olist.orders;

\echo '--- Test 5: CREATE TEMP TABLE'
-- EXPECTED: ERROR: permission denied to create temporary tables in database "olist"
CREATE TEMP TABLE t (x int);

\echo '--- Test 6: read the app schema'
-- EXPECTED: ERROR: permission denied for schema app
SELECT * FROM app.jobs;

\echo '--- Test 7: CREATE TABLE in public'
-- EXPECTED: ERROR: permission denied for schema public
CREATE TABLE public.t (x int);

\echo '--- Test 8: analyst_ro writes to app.jobs'
-- EXPECTED: ERROR: permission denied for schema app
INSERT INTO app.jobs (question) VALUES ('sneaky');

-- ===== From here on, the tests run AS app_rw (the role the API and worker will use) =====
-- next line: \c switches the login to app_rw; rw_conn is a URI postgresql://app_rw:PASSWORD@HOST/olist (passed in by rebuild.sh); no quotes, they'd be kept literally
\c :rw_conn

\echo '--- Test 9: app_rw adds, changes and reads a job (undone afterwards)'
-- EXPECTED: succeeds: INSERT 0 1, UPDATE 1, one row with status running, then ROLLBACK
BEGIN;                                                                     -- start a transaction so we can undo everything at the end
INSERT INTO app.jobs (question) VALUES ('test question');                  -- INSERT allowed
UPDATE app.jobs SET status = 'running' WHERE question = 'test question';   -- UPDATE allowed
SELECT id, question, status FROM app.jobs WHERE question = 'test question'; -- SELECT allowed
ROLLBACK;                                                                  -- undo: the table is empty again

\echo '--- Test 10: app_rw reads olist'
-- EXPECTED: ERROR: permission denied for schema olist
SELECT count(*) FROM olist.orders;

\echo '--- Test 11: app_rw deletes a job'
-- EXPECTED: ERROR: permission denied for table jobs
DELETE FROM app.jobs WHERE id = -1;
