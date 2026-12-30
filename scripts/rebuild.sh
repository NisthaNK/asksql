#!/usr/bin/env bash
# Rebuilds the whole database from scratch and checks that analyst_ro and app_rw are locked down.
# WARNING: "down -v" deletes the database volume. Everything is recreated from sql/ and data/.

set -euo pipefail                      # stop at the first error, treat unset variables as errors
cd "$(dirname "$0")/.."                # go to the project root, wherever the script is run from

set -a                                 # from now on, every variable we define is exported
source .env                            # read passwords and names from .env
set +a                                 # stop exporting

# Stop BEFORE wiping anything if a password is missing from .env
: "${POSTGRES_PASSWORD:?missing in .env}"
: "${ANALYST_RO_PASSWORD:?missing in .env}"
: "${APP_RW_PASSWORD:?missing in .env}"

# Run a SQL file as the admin user inside the container (the file is piped in, so no mount is needed)
run_admin() {
  docker exec -i -e PGPASSWORD="$POSTGRES_PASSWORD" -e AP="$ANALYST_RO_PASSWORD" -e RWP="$APP_RW_PASSWORD" asksql-db \
    sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1 -v analyst_pw="$AP" -v app_rw_pw="$RWP"' < "$1"
}

# Run the role tests as analyst_ro; -h <own IP> forces a real password login (localhost would skip it).
# rw_conn lets the test file switch to app_rw halfway through.
run_ro() {
  docker exec -i -e PGPASSWORD="$ANALYST_RO_PASSWORD" -e RWP="$APP_RW_PASSWORD" asksql-db \
    sh -c 'psql -h "$(hostname -i)" -U analyst_ro -d "$POSTGRES_DB" -v rw_conn="postgresql://app_rw:$RWP@$(hostname -i)/$POSTGRES_DB"' < "$1" 2>&1
}

echo "== 1/7 Stop and delete the old database =="
docker compose down -v                 # stop the containers AND delete the data volume (a clean slate)

echo "== 2/7 Start a fresh database =="
docker compose up -d --wait            # start in the background; --wait returns only when the health check passes

echo "== 3/7 Create schemas and tables =="
run_admin sql/01_schema.sql

echo "== 4/7 Load the CSV data =="
run_admin sql/02_load.sql

echo "== 5/7 Create the read-only role =="
run_admin sql/03_roles.sql

echo "== 6/7 Create the jobs table and the app_rw role =="
run_admin sql/04_jobs.sql

echo "== 7/7 Safety tests as analyst_ro and app_rw =="
output=$(run_ro sql/tests/roles_test.sql)       # run all tests, keep the output
echo "$output"                                  # show the output
denied=$(echo "$output" | grep -cE 'permission denied|must be owner' || true)   # count the "refused" errors

if [ "$denied" -eq 9 ]; then           # we expect exactly 9 refusals (tests 2-8, 10, 11)
  echo "PASS: all 9 forbidden actions were refused"
else
  echo "FAIL: expected 9 refusals, got $denied"; exit 1
fi
