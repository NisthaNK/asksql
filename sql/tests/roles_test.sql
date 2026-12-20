-- Safety tests for analyst_ro. Run them AS analyst_ro (scripts/rebuild.sh does this). Expected: 1 success, then 6 errors.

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
