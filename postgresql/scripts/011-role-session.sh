#!/usr/bin/env bash
# Chapter 011 disposable-only SQL wrapper. SQL is read from stdin.
# Runtime/deploy require an actual controlling terminal for psql's password prompt.
set -Eeuo pipefail
action="${1:-}"
if [[ "$action" == help || -z "$action" ]]; then
  echo "Usage: bash 011-role-session.sh ops-admin|db-admin|db-observer|runtime|deploy|cleanup < exercise.sql"
  exit 0
fi
[[ $# == 1 ]] || exit 2
case "$action" in
  ops-admin|cleanup) login=lab_admin; db=ops_lab ;;
  db-admin) login=lab_admin; db=c011_db ;;
  db-observer) login=lab_observer; db=c011_db ;;
  runtime) login=c011_runtime; db=c011_db ;;
  deploy) login=c011_deploy; db=c011_db ;;
  *) echo "STOP: unexpected session action" >&2; exit 2 ;;
esac
root="${PG_LAB_ROOT:-}"
[[ "$(id -u)" != 0 && "$root" =~ ^/tmp/postgresql-dbre-lab\.[A-Za-z0-9]+$ &&
   -d "$root" && ! -L "$root" && -O "$root" &&
   "$(realpath -e -- "$root")" == "$root" &&
   "$(stat -c %a -- "$root")" == 700 &&
   -f "$root/LAB_MARKER" && ! -L "$root/LAB_MARKER" && -O "$root/LAB_MARKER" &&
   "$(cat "$root/LAB_MARKER")" == postgresql18-dbre-sre-disposable &&
   -f "$root/credentials.pgpass" && ! -L "$root/credentials.pgpass" &&
   -O "$root/credentials.pgpass" &&
   "$(stat -c %a -- "$root/credentials.pgpass")" == 600 ]] ||
  { echo "STOP: unexpected lab root, marker, credentials or OS user" >&2; exit 1; }
version=$(psql --version)
[[ "$version" =~ \(PostgreSQL\)[[:space:]]18(\.|[[:space:]]|$) ]] ||
  { echo "STOP: use PostgreSQL 18 psql" >&2; exit 1; }

db_oid=0 owner_oid=0 reader_oid=0 writer_oid=0 runtime_oid=0 deploy_oid=0
if [[ "$action" != ops-admin ]]; then
  evidence="$PWD/evidence/chapter011"
  [[ -d evidence && ! -L evidence && -O evidence &&
     -d "$evidence" && ! -L "$evidence" && -O "$evidence" &&
     "$(stat -c %a -- "$evidence")" == 700 ]] ||
    { echo "STOP: unexpected evidence directory" >&2; exit 1; }
  for file in identities.txt identities.txt.status; do
    [[ -f "$evidence/$file" && ! -L "$evidence/$file" && -O "$evidence/$file" &&
       "$(stat -c %a -- "$evidence/$file")" == 600 ]] ||
      { echo "STOP: missing or unsafe identity receipt" >&2; exit 1; }
  done
  [[ "$(cat "$evidence/identities.txt.status")" == 0 ]] || exit 1
  receipt=$(cat "$evidence/identities.txt")
  [[ "$receipt" =~ ^([1-9][0-9]*\|){5}[1-9][0-9]*$ ]] ||
    { echo "STOP: malformed identity receipt" >&2; exit 1; }
  IFS='|' read -r db_oid owner_oid reader_oid writer_oid runtime_oid deploy_oid <<<"$receipt"
fi

expected_start=0
password_option=-w
passfile="$root/credentials.pgpass"
if [[ "$action" == runtime || "$action" == deploy ]]; then
  # These users cannot inspect data_directory. Obtain the start identity using
  # a separate authenticated, path-checked admin connection, then bind the
  # restricted connection to that start identity and the exact OID receipt.
  expected_start=$(bash "$0" ops-admin <<'SQL'
SELECT extract(epoch FROM pg_postmaster_start_time())::text;
SQL
)
  [[ "$expected_start" =~ ^[0-9]+(\.[0-9]+)?$ ]] ||
    { echo "STOP: invalid primary start identity" >&2; exit 1; }
  (: </dev/tty) 2>/dev/null ||
    { echo "STOP: a controlling terminal is required for the password prompt" >&2; exit 1; }
  password_option=-W
  passfile=/dev/null
fi
{
  cat <<'GUARD'
SELECT 1 / CASE WHEN current_database() = :'expected_db'
  AND current_user = :'expected_role' AND session_user = :'expected_role'
  AND host(inet_server_addr()) = '127.0.0.1' AND inet_server_port() = 55432
  AND NOT pg_is_in_recovery()
  AND current_setting('server_version_num')::int / 10000 = 18
  THEN 1 ELSE 0 END AS target_guard \gset
GUARD
  if [[ "$action" == runtime || "$action" == deploy ]]; then
    cat <<'GUARD'
SELECT 1 / CASE WHEN extract(epoch FROM pg_postmaster_start_time())::text = :'expected_start'
  THEN 1 ELSE 0 END AS start_guard \gset
GUARD
  else
    cat <<'GUARD'
SELECT 1 / CASE WHEN current_setting('data_directory') = :'expected_data'
  THEN 1 ELSE 0 END AS data_guard \gset
GUARD
  fi
  if [[ "$action" != ops-admin ]]; then
    cat <<'GUARD'
SELECT 1 / CASE WHEN EXISTS (
  SELECT FROM pg_catalog.pg_database WHERE datname='c011_db'
    AND oid::text=:'receipt_db' AND datdba::text=:'receipt_owner' AND NOT datistemplate)
  AND (SELECT count(*) FROM pg_catalog.pg_roles
    WHERE (rolname,oid::text) IN (('c011_owner',:'receipt_owner'),('c011_reader',:'receipt_reader'),
      ('c011_writer',:'receipt_writer'),('c011_runtime',:'receipt_runtime'),('c011_deploy',:'receipt_deploy')))=5
  THEN 1 ELSE 0 END AS receipt_guard \gset
GUARD
  fi
  cat
} | env -i PATH="$PATH" HOME="$HOME" LC_ALL=C \
  PGPASSFILE="$passfile" PGCONNECT_TIMEOUT=5 PGAPPNAME=chapter011 PGREQUIREAUTH=scram-sha-256 \
  PGCLIENTENCODING=UTF8 PGSSLMODE=disable PGGSSENCMODE=disable \
  PGOPTIONS='-c search_path=pg_catalog -c statement_timeout=10s -c lock_timeout=2s' \
  psql -X "$password_option" -qAt -v ON_ERROR_STOP=1 -v VERBOSITY=verbose \
    -v expected_db="$db" -v expected_role="$login" -v expected_data="$root/primary" \
    -v expected_start="$expected_start" -v receipt_db="$db_oid" -v receipt_owner="$owner_oid" \
    -v receipt_reader="$reader_oid" -v receipt_writer="$writer_oid" \
    -v receipt_runtime="$runtime_oid" -v receipt_deploy="$deploy_oid" \
    -h 127.0.0.1 -p 55432 -U "$login" -d "$db"
