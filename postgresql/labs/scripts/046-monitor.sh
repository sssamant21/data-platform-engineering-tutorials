#!/usr/bin/env bash
# Collect telemetry only. Never infer backup or restore success from exit zero.
set -euo pipefail
umask 077
: "${PGHOST:?set one host or absolute Unix socket directory}" "${PGPORT:?set port}"
: "${PGUSER:?set monitoring role}" "${PGDATABASE:?set database}" "${PGPASSFILE:?set private password file}"
[[ $PGPORT =~ ^[1-9][0-9]{0,4}$ && $PGPORT -le 65535 ]] || exit 2
[[ $PGUSER =~ ^[a-zA-Z_][a-zA-Z0-9_-]*$ && $PGDATABASE =~ ^[a-zA-Z_][a-zA-Z0-9_-]*$ ]] || exit 2
[[ $PGPASSFILE == /* && -f $PGPASSFILE && -O $PGPASSFILE && ! -L $PGPASSFILE ]] || exit 2
[[ $(stat -c %a "$PGPASSFILE") =~ ^[46]00$ ]] || exit 2
if [[ $PGHOST == /* ]]; then
    [[ -d $PGHOST && $PGHOST != *,* ]] || exit 2
    tls=(PGSSLMODE=disable)
else
    [[ $PGHOST =~ ^[a-zA-Z0-9][a-zA-Z0-9.-]*$ ]] || exit 2
    : "${PGSSLROOTCERT:?set CA bundle for TCP}"
    [[ $PGSSLROOTCERT == /* && -f $PGSSLROOTCERT && -r $PGSSLROOTCERT ]] || exit 2
    tls=(PGSSLMODE=verify-full "PGSSLROOTCERT=$PGSSLROOTCERT")
fi
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
exec env -i "PATH=$PATH" "HOME=$HOME" LC_ALL=C "PGPASSFILE=$PGPASSFILE" \
    PGCONNECT_TIMEOUT=5 PGAPPNAME=chapter046 PGGSSENCMODE=disable "${tls[@]}" \
    PGOPTIONS='-c default_transaction_read_only=on -c search_path=pg_catalog -c statement_timeout=10s -c lock_timeout=2s' \
    timeout --kill-after=5s 45s psql -X -w -P pager=off -v ON_ERROR_STOP=1 \
    -h "$PGHOST" -p "$PGPORT" -U "$PGUSER" -d "$PGDATABASE" -f "$here/../sql/046-monitor.sql"
