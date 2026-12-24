#!/usr/bin/env bash
# Chapters 008/009 disposable-only SQL wrapper. stdin is a psql script. For an
# interactive exercise, type SQL followed by Ctrl-D; no psql prompt is shown.
set -Eeuo pipefail
role="${1:-}"
if [[ "$role" == help || -z "$role" ]]; then
  echo "Usage: bash 008-config-session.sh admin|app|observer < exercise.sql"
  exit 0
fi
[[ $# == 1 ]] || exit 2
case "$role" in admin) login=lab_admin ;; app) login=lab_app ;; observer) login=lab_observer ;; *) exit 2 ;; esac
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

expected_start=0
if [[ "$role" == app ]]; then
  # lab_app cannot inspect data_directory. Bind the session to the start
  # identity observed on a separately authenticated, path-checked admin
  # connection; application exercises use only owned lab fixtures.
  expected_start=$(bash "$0" admin <<'SQL'
SELECT extract(epoch FROM pg_postmaster_start_time())::text;
SQL
)
  [[ "$expected_start" =~ ^[0-9]+(\.[0-9]+)?$ ]] ||
    { echo "STOP: invalid primary start identity" >&2; exit 1; }
fi
options='-c search_path=pg_catalog'
if [[ "$role" != app ]]; then
  options+=' -c statement_timeout=10s -c lock_timeout=2s'
fi
{
  cat <<'GUARD'
SELECT 1 / CASE WHEN current_database() = 'ops_lab'
  AND current_user = :'expected_role' AND session_user = :'expected_role'
  AND host(inet_server_addr()) = '127.0.0.1' AND inet_server_port() = 55432
  AND NOT pg_is_in_recovery()
  AND current_setting('server_version_num')::int / 10000 = 18
  THEN 1 ELSE 0 END AS target_guard \gset
GUARD
  if [[ "$role" != app ]]; then
    cat <<'GUARD'
SELECT 1 / CASE WHEN current_setting('data_directory') = :'expected_data'
  THEN 1 ELSE 0 END AS data_guard \gset
GUARD
  else
    cat <<'GUARD'
SELECT 1 / CASE WHEN extract(epoch FROM pg_postmaster_start_time())::text = :'expected_start'
  THEN 1 ELSE 0 END AS start_guard \gset
GUARD
  fi
  cat
} | env -i PATH="$PATH" HOME="$HOME" \
  PGPASSFILE="$root/credentials.pgpass" PGCONNECT_TIMEOUT=5 \
  PGAPPNAME=chapter008 PGCLIENTENCODING=UTF8 PGSSLMODE=disable PGGSSENCMODE=disable \
  PGOPTIONS="$options" \
  psql -X -w -qAt -v ON_ERROR_STOP=1 -v VERBOSITY=verbose \
    -v expected_role="$login" -v expected_data="$root/primary" \
    -v expected_start="$expected_start" \
    -h 127.0.0.1 -p 55432 -U "$login" -d ops_lab
