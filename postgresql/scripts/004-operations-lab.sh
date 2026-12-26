#!/usr/bin/env bash
# PostgreSQL 18 disposable loopback-only three-instance lab.
set -Eeuo pipefail
umask 077
action="${1:-help}"
if [[ "$action" == help ]]; then
  printf '%s\n' "Usage: bash 004-operations-lab.sh setup|setup-tcp|verify|start|stop|restart-primary|restart-primary-pgss|restore-primary-pgss|restart-primary-jsonlog|restore-primary-jsonlog|primary-status|primary-log|start-primary|stop-primary-smart|stop-primary-fast|stop-primary-immediate|destroy" \
    "setup-tcp uses loopback TCP only and fast backup checkpoints. Both setup modes print PG_LAB_ROOT; export it before later commands." \
    "destroy requires PG_LAB_CONFIRM_DESTROY=yes." \
    "stop-primary-immediate requires PG_LAB_CONFIRM_IMMEDIATE=yes (disposable crash lab only)." \
    "restart-primary-pgss and restore-primary-pgss require PG_LAB_CONFIRM_PGSS=yes (Chapter 023 only)." \
    "restart-primary-jsonlog and restore-primary-jsonlog require PG_LAB_CONFIRM_JSONLOG=yes (Chapter 024 only)."
  exit 0
fi
case "$action" in setup|setup-tcp|verify|start|stop|restart-primary|restart-primary-pgss|restore-primary-pgss|restart-primary-jsonlog|restore-primary-jsonlog|primary-status|primary-log|start-primary|stop-primary-smart|stop-primary-fast|stop-primary-immediate|destroy) ;; *) echo "Unknown action" >&2; exit 2;; esac
[[ "$(id -u)" != 0 ]] || { echo "Run as an unprivileged lab OS user, not root." >&2; exit 2; }
for cmd in postgres initdb pg_ctl psql pg_basebackup python3 flock realpath stat readlink; do
  command -v "$cmd" >/dev/null || { echo "Missing tool: $cmd" >&2; exit 2; }
done
for cmd in postgres initdb pg_ctl psql pg_basebackup; do
  [[ "$("$cmd" --version)" =~ PostgreSQL\)\ 18\. ]] ||
    { echo "Use PostgreSQL 18 binaries consistently: $cmd" >&2; exit 2; }
done
# A disposable loopback lab must never inherit an external libpq endpoint or
# credential profile. The control script is a child process; its caller is unchanged.
while IFS= read -r var; do
  case "$var" in PG_LAB_ROOT|PG_LAB_CONFIRM_DESTROY|PG_LAB_CONFIRM_IMMEDIATE|PG_LAB_CONFIRM_PGSS|PG_LAB_CONFIRM_JSONLOG) ;; PG*) unset "$var" ;; esac
done < <(compgen -e)
export PGCONNECT_TIMEOUT=5 PGREQUIREAUTH=scram-sha-256 PGSSLMODE=disable PGGSSENCMODE=disable PGAPPNAME=chapter004-control
postgres_bin="$(realpath -e -- "$(command -v postgres)")"
fail() { printf '%s\n' "$*" >&2; return 1; }
port_for() {
  case "$1" in primary) echo 55432 ;; standby1) echo 55433 ;; standby2) echo 55434 ;; *) return 1 ;; esac
}
admin_sql() {
  local port="$1" database="$2"; shift 2
  PGOPTIONS='-c statement_timeout=5s -c lock_timeout=1s' \
    psql -X -w -v ON_ERROR_STOP=1 -h 127.0.0.1 -p "$port" -U lab_admin -d "$database" "$@"
}
sql() {
  local port="$1"; shift
  admin_sql "$port" ops_lab "$@"
}
no_mounts() {
  # Lab roots contain only ASCII letters/digits after the fixed prefix, so
  # escaped whitespace inside a nested mountpoint cannot hide that prefix.
  python3 - "$PG_LAB_ROOT" <<'PY'
import sys
from pathlib import Path
root = sys.argv[1]
for line in Path("/proc/self/mountinfo").read_text().splitlines():
    mountpoint = line.split()[4]
    if mountpoint == root or mountpoint.startswith(root + "/"):
        raise SystemExit("Refusing lab containing a mount point: " + mountpoint)
PY
}
owned_dir() {
  [[ -d "$1" && ! -L "$1" && -O "$1" &&
     "$(realpath -e -- "$1")" == "$1" ]] || fail "Refusing non-owned, non-canonical or symlinked directory: $1"
}
owned_file() {
  [[ -f "$1" && ! -L "$1" && -O "$1" ]] || fail "Refusing missing, non-owned or symlinked file: $1"
}
guard() {
  : "${PG_LAB_ROOT:?Export PG_LAB_ROOT printed by setup}"
  [[ "$PG_LAB_ROOT" =~ ^/tmp/postgresql-dbre-lab\.[A-Za-z0-9]+$ ]] ||
    { fail "Refusing unexpected lab path."; return 1; }
  owned_dir "$PG_LAB_ROOT" || return 1
  [[ "$(stat -c %a -- "$PG_LAB_ROOT")" == 700 ]] ||
    { fail "Lab root must have mode 0700."; return 1; }
  owned_file "$PG_LAB_ROOT/LAB_MARKER" || return 1
  [[ "$(cat "$PG_LAB_ROOT/LAB_MARKER")" == "postgresql18-dbre-sre-disposable" ]] ||
    { fail "Lab marker mismatched."; return 1; }
  no_mounts || return 1
  local lock="$PG_LAB_ROOT/.control.lock"
  if [[ -e "$lock" || -L "$lock" ]]; then owned_file "$lock" || return 1; fi
  exec 9>>"$lock"
  flock -n 9 || { fail "Another lab control action is active."; return 1; }
}
credentials() {
  owned_file "$PG_LAB_ROOT/credentials.pgpass" || return 1
  [[ "$(stat -c %a -- "$PG_LAB_ROOT/credentials.pgpass")" == 600 ]] ||
    { fail "Password file must have mode 0600."; return 1; }
  export PGPASSFILE="$PG_LAB_ROOT/credentials.pgpass"
}
node_dir() {
  local path="$PG_LAB_ROOT/$1"
  owned_dir "$path" || return 1
  if [[ -e "$path/PG_VERSION" || -L "$path/PG_VERSION" ]]; then
    owned_file "$path/PG_VERSION" || return 1
    [[ "$(cat "$path/PG_VERSION")" == 18 ]] || { fail "Unexpected PG_VERSION: $path"; return 1; }
  elif [[ -e "$path/postmaster.pid" || -L "$path/postmaster.pid" ]]; then
    fail "PID file without PG_VERSION: $path"; return 1
  fi
}
live_pid() {
  local node="$1" path="$PG_LAB_ROOT/$1" port pid exe
  local -a fields
  port="$(port_for "$node")" || return 1
  owned_file "$path/postmaster.pid" || return 1
  mapfile -t -n 4 fields < "$path/postmaster.pid"
  pid="${fields[0]:-}"
  [[ "$pid" =~ ^[1-9][0-9]*$ && "${fields[1]:-}" == "$path" &&
     "${fields[3]:-}" == "$port" && -d "/proc/$pid" && -O "/proc/$pid" ]] ||
    { fail "Unresolved or mismatched postmaster PID file: $path"; return 1; }
  exe="$(readlink -e -- "/proc/$pid/exe")" || return 1
  [[ "$(readlink -e -- "/proc/$pid/cwd")" == "$path" && "$exe" == "$postgres_bin" ]] ||
    { fail "PID does not identify the expected local postgres process: $path"; return 1; }
  pg_ctl -D "$path" status >/dev/null 2>&1 ||
    { fail "pg_ctl cannot confirm the expected running node: $path"; return 1; }
}
no_untracked_postgres() {
  # A missing PID file is not sufficient proof that a process is stopped.
  python3 - "$PG_LAB_ROOT/$1" "$postgres_bin" <<'PY'
import os, sys
from pathlib import Path
path, postgres = sys.argv[1:]
for proc in Path("/proc").iterdir():
    if not proc.name.isdigit():
        continue
    try:
        if proc.stat().st_uid != os.getuid():
            continue
        if os.readlink(proc / "cwd") == path:
            exe = os.readlink(proc / "exe")
            if exe == postgres or Path(exe.split(" (deleted)", 1)[0]).name == "postgres":
                raise SystemExit("Untracked postgres process in lab directory; stop and investigate: " + path)
    except (FileNotFoundError, ProcessLookupError):
        continue
    except PermissionError:
        # Another same-user process may restrict /proc access; do not treat
        # an inaccessible executable in a known lab data directory as stopped.
        try:
            if os.readlink(proc / "cwd") == path:
                raise SystemExit("Cannot identify process in lab directory: " + path)
        except (FileNotFoundError, ProcessLookupError, PermissionError):
            continue
PY
}
identity() {
  local node="$1" port expected actual
  port="$(port_for "$node")" || return 1
  expected="$PG_LAB_ROOT/$node|127.0.0.1|$port"
  actual="$(admin_sql "$port" postgres -At -F '|' -c \
    "SELECT current_setting('data_directory'), host(inet_server_addr()), inet_server_port()")" || return 1
  [[ "$actual" == "$expected" ]] || { fail "SQL target identity mismatch for $node."; return 1; }
}
preflight_start_node() {
  local node="$1" path="$PG_LAB_ROOT/$1" port log actual file setting expected
  port="$(port_for "$node")" || return 1
  node_dir "$node" || return 1
  owned_file "$path/PG_VERSION" || return 1
  owned_dir "$PG_LAB_ROOT/logs" || return 1
  owned_dir "$PG_LAB_ROOT/socket" || return 1
  # Inspect effective startup configuration; do not start a redirected instance.
  for file in postgresql.conf pg_hba.conf pg_ident.conf; do owned_file "$path/$file" || return 1; done
  actual="$("$postgres_bin" -D "$path" -C data_directory)" || return 1
  [[ "$actual" == "$path" ]] || { fail "Configured data_directory is not the lab node."; return 1; }
  for setting in config_file hba_file ident_file; do
    case "$setting" in config_file) expected="$path/postgresql.conf" ;; hba_file) expected="$path/pg_hba.conf" ;; ident_file) expected="$path/pg_ident.conf" ;; esac
    actual="$("$postgres_bin" -D "$path" -C "$setting")" || return 1
    [[ "$actual" == "$expected" ]] || { fail "Unexpected $setting for $node."; return 1; }
  done
  actual="$("$postgres_bin" -D "$path" -C port)" || return 1
  [[ "$actual" == "$port" ]] || { fail "Unexpected configured port for $node."; return 1; }
  actual="$("$postgres_bin" -D "$path" -C listen_addresses)" || return 1
  [[ "$actual" == 127.0.0.1 ]] || { fail "Unexpected listen_addresses for $node."; return 1; }
  actual="$("$postgres_bin" -D "$path" -C unix_socket_directories)" || return 1
  expected="$PG_LAB_ROOT/socket"
  if [[ -e "$PG_LAB_ROOT/TCP_ONLY" || -L "$PG_LAB_ROOT/TCP_ONLY" ]]; then
    owned_file "$PG_LAB_ROOT/TCP_ONLY" || return 1
    [[ "$(cat "$PG_LAB_ROOT/TCP_ONLY")" == loopback-only ]] || return 1
    expected=""
  fi
  [[ "$actual" == "$expected" ]] || { fail "Unexpected socket directory for $node."; return 1; }
  log="$PG_LAB_ROOT/logs/$node.log"
  if [[ -e "$log" || -L "$log" ]]; then owned_file "$log" || return 1; fi
}
start_node() {
  local node="$1" path="$PG_LAB_ROOT/$1" log="$PG_LAB_ROOT/logs/$1.log" mode="${2:-normal}"
  local -a startup_options=()
  case "$mode" in
    normal) ;;
    pgss)
      [[ "$node" == primary && "${PG_LAB_CONFIRM_PGSS:-}" == yes ]] || return 1
      startup_options=(-o "-c shared_preload_libraries=pg_stat_statements -c compute_query_id=on -c pg_stat_statements.track=top -c pg_stat_statements.track_utility=off -c pg_stat_statements.track_planning=off -c pg_stat_statements.save=off") ;;
    jsonlog)
      [[ "$node" == primary && "${PG_LAB_CONFIRM_JSONLOG:-}" == yes ]] || return 1
      owned_dir "$path/c024-logs" || return 1
      [[ "$(stat -c %a -- "$path/c024-logs")" == 700 && -z "$(ls -A -- "$path/c024-logs")" ]] ||
        { fail "Chapter 024 requires an empty private log directory."; return 1; }
      startup_options=(-o "-c logging_collector=on -c log_destination=jsonlog -c log_directory=c024-logs -c log_filename=c024.log -c log_rotation_age=0 -c log_rotation_size=0 -c log_file_mode=0600 -c log_min_duration_statement=100ms -c log_min_duration_sample=-1 -c log_transaction_sample_rate=0 -c log_statement=none -c log_duration=off -c log_parameter_max_length=0 -c log_parameter_max_length_on_error=0 -c log_min_error_statement=error -c log_min_messages=warning -c compute_query_id=on -c log_timezone=UTC -c lc_messages=C") ;;
    *) fail "Unknown fixed startup mode."; return 1 ;;
  esac
  preflight_start_node "$node" || return 1
  if [[ -e "$path/postmaster.pid" || -L "$path/postmaster.pid" ]]; then
    [[ "$mode" == normal ]] || { fail "Temporary startup requires stopped primary."; return 1; }
    live_pid "$node" || return 1
  else
    no_untracked_postgres "$node" || return 1
    # Close the lock FD for the newly launched postmaster.
    pg_ctl -D "$path" -p "$postgres_bin" -l "$log" -w -t 30 "${startup_options[@]}" start 9>&- || return 1
    live_pid "$node" || return 1
  fi
  identity "$node"
}
restart_primary() {
  local path="$PG_LAB_ROOT/primary" before after mode="${1:-normal}" configured_preload configured_query_id
  case "$mode" in normal|pgss|restore-pgss|jsonlog|restore-jsonlog) ;; *) return 1 ;; esac
  if [[ "$mode" == pgss || "$mode" == restore-pgss ]]; then
    [[ "${PG_LAB_CONFIRM_PGSS:-}" == yes ]] || { fail "Explicit Chapter 023 confirmation required."; return 1; }
  fi
  if [[ "$mode" == jsonlog || "$mode" == restore-jsonlog ]]; then
    [[ "${PG_LAB_CONFIRM_JSONLOG:-}" == yes ]] || { fail "Explicit Chapter 024 confirmation required."; return 1; }
  fi
  # The caller holds the same root lock as setup/start/stop/destroy. No
  # unmanaged pg_ctl restart or automatic takeover of a stale PID file.
  node_dir primary || return 1
  live_pid primary || return 1
  identity primary || return 1
  [[ "$(sql 55432 -Atc 'SELECT pg_is_in_recovery()')" == f ]] ||
    { fail "Expected a running primary before restart."; return 1; }
  # Validate startup-path configuration before any shutdown, including
  # reading the candidate shared_buffers. This is not a memory-budget test.
  preflight_start_node primary || return 1
  "$postgres_bin" -D "$path" -C shared_buffers || return 1
  if [[ "$mode" == pgss || "$mode" == restore-pgss ]]; then
    # Never overwrite a configured preload list or unload an unrelated instance.
    configured_preload="$("$postgres_bin" -D "$path" -C shared_preload_libraries)" || return 1
    configured_query_id="$("$postgres_bin" -D "$path" -C compute_query_id)" || return 1
    [[ "$configured_preload" == "" && "$configured_query_id" == auto ]] ||
      { fail "Chapter 023 requires empty configured preload and auto query ID baseline."; return 1; }
    if [[ "$mode" == pgss ]]; then
      [[ "$(sql 55432 -Atc "SELECT current_setting('shared_preload_libraries')='' AND current_setting('compute_query_id')='auto' AND EXISTS (SELECT 1 FROM pg_available_extensions WHERE name='pg_stat_statements')")" == t ]] ||
        { fail "Original runtime or matching extension package not established."; return 1; }
    else
      [[ "$(sql 55432 -Atc "SELECT current_setting('shared_preload_libraries')='pg_stat_statements' AND current_setting('compute_query_id')='on' AND current_setting('pg_stat_statements.save',true)='off'")" == t ]] ||
        { fail "Expected Chapter 023 temporary runtime."; return 1; }
    fi
    [[ "$(sql 55432 -Atc "SELECT NOT EXISTS (SELECT 1 FROM pg_database WHERE datname='c023_queries') AND NOT EXISTS (SELECT 1 FROM pg_stat_activity WHERE backend_type='client backend' AND pid<>pg_backend_pid())")" == t ]] ||
      { fail "Close all lab clients and require c023_queries absent before lifecycle change."; return 1; }
  fi
  if [[ "$mode" == jsonlog || "$mode" == restore-jsonlog ]]; then
    # The named experiment must not replace an existing collector or preload.
    configured_preload="$("$postgres_bin" -D "$path" -C shared_preload_libraries)" || return 1
    [[ "$("$postgres_bin" -D "$path" -C logging_collector)" == off &&
       "$("$postgres_bin" -D "$path" -C log_destination)" == stderr &&
       "$("$postgres_bin" -D "$path" -C compute_query_id)" == auto &&
       -z "$configured_preload" ]] ||
      { fail "Expected original configured logging and query-ID baseline."; return 1; }
    [[ "$(sql 55432 -Atc "SELECT NOT EXISTS (SELECT 1 FROM pg_stat_activity WHERE backend_type='client backend' AND pid<>pg_backend_pid())")" == t ]] ||
      { fail "Close other lab clients before the logging restart."; return 1; }
    if [[ "$mode" == jsonlog ]]; then
      [[ "$(sql 55432 -Atc "SELECT current_setting('logging_collector')='off' AND current_setting('log_destination')='stderr' AND current_setting('compute_query_id')='auto' AND current_setting('shared_preload_libraries')=''")" == t ]] || return 1
      [[ ! -e "$path/c024-logs" && ! -L "$path/c024-logs" ]] ||
        { fail "Existing Chapter 024 log directory; preserve it and use a fresh disposable lab."; return 1; }
    else
      [[ "$(sql 55432 -Atc "SELECT current_setting('logging_collector')='on' AND current_setting('log_destination')='jsonlog' AND current_setting('log_directory')='c024-logs' AND current_setting('log_filename')='c024.log' AND current_setting('compute_query_id')='on' AND current_setting('shared_preload_libraries')='' AND pg_current_logfile('jsonlog')='c024-logs/c024.json'")" == t ]] || return 1
      owned_dir "$path/c024-logs" || return 1
      [[ "$(stat -c %a -- "$path/c024-logs")" == 700 ]] || return 1
    fi
  fi
  verify || return 1
  if [[ "$mode" == jsonlog ]]; then mkdir -m 700 -- "$path/c024-logs" || return 1; fi
  before="$(sql 55432 -Atc 'SELECT pg_postmaster_start_time()')" || return 1
  live_pid primary || return 1
  identity primary || return 1
  pg_ctl -D "$path" -m fast -w -t 30 stop || return 1
  [[ ! -e "$path/postmaster.pid" && ! -L "$path/postmaster.pid" ]] ||
    { fail "Unresolved PID file after stopping primary."; return 1; }
  no_untracked_postgres primary || return 1
  if [[ "$mode" == pgss || "$mode" == jsonlog ]]; then start_node primary "$mode" || return 1; else start_node primary || return 1; fi
  after="$(sql 55432 -Atc 'SELECT pg_postmaster_start_time()')" || return 1
  [[ -n "$before" && -n "$after" && "$after" != "$before" ]] ||
    { fail "Primary start time did not change."; return 1; }
  verify || return 1
  if [[ "$mode" == pgss ]]; then
    [[ "$(sql 55432 -Atc "SELECT current_setting('shared_preload_libraries')='pg_stat_statements' AND current_setting('compute_query_id')='on' AND current_setting('pg_stat_statements.track',true)='top' AND current_setting('pg_stat_statements.track_utility',true)='off' AND current_setting('pg_stat_statements.track_planning',true)='off' AND current_setting('pg_stat_statements.save',true)='off'")" == t ]] || return 1
  elif [[ "$mode" == restore-pgss ]]; then
    [[ "$(sql 55432 -Atc "SELECT current_setting('shared_preload_libraries')='' AND current_setting('compute_query_id')='auto'")" == t ]] || return 1
  fi
  if [[ "$mode" == jsonlog ]]; then
    [[ "$(sql 55432 -Atc "SELECT current_setting('logging_collector')='on' AND current_setting('log_destination')='jsonlog' AND current_setting('log_directory')='c024-logs' AND current_setting('log_filename')='c024.log' AND current_setting('compute_query_id')='on' AND current_setting('shared_preload_libraries')='' AND pg_current_logfile('jsonlog')='c024-logs/c024.json'")" == t ]] || return 1
  elif [[ "$mode" == restore-jsonlog ]]; then
    [[ "$(sql 55432 -Atc "SELECT current_setting('logging_collector')='off' AND current_setting('log_destination')='stderr' AND current_setting('compute_query_id')='auto' AND current_setting('shared_preload_libraries')=''")" == t ]] || return 1
  fi
  printf 'Primary restart verified: before=%s after=%s\n' "$before" "$after"
}
primary_status() {
  local path="$PG_LAB_ROOT/primary"
  node_dir primary || return 1
  owned_file "$path/PG_VERSION" || return 1
  if [[ -e "$path/postmaster.pid" || -L "$path/postmaster.pid" ]]; then
    # Smart shutdown may reject SQL connections while its process is alive.
    # This is process status, not authenticated readiness.
    live_pid primary || return 1
    printf 'RUNNING: verified local primary process (readiness not established)\n'
    pg_ctl -D "$path" status || return 1
  else
    no_untracked_postgres primary || return 1
    printf 'STOPPED: no PID entry or tracked PostgreSQL process for this lab path\n'
    [[ "$(pg_controldata --version)" =~ PostgreSQL\)\ 18\. ]] ||
      { fail "Use PostgreSQL 18 pg_controldata."; return 1; }
    LC_ALL=C pg_controldata "$path" || return 1
  fi
}
primary_log() {
  owned_dir "$PG_LAB_ROOT/logs" || return 1
  owned_file "$PG_LAB_ROOT/logs/primary.log" || return 1
  tail -n 100 -- "$PG_LAB_ROOT/logs/primary.log"
}
stop_primary() {
  local mode="$1" path="$PG_LAB_ROOT/primary" wait_seconds=30
  case "$mode" in
    smart) wait_seconds=5 ;;
    fast) ;;
    immediate)
      [[ "${PG_LAB_CONFIRM_IMMEDIATE:-}" == yes ]] ||
        { fail "Set PG_LAB_CONFIRM_IMMEDIATE=yes only for the disposable crash experiment."; return 1; } ;;
    *) fail "Unexpected shutdown mode."; return 1 ;;
  esac
  node_dir primary || return 1
  owned_file "$path/PG_VERSION" || return 1
  live_pid primary || return 1
  identity primary || return 1
  [[ "$(sql 55432 -Atc 'SELECT pg_is_in_recovery()')" == f ]] ||
    { fail "Expected a writable lab primary before shutdown."; return 1; }
  live_pid primary || return 1
  printf 'Requesting %s shutdown of the verified primary; caller wait=%ss\n' "$mode" "$wait_seconds"
  if ! pg_ctl -D "$path" -m "$mode" -w -t "$wait_seconds" stop; then
    fail "Stop did not report completion. The shutdown request may still be active; inspect primary-status and logs."
    return 1
  fi
  [[ ! -e "$path/postmaster.pid" && ! -L "$path/postmaster.pid" ]] ||
    { fail "Unresolved PID entry after stop."; return 1; }
  no_untracked_postgres primary || return 1
  printf 'Primary shutdown completed: %s\n' "$mode"
}
start_primary() {
  local path="$PG_LAB_ROOT/primary"
  node_dir primary || return 1
  owned_file "$path/PG_VERSION" || return 1
  [[ ! -e "$path/postmaster.pid" && ! -L "$path/postmaster.pid" ]] ||
    { fail "Primary PID entry exists; inspect status, do not start again."; return 1; }
  no_untracked_postgres primary || return 1
  # Do not start/rebuild/promote standbys as part of this experiment.
  local node port
  for node in standby1 standby2; do
    node_dir "$node" || return 1
    live_pid "$node" || return 1
    identity "$node" || return 1
    port="$(port_for "$node")" || return 1
    [[ "$(sql "$port" -Atc 'SELECT pg_is_in_recovery()')" == t ]] ||
      { fail "Expected recovering standby: $node"; return 1; }
  done
  start_node primary || return 1
  verify || return 1
}
stop_nodes() {
  local node path
  # Preflight all known nodes before stopping any; allow an incomplete setup
  # directory with no PID, but never stop an unverified process.
  for node in standby2 standby1 primary; do
    path="$PG_LAB_ROOT/$node"
    if [[ -e "$path" || -L "$path" ]]; then
      node_dir "$node" || return 1
      if [[ -e "$path/postmaster.pid" || -L "$path/postmaster.pid" ]]; then
        live_pid "$node" || return 1
      else
        no_untracked_postgres "$node" || return 1
      fi
    fi
  done
  for node in standby2 standby1 primary; do
    path="$PG_LAB_ROOT/$node"
    if [[ -e "$path/postmaster.pid" || -L "$path/postmaster.pid" ]]; then
      live_pid "$node" || return 1
      pg_ctl -D "$path" -m fast -w -t 30 stop || return 1
      [[ ! -e "$path/postmaster.pid" && ! -L "$path/postmaster.pid" ]] ||
        { fail "Unresolved PID file after stop: $path"; return 1; }
    fi
    if [[ -d "$path" ]]; then no_untracked_postgres "$node" || return 1; fi
  done
}
verify() {
  local node port system_id standby_id token count attempt ready senders
  for node in primary standby1 standby2; do
    node_dir "$node" || return 1
    live_pid "$node" || return 1
    identity "$node" || return 1
  done
  [[ "$(sql 55432 -Atc 'SELECT pg_is_in_recovery()')" == f ]] ||
    { fail "Expected primary at 55432."; return 1; }
  system_id="$(sql 55432 -Atc 'SELECT system_identifier FROM pg_control_system()')" || return 1
  [[ "$system_id" =~ ^[0-9]+$ ]] || { fail "Missing primary system identifier."; return 1; }
  for port in 55433 55434; do
    [[ "$(sql "$port" -Atc 'SELECT pg_is_in_recovery()')" == t ]] ||
      { fail "Expected standby at $port."; return 1; }
    standby_id="$(sql "$port" -Atc 'SELECT system_identifier FROM pg_control_system()')" || return 1
    [[ "$standby_id" == "$system_id" ]] || { fail "Standby system identifier mismatch."; return 1; }
  done
  token="$(python3 -c 'import secrets; print(secrets.token_hex(16))')" || return 1
  sql 55432 -v probe_token="$token" <<'SQL' || return 1
INSERT INTO public.lab_probe(id, payload) VALUES (1, :'probe_token')
ON CONFLICT(id) DO UPDATE SET payload = EXCLUDED.payload;
SQL
  ready=0
  for attempt in {1..30}; do
    senders="$(sql 55432 -Atc "SELECT count(*)=2
      AND count(*) FILTER (WHERE state='streaming' AND sync_state='async' AND application_name='standby1')=1
      AND count(*) FILTER (WHERE state='streaming' AND sync_state='async' AND application_name='standby2')=1
      FROM pg_stat_replication")" || return 1
    if [[ "$senders" == t ]]; then
      ready=1
      for port in 55433 55434; do
        count="$(sql "$port" -At -v probe_token="$token" <<'SQL'
SELECT count(*) FROM public.lab_probe WHERE id=1 AND payload=:'probe_token';
SQL
)" || return 1
        [[ "$count" == 1 ]] || ready=0
      done
      [[ "$ready" == 1 ]] && break
    fi
    sleep 1
  done
  [[ "$ready" == 1 ]] || { fail "Replication verification exceeded 30 polling attempts."; return 1; }
  sql 55432 -c "SELECT application_name, state, sync_state FROM pg_stat_replication ORDER BY application_name;" || return 1
  printf '%s\n' "PASS: primary, two recovering standbys, two streaming senders and replicated probe."
}
if [[ "$action" == setup || "$action" == setup-tcp ]]; then
  [[ -z "${PG_LAB_ROOT:-}" ]] ||
    { echo "Unset PG_LAB_ROOT to create a fresh lab. Existing labs are not overwritten." >&2; exit 2; }
  python3 - <<'PY'
import socket
for port in (55432, 55433, 55434):
    with socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1", port))
        except OSError as exc:
            raise SystemExit(f"Port {port} unavailable: {exc}")
PY
  PG_LAB_ROOT="$(mktemp -d /tmp/postgresql-dbre-lab.XXXXXXXX)"
  export PG_LAB_ROOT
  printf '%s\n' "postgresql18-dbre-sre-disposable" > "$PG_LAB_ROOT/LAB_MARKER"
  mkdir "$PG_LAB_ROOT/logs" "$PG_LAB_ROOT/socket"
  printf 'export PG_LAB_ROOT=%s\n' "$PG_LAB_ROOT"
  guard
  trap 'printf "Setup incomplete. Keep logs; export PG_LAB_ROOT=%s before stop/destroy.\n" "$PG_LAB_ROOT" >&2' ERR
  python3 - "$PG_LAB_ROOT" <<'PY'
from pathlib import Path
import secrets, sys
root = Path(sys.argv[1])
passwords = {role: secrets.token_hex(24) for role in
             ("lab_admin", "lab_repl", "lab_observer", "lab_app")}
(root/"initdb-password").write_text(passwords["lab_admin"]+"\n")
entries = []
for port in (55432,55433,55434):
    for role in ("lab_admin","lab_observer","lab_app"):
        entries.append(f"127.0.0.1:{port}:*:{role}:{passwords[role]}")
entries.append(f"127.0.0.1:55432:replication:lab_repl:{passwords['lab_repl']}")
(root/"credentials.pgpass").write_text("\n".join(entries)+"\n")
sql = [
 "SET password_encryption = 'scram-sha-256';",
 f"CREATE ROLE lab_repl LOGIN REPLICATION PASSWORD '{passwords['lab_repl']}';",
 f"CREATE ROLE lab_observer LOGIN PASSWORD '{passwords['lab_observer']}';",
 "GRANT pg_monitor TO lab_observer;",
 f"CREATE ROLE lab_app LOGIN PASSWORD '{passwords['lab_app']}';",
 "CREATE DATABASE ops_lab OWNER lab_app;",
 "\\connect ops_lab",
 "CREATE TABLE public.lab_probe(id integer PRIMARY KEY, payload text NOT NULL);",
 "GRANT SELECT, INSERT, UPDATE ON public.lab_probe TO lab_app;",
]
(root/"bootstrap.sql").write_text("\n".join(sql)+"\n")
for name in ("initdb-password","credentials.pgpass","bootstrap.sql"):
    (root/name).chmod(0o600)
PY
  socket_dir="$PG_LAB_ROOT/socket"
  backup_checkpoint=spread
  if [[ "$action" == setup-tcp ]]; then
    printf '%s\n' loopback-only > "$PG_LAB_ROOT/TCP_ONLY"
    socket_dir=""
    backup_checkpoint=fast
  fi
  initdb -D "$PG_LAB_ROOT/primary" -U lab_admin \
    --pwfile="$PG_LAB_ROOT/initdb-password" \
    --auth-local=scram-sha-256 --auth-host=scram-sha-256 \
    --encoding=UTF8 --locale=C --data-checksums
  cat >> "$PG_LAB_ROOT/primary/postgresql.conf" <<CFG
listen_addresses = '127.0.0.1'
port = 55432
unix_socket_directories = '$socket_dir'
shared_buffers = '64MB'
max_connections = 30
wal_level = replica
max_wal_senders = 6
max_replication_slots = 0
wal_keep_size = '128MB'
hot_standby = on
ssl = off
fsync = on
full_page_writes = on
synchronous_commit = on
synchronous_standby_names = ''
log_line_prefix = '%m [%p] %a %u@%d '
CFG
  cat > "$PG_LAB_ROOT/primary/pg_hba.conf" <<'HBA'
local all all scram-sha-256
host all all 127.0.0.1/32 scram-sha-256
host replication lab_repl 127.0.0.1/32 scram-sha-256
HBA
  credentials
  start_node primary
  PGOPTIONS='-c statement_timeout=30s -c lock_timeout=5s' psql -X -w -v ON_ERROR_STOP=1 -h 127.0.0.1 -p 55432 -U lab_admin -d postgres \
    -f "$PG_LAB_ROOT/bootstrap.sql"
  rm -- "$PG_LAB_ROOT/initdb-password" "$PG_LAB_ROOT/bootstrap.sql"
  for spec in standby1:55433 standby2:55434; do
    node="${spec%:*}"
    port="${spec#*:}"
    pg_basebackup -d "host=127.0.0.1 port=55432 user=lab_repl passfile=$PGPASSFILE application_name=$node sslmode=disable" \
      -D "$PG_LAB_ROOT/$node" -R -X stream --no-slot -w --checkpoint="$backup_checkpoint"
    printf '\nport = %s\n' "$port" >> "$PG_LAB_ROOT/$node/postgresql.conf"
    start_node "$node"
  done
  printf 'export PG_LAB_ROOT=%s\n' "$PG_LAB_ROOT"
  verify
  trap - ERR
  exit 0
fi
guard
case "$action" in
  verify) credentials; verify ;;
  start) credentials; for node in primary standby1 standby2; do start_node "$node"; done; verify ;;
  restart-primary) credentials; restart_primary ;;
  restart-primary-pgss) credentials; restart_primary pgss ;;
  restore-primary-pgss) credentials; restart_primary restore-pgss ;;
  restart-primary-jsonlog) credentials; restart_primary jsonlog ;;
  restore-primary-jsonlog) credentials; restart_primary restore-jsonlog ;;
  primary-status) primary_status ;;
  primary-log) primary_log ;;
  start-primary) credentials; start_primary ;;
  stop-primary-smart) credentials; stop_primary smart ;;
  stop-primary-fast) credentials; stop_primary fast ;;
  stop-primary-immediate) credentials; stop_primary immediate ;;
  stop) stop_nodes ;;
  destroy)
    [[ "${PG_LAB_CONFIRM_DESTROY:-}" == yes ]] ||
      { echo "Set PG_LAB_CONFIRM_DESTROY=yes to delete this disposable lab." >&2; exit 2; }
    stop_nodes
    no_mounts
    # Refuse crossing filesystems even if a mount appears after the preflight.
    # A private, single-operator lab is required; this is not a hostile-race sandbox.
    rm -rf --one-file-system -- "$PG_LAB_ROOT"
    [[ ! -e "$PG_LAB_ROOT" ]] || { fail "Lab root still exists; investigate without forcing deletion."; exit 1; }
    echo "Disposable lab removed."
    ;;
esac
