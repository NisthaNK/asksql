#!/usr/bin/env bash
# Rebuilds the whole database from scratch and checks that analyst_ro is locked down.
# WARNING: "down -v" deletes the database volume. Everything is recreated from sql/ and data/.

set -euo pipefail                      # stop at the first error, treat unset variables as errors
cd "$(dirname "$0")/.."                # go to the project root, wherever the script is run from

set -a                                 # from now on, every variable we define is exported
source .env                            # read passwords and names from .env
set +a                                 # stop exporting

# Run a SQL file as the admin user inside the container (the file is piped in, so no mount is needed)
run_admin() {
  docker exec -i -e PGPASSWORD="$POSTGRES_PASSWORD" -e AP="$ANALYST_RO_PASSWORD" asksql-db \
    sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1 -v analyst_pw="$AP"' < "$1"
}

# Run a SQL file as analyst_ro; -h <own IP> forces a real password login (localhost would skip it)
run_ro() {
  docker exec -i -e PGPASSWORD="$ANALYST_RO_PASSWORD" asksql-db \
    sh -c 'psql -h "$(hostname -i)" -U analyst_ro -d "$POSTGRES_DB"' < "$1" 2>&1
}

echo "== 1/6 Stop and delete the old database =="
docker compose down -v                 # stop the containers AND delete the data volume (a clean slate)

echo "== 2/6 Start a fresh database =="
docker compose up -d --wait            # start in the background; --wait returns only when the health check passes

echo "== 3/6 Create schemas and tables =="
run_admin sql/01_schema.sql

echo "== 4/6 Load the CSV data =="
run_admin sql/02_load.sql

echo "== 5/6 Create the read-only role =="
run_admin sql/03_roles.sql

echo "== 6/6 Safety tests as analyst_ro =="
output=$(run_ro sql/tests/roles_test.sql)       # run all tests, keep the output
echo "$output"                                  # show the output
denied=$(echo "$output" | grep -cE 'permission denied|must be owner' || true)   # count the "refused" errors

if [ "$denied" -eq 6 ]; then           # we expect exactly 6 refusals (tests 2 to 7)
  echo "PASS: all 6 forbidden actions were refused"
else
  echo "FAIL: expected 6 refusals, got $denied"; exit 1
fi
