# Lab 010 — Configuration Drift and Baseline Acceptance

**Audience:** DBRE/SRE. **Environment:** guarded Chapter 004 PG18 Linux lab.
**Duration:** 90–120 minutes. **Execution evidence:** partial. See the [review evidence](../REVIEW-001-010.md).

[Chapter](../chapters/010-configuration-drift-and-baseline-acceptance.md) · [Lab setup](004-reproducible-postgresql-operations-lab.md) · [Capture SQL](../scripts/010-capture-baseline.sql) · [Comparator](../scripts/010-compare-baseline.py) · [Offline regression tests](../scripts/010-test-compare-baseline.py) · [Diagnostic SQL](../scripts/010-drift-inspection.sql) · [Guarded SQL session](../scripts/008-config-session.sh) · [Lifecycle controller](../scripts/004-operations-lab.sh)

This exercise modifies one reloadable logging setting, one session-only memory setting, and a persisted restart-only proposal that is reverted without activation. It also validates a deliberately invalid startup candidate without touching the live config, then rehearses a clean guarded primary restart. It does not deliberately corrupt a running cluster's startup files or demonstrate a failed live startup.

Use the same non-root Chapter 004 OS account, exact exported PG_LAB_ROOT and a dedicated shell from the repository root. One operator only; no concurrent changes or other supervisor. Keep both standbys running and never promote them. No command in this exercise belongs on production.

## 1. Establish identity and private evidence

Run the controller verification first; it checks marked root, live process/SQL identity, roles of all three instances, system identifiers, expected streaming senders and the republished designated probe. Stop unless it succeeds.

~~~bash
(
  bash postgresql/scripts/004-operations-lab.sh verify || exit 1
  for tool in postgres psql; do
    version=$(env -i PATH="$PATH" HOME="$HOME" LC_ALL=C "$tool" --version) || exit 1
    [[ "$version" =~ PostgreSQL\)\ 18\. ]] || exit 1
    printf '%s\n' "$version"
  done
)
~~~

Check for status 0 before collecting a baseline or introducing drift. The later candidate check starts `postgres` in a clean environment. An extracted binary may work in your login shell yet fail here because a required shared library is missing from the system loader path. Resolve the dependency in the disposable environment and repeat the preflight. A loader error provides no evidence about a proposed setting.

Record actual tool versions and paths (postgres, pg_ctl, psql, Python 3), resource/mount evidence, package/build and initialization evidence from earlier chapters. The guarded session helper uses clean libpq options and checks same-session identity; application captures are tied to the start identity from a path-checked admin session. Do not elevate lab_app's privileges for capture.

Use a fresh evidence directory. Do not reuse or overwrite an existing collection.

~~~bash
(
  umask 077
  mkdir -p evidence && [[ -d evidence && ! -L evidence && -O evidence ]] &&
    mkdir -m 700 evidence/chapter010
) && export EVIDENCE_010="$PWD/evidence/chapter010"
~~~

Define the capture and comparison functions in the dedicated shell. Capture files include separate stderr and exit-status receipts; stdout for CSV contains only CSV. The helper detects prior files via noclobber. Review actual output after each step; stop on nonzero or unusual results except the deliberately expected comparator exit 1 or candidate rejection specifically identified below.

~~~bash
evidence_010_ok() {
  [[ "${EVIDENCE_010:-}" == "$PWD/evidence/chapter010" &&
     -d evidence && ! -L evidence && -O evidence &&
     -d "$EVIDENCE_010" && ! -L "$EVIDENCE_010" && -O "$EVIDENCE_010" &&
     "$(stat -c %a -- "$EVIDENCE_010")" == 700 ]]
}
capture_file_010() (
  umask 077
  set -o noclobber
  evidence_010_ok || exit 125
  local file="$1" rc path; shift
  [[ "$file" =~ ^[A-Za-z0-9_-]+\.(csv|txt|sha256)$ ]] || exit 125
  # Precheck all three names before running the command (single-operator lab).
  for path in "$file" "$file.stderr" "$file.status"; do
    [[ ! -e "$EVIDENCE_010/$path" && ! -L "$EVIDENCE_010/$path" ]] || exit 125
  done
  if "$@" > "$EVIDENCE_010/$file" 2> "$EVIDENCE_010/$file.stderr"; then
    rc=0
  else
    rc=$?
  fi
  printf '%s\n' "$rc" > "$EVIDENCE_010/$file.status" || exit 125
  exit "$rc"
)
capture_010() (
  local role="$1" file="$2" mode="${3:-normal}"
  case "$role:$mode" in
    observer:normal|app:normal)
      capture_file_010 "$file" bash postgresql/scripts/008-config-session.sh "$role" <<'SQL'
\i postgresql/scripts/010-capture-baseline.sql
SQL
      ;;
    app:session-memory)
      capture_file_010 "$file" bash postgresql/scripts/008-config-session.sh app <<'SQL'
SET work_mem='8MB';
\i postgresql/scripts/010-capture-baseline.sql
SQL
      ;;
    *) exit 1 ;;
  esac
)
good_capture_010() {
  evidence_010_ok || return 1
  local file="$1" suffix
  [[ "$file" =~ ^[A-Za-z0-9_-]+\.(csv|txt|sha256)$ ]] || return 1
  for suffix in '' .status .stderr; do
    [[ -f "$EVIDENCE_010/$file$suffix" && ! -L "$EVIDENCE_010/$file$suffix" &&
       -O "$EVIDENCE_010/$file$suffix" &&
       "$(stat -c %a -- "$EVIDENCE_010/$file$suffix")" == 600 ]] || return 1
  done
  [[ "$(cat "$EVIDENCE_010/$file.status")" == 0 && ! -s "$EVIDENCE_010/$file.stderr" ]]
}
compare_010() (
  local role="$1" observed="$2" expected="$3" rc report
  [[ "$role" == observer || "$role" == app ]] || exit 1
  [[ "$expected" == 0 || "$expected" == 1 ]] || exit 1
  good_capture_010 "$observed" || exit 1
  [[ "$observed" == *.csv ]] || exit 1
  [[ -f "$EVIDENCE_010/approved-$role.csv" && ! -L "$EVIDENCE_010/approved-$role.csv" &&
     -O "$EVIDENCE_010/approved-$role.csv" &&
     "$(stat -c %a -- "$EVIDENCE_010/approved-$role.csv")" == 600 ]] || exit 1
  report="compare-${observed%.csv}.txt"
  if capture_file_010 "$report" python3 postgresql/scripts/010-compare-baseline.py \
      "$EVIDENCE_010/approved-$role.csv" "$EVIDENCE_010/$observed"; then
    rc=0
  else
    rc=$?
  fi
  [[ -f "$EVIDENCE_010/$report.status" && ! -L "$EVIDENCE_010/$report.status" &&
     "$(cat "$EVIDENCE_010/$report.status")" == "$expected" &&
     "$rc" == "$expected" && ! -s "$EVIDENCE_010/$report.stderr" ]] || exit 1
  cat "$EVIDENCE_010/$report"
)
wait_010() (
  # Read exactly one Boolean query; every attempt uses a fresh guarded admin session.
  local query result attempt
  query=$(cat) || exit 1
  for attempt in {1..10}; do
    result=$(printf '%s\n' "$query" | bash postgresql/scripts/008-config-session.sh admin) || exit 1
    printf 'attempt=%s observed=%s\n' "$attempt" "$result"
    case "$result" in t) exit 0 ;; f) sleep 1 ;; *) exit 1 ;; esac
  done
  echo "STOP: desired state not observed within ten attempts" >&2
  exit 1
)
~~~

The comparison function returns success only if the actual comparator exit code equals the requested expected code. An expected exit 1 alone is not proof of the intended drift; explicitly review the comparison output for the specific affected name/fields and no unexpected differences. A capture with stderr warnings/errors must be inspected and reconciled; the example does not silently accept it.

## 2. Reconcile before approving the baseline

These are the known Chapter 004 values after complete cleanup from Chapters 008–009; they are not generic production tuning recommendations. Verify both runtime and file intent and check applicable catalog defaults. Use the privileged path only for diagnostic reads.

~~~bash
capture_file_010 preflight.txt bash postgresql/scripts/008-config-session.sh admin <<'SQL'
SELECT 1 / CASE WHEN
  current_setting('config_file')=current_setting('data_directory') || '/postgresql.conf'
  AND current_setting('block_size')='8192'
  AND EXISTS (SELECT FROM pg_catalog.pg_settings WHERE name='shared_buffers'
    AND setting='8192' AND unit='8kB' AND source='configuration file'
    AND sourcefile=current_setting('data_directory') || '/postgresql.conf')
  AND EXISTS (SELECT FROM pg_catalog.pg_settings WHERE name='work_mem' AND setting='4096' AND unit='kB')
  AND EXISTS (SELECT FROM pg_catalog.pg_settings WHERE name='log_min_duration_statement' AND setting='-1')
  AND current_setting('fsync')='on' AND current_setting('full_page_writes')='on'
  AND current_setting('wal_level')='replica' AND current_setting('synchronous_standby_names')=''
  AND current_setting('listen_addresses')='127.0.0.1' AND current_setting('max_connections')='30'
  AND current_setting('synchronous_commit')='on'
  AND NOT EXISTS (SELECT FROM pg_catalog.pg_settings WHERE pending_restart)
  AND NOT EXISTS (SELECT FROM pg_catalog.pg_file_settings WHERE error IS NOT NULL
     OR (name IN ('shared_buffers','log_min_duration_statement')
         AND sourcefile=current_setting('data_directory') || '/postgresql.auto.conf'))
  AND NOT EXISTS (SELECT FROM pg_catalog.pg_hba_file_rules WHERE error IS NOT NULL)
  AND NOT EXISTS (
    SELECT FROM pg_catalog.pg_db_role_setting s
    CROSS JOIN LATERAL pg_catalog.unnest(s.setconfig) AS cfg(item)
    WHERE s.setdatabase IN (0,(SELECT oid FROM pg_catalog.pg_database WHERE datname='ops_lab'))
      AND s.setrole IN (0,(SELECT oid FROM pg_catalog.pg_roles WHERE rolname='lab_observer'),
                         (SELECT oid FROM pg_catalog.pg_roles WHERE rolname='lab_app'))
      AND split_part(cfg.item,'=',1) IN ('work_mem','statement_timeout','synchronous_commit','log_min_duration_statement'))
  AND NOT EXISTS (SELECT FROM public.lab_probe WHERE id IN (9001,9002,9003))
  THEN 1 ELSE 0 END AS preflight_pass;
\i postgresql/scripts/010-drift-inspection.sql
SQL
~~~

Review preflight.txt and ensure the check returned 1, all error/pending counts are zero, and topology is correct. On failure, reconcile the previous exercise rather than resetting unknown settings. Use actual installation, initialization and lifecycle evidence from Chapters 006–009 to decide whether each gate is satisfied.

~~~bash
capture_010 observer candidate-observer.csv &&
capture_010 app candidate-app.csv &&
good_capture_010 candidate-observer.csv &&
good_capture_010 candidate-app.csv
~~~

Read both files. Each has 12 allowlisted rows (including explicitly hidden data_directory for lab_app), not a promise of 12 visible application settings. For the observer review exact visible data_directory and file source, role, endpoint and all normalized values; verify app identity and visible work_mem, durability and other settings against the same lab contract. Do not interchange profiles. Validate file structure without treating self-comparison as approval:

~~~bash
python3 postgresql/scripts/010-compare-baseline.py "$EVIDENCE_010/candidate-observer.csv" "$EVIDENCE_010/candidate-observer.csv" &&
python3 postgresql/scripts/010-compare-baseline.py "$EVIDENCE_010/candidate-app.csv" "$EVIDENCE_010/candidate-app.csv"
~~~

After documenting actual review, reasons, scope and reviewer in acceptance.md, create private approved copies from the reviewed candidates. Do not generate a baseline from an unexplained incident node or overwrite approved copies.

~~~bash
(
  evidence_010_ok &&
    good_capture_010 candidate-observer.csv &&
    good_capture_010 candidate-app.csv || exit 1
  umask 077
  set -o noclobber
  cat "$EVIDENCE_010/candidate-observer.csv" > "$EVIDENCE_010/approved-observer.csv" &&
  cat "$EVIDENCE_010/candidate-app.csv" > "$EVIDENCE_010/approved-app.csv"
) &&
capture_010 observer before.csv && compare_010 observer before.csv 0
~~~

Expected: fresh observer comparison passes, baseline approval retained.

## 3. Reloadable drift and provenance

Introduce only the logging override after repeating its ownership check in the same admin session. ALTER SYSTEM is standalone, not part of a transaction.

~~~bash
capture_file_010 logging-set.txt bash postgresql/scripts/008-config-session.sh admin <<'SQL'
SELECT 1 / CASE WHEN
  EXISTS (SELECT FROM pg_catalog.pg_settings WHERE name='log_min_duration_statement' AND setting='-1')
  AND NOT EXISTS (SELECT FROM pg_catalog.pg_settings WHERE pending_restart)
  AND NOT EXISTS (SELECT FROM pg_catalog.pg_file_settings WHERE error IS NOT NULL OR
    (name='log_min_duration_statement' AND sourcefile=current_setting('data_directory') || '/postgresql.auto.conf'))
  THEN 1 ELSE 0 END AS owned_guard \gset
ALTER SYSTEM SET log_min_duration_statement='1000ms';
SELECT 1 / CASE WHEN pg_reload_conf() THEN 1 ELSE 0 END AS signal_delivered;
SQL
~~~

Signal delivery does not prove activation. Observe normalized state through fresh sessions for up to ten attempts. Use only synthetic work; SQL text can appear in log output.

~~~bash
capture_file_010 logging-wait.txt wait_010 <<'SQL'
SELECT EXISTS (SELECT FROM pg_catalog.pg_settings WHERE name='log_min_duration_statement'
  AND setting='1000' AND unit='ms' AND source='configuration file'
  AND sourcefile=current_setting('data_directory') || '/postgresql.auto.conf' AND NOT pending_restart)
  AND NOT EXISTS (SELECT FROM pg_catalog.pg_file_settings WHERE error IS NOT NULL);
SQL
~~~

Only after the poll passes:

~~~bash
capture_010 observer logging-drift.csv && compare_010 observer logging-drift.csv 1
~~~

Expected: changed value 1000 ms and auto-conf provenance; no unrelated drift. Restore only the exact owned override:

~~~bash
capture_file_010 logging-reset.txt bash postgresql/scripts/008-config-session.sh admin <<'SQL'
SELECT 1 / CASE WHEN
  (SELECT count(*) FROM pg_catalog.pg_file_settings WHERE name='log_min_duration_statement'
    AND setting='1000ms' AND sourcefile=current_setting('data_directory') || '/postgresql.auto.conf')=1
  AND EXISTS (SELECT FROM pg_catalog.pg_settings WHERE name='log_min_duration_statement' AND setting='1000')
  AND NOT EXISTS (SELECT FROM pg_catalog.pg_file_settings WHERE error IS NOT NULL)
  THEN 1 ELSE 0 END AS reset_guard \gset
ALTER SYSTEM RESET log_min_duration_statement;
SELECT 1 / CASE WHEN pg_reload_conf() THEN 1 ELSE 0 END AS signal_delivered;
SQL
~~~

~~~bash
capture_file_010 logging-restored-wait.txt wait_010 <<'SQL'
SELECT EXISTS (SELECT FROM pg_catalog.pg_settings WHERE name='log_min_duration_statement'
  AND setting='-1' AND NOT pending_restart)
  AND NOT EXISTS (SELECT FROM pg_catalog.pg_file_settings WHERE error IS NOT NULL OR
    (name='log_min_duration_statement' AND sourcefile=current_setting('data_directory') || '/postgresql.auto.conf'));
SQL
~~~

~~~bash
capture_010 observer logging-restored.csv && compare_010 observer logging-restored.csv 0
~~~

Expected: original value and source. Stop on unexpected differences.

## 4. Session drift despite unchanged server files

Apply SET work_mem='8MB' to a single fresh guarded app session before capturing in that same session. This is deliberately a session-level change, not PGOPTIONS or a role default. The helper's normal mode clears inherited PGOPTIONS; no hidden client option is passed through.

~~~bash
capture_010 app session-drift.csv session-memory &&
compare_010 app session-drift.csv 1 &&
capture_010 observer observer-unchanged.csv &&
compare_010 observer observer-unchanged.csv 0
~~~

Expected: application work_mem 8192 kB and session provenance; observer unchanged. No config file or role catalog changed. Check the exact difference, then a normal fresh app login:

~~~bash
capture_010 app session-restored.csv && compare_010 app session-restored.csv 0
~~~

Expected: original 4MB work_mem and approved session profile; this demonstrates why an observer cannot certify each workload connection.

## 5. Pending restart without active-value drift

Propose 96MB shared buffers; do not activate it. Verify the original value/source and no existing override or pending restart before issuing the persistent change.

~~~bash
capture_file_010 pending-set.txt bash postgresql/scripts/008-config-session.sh admin <<'SQL'
SELECT 1 / CASE WHEN
  EXISTS (SELECT FROM pg_catalog.pg_settings WHERE name='shared_buffers' AND setting='8192'
    AND context='postmaster' AND sourcefile=current_setting('data_directory') || '/postgresql.conf')
  AND NOT EXISTS (SELECT FROM pg_catalog.pg_settings WHERE pending_restart)
  AND NOT EXISTS (SELECT FROM pg_catalog.pg_file_settings WHERE error IS NOT NULL OR
    (name='shared_buffers' AND sourcefile=current_setting('data_directory') || '/postgresql.auto.conf'))
  THEN 1 ELSE 0 END AS pending_guard \gset
ALTER SYSTEM SET shared_buffers='96MB';
SELECT 1 / CASE WHEN pg_reload_conf() THEN 1 ELSE 0 END AS signal_delivered;
SQL
~~~

~~~bash
capture_file_010 pending-wait.txt wait_010 <<'SQL'
SELECT EXISTS (SELECT FROM pg_catalog.pg_settings WHERE name='shared_buffers'
  AND setting='8192' AND unit='8kB' AND context='postmaster' AND pending_restart)
  AND (SELECT count(*) FROM pg_catalog.pg_file_settings WHERE name='shared_buffers'
    AND setting='96MB' AND sourcefile=current_setting('data_directory') || '/postgresql.auto.conf')=1
  AND NOT EXISTS (SELECT FROM pg_catalog.pg_settings WHERE pending_restart AND name<>'shared_buffers')
  AND NOT EXISTS (SELECT FROM pg_catalog.pg_file_settings WHERE error IS NOT NULL
    AND (name IS DISTINCT FROM 'shared_buffers' OR setting IS DISTINCT FROM '96MB'
      OR sourcefile IS DISTINCT FROM current_setting('data_directory') || '/postgresql.auto.conf'));
SQL
~~~

~~~bash
capture_010 observer pending-restart.csv &&
compare_010 observer pending-restart.csv 1 &&
capture_file_010 pending-diagnostics.txt bash postgresql/scripts/008-config-session.sh admin <<'SQL'
\i postgresql/scripts/010-drift-inspection.sql
SQL
~~~

Expected: 8192 blocks still active, pending_restart true, persisted 96MB, comparator detects pending flag. Review diagnostics and actual logs through controller primary-log. PostgreSQL may mark the intended startup-only proposal unapplied with an error; the filter above isolates only the exact proposed row and does not prove the error is benign. Stop for anything unrelated or unexplained. **Do not restart.**

After confirming ownership, remove only the proposal and reload:

~~~bash
capture_file_010 pending-reset.txt bash postgresql/scripts/008-config-session.sh admin <<'SQL'
SELECT 1 / CASE WHEN
  (SELECT count(*) FROM pg_catalog.pg_file_settings WHERE name='shared_buffers' AND setting='96MB'
    AND sourcefile=current_setting('data_directory') || '/postgresql.auto.conf')=1
  AND EXISTS (SELECT FROM pg_catalog.pg_settings WHERE name='shared_buffers' AND setting='8192' AND pending_restart)
  AND NOT EXISTS (SELECT FROM pg_catalog.pg_settings WHERE pending_restart AND name<>'shared_buffers')
  AND NOT EXISTS (SELECT FROM pg_catalog.pg_file_settings WHERE error IS NOT NULL
    AND (name IS DISTINCT FROM 'shared_buffers' OR setting IS DISTINCT FROM '96MB'
      OR sourcefile IS DISTINCT FROM current_setting('data_directory') || '/postgresql.auto.conf'))
  THEN 1 ELSE 0 END AS reset_guard \gset
ALTER SYSTEM RESET shared_buffers;
SELECT 1 / CASE WHEN pg_reload_conf() THEN 1 ELSE 0 END AS signal_delivered;
SQL
~~~

~~~bash
capture_file_010 pending-restored-wait.txt wait_010 <<'SQL'
SELECT EXISTS (SELECT FROM pg_catalog.pg_settings WHERE name='shared_buffers' AND setting='8192'
  AND sourcefile=current_setting('data_directory') || '/postgresql.conf' AND NOT pending_restart)
  AND NOT EXISTS (SELECT FROM pg_catalog.pg_settings WHERE pending_restart)
  AND NOT EXISTS (SELECT FROM pg_catalog.pg_file_settings WHERE error IS NOT NULL OR
    (name='shared_buffers' AND sourcefile=current_setting('data_directory') || '/postgresql.auto.conf'));
SQL
~~~

~~~bash
capture_010 observer pending-restored.csv && compare_010 observer pending-restored.csv 0 &&
capture_010 app pre-restart-app.csv && compare_010 app pre-restart-app.csv 0
~~~

Expected: no pending flag and baseline matches, without restart. If a flag remains, inspect source, logs and file state; do not assume RESET succeeded.

## 6. Invalid startup candidate and safe lifecycle rehearsal

All drift must be restored first. A malformed startup configuration should be detected before a planned restart, not by appending invalid data to active postgresql.conf. This exercise uses the matching postgres binary's print-and-exit option, -C, which parses candidate startup settings but does not launch a database server. It is not a full startup/resource test.

First recheck the topology, exact active main file and matching executable. The command-line candidate below is intentionally invalid and read-only; it is never written to a file or activated. The verified controller confirms that the PATH postgres binary matches the running process.

~~~bash
capture_file_010 before-restart-topology.txt bash postgresql/scripts/004-operations-lab.sh verify &&
capture_file_010 config-identity.txt bash postgresql/scripts/008-config-session.sh admin <<'SQL'
SELECT 1 / CASE WHEN current_setting('config_file')=current_setting('data_directory') || '/postgresql.conf'
  AND NOT EXISTS (SELECT FROM pg_catalog.pg_settings WHERE pending_restart)
  AND NOT EXISTS (SELECT FROM pg_catalog.pg_file_settings WHERE error IS NOT NULL)
  THEN 1 ELSE 0 END AS config_identity_pass;
SQL
~~~

~~~bash
(
  good_capture_010 config-identity.txt || exit 1
  [[ "$(cat "$EVIDENCE_010/config-identity.txt")" == 1 &&
     "${PG_LAB_ROOT:-}" =~ ^/tmp/postgresql-dbre-lab\.[A-Za-z0-9]+$ &&
     -d "$PG_LAB_ROOT" && ! -L "$PG_LAB_ROOT" && -O "$PG_LAB_ROOT" &&
     "$(realpath -e -- "$PG_LAB_ROOT")" == "$PG_LAB_ROOT" ]] || exit 1
  conf="$PG_LAB_ROOT/primary/postgresql.conf"
  [[ -f "$conf" && ! -L "$conf" && -O "$conf" &&
     "$(realpath -e -- "$conf")" == "$conf" ]] || exit 1
  postgres_bin=$(realpath -e -- "$(command -v postgres)") || exit 1
  [[ "$("$postgres_bin" --version)" =~ PostgreSQL\)\ 18\. ]] || exit 1
  capture_file_010 main-before.sha256 sha256sum -- "$conf" &&
    capture_file_010 valid-candidate.txt env -i PATH="$PATH" HOME="$HOME" LC_ALL=C \
      "$postgres_bin" -D "$PG_LAB_ROOT/primary" -C shared_buffers || exit 1
  if capture_file_010 invalid-candidate.txt env -i PATH="$PATH" HOME="$HOME" LC_ALL=C \
      "$postgres_bin" -D "$PG_LAB_ROOT/primary" -C shared_buffers -c shared_buffers=not-memory; then
    echo "STOP: invalid candidate was not rejected" >&2
    exit 1
  else
    candidate_rc=$?
  fi
  [[ "$candidate_rc" != 125 && -f "$EVIDENCE_010/invalid-candidate.txt.status" &&
     "$(cat "$EVIDENCE_010/invalid-candidate.txt.status")" == "$candidate_rc" ]] &&
    grep -Fq shared_buffers "$EVIDENCE_010/invalid-candidate.txt.stderr" &&
    grep -Fq not-memory "$EVIDENCE_010/invalid-candidate.txt.stderr" || exit 1
  capture_file_010 main-after-candidate.sha256 sha256sum -- "$conf" &&
    cmp -- "$EVIDENCE_010/main-before.sha256" "$EVIDENCE_010/main-after-candidate.sha256"
)
~~~

Review actual valid candidate output, invalid-value error and unchanged main-file hash. A nonzero return due to an unrelated failure is not acceptance. This demonstrates rejected candidate configuration only; it neither modifies the persisted baseline nor proves recovery from an actual failed start.

Close all exercise sessions before the authorized clean restart. Use the existing controller's guarded primary restart action. It checks prospective startup paths, running identities, topology and the probe; stops and starts only the verified primary; and verifies changed start time plus replicated probe reception.

~~~bash
capture_file_010 clean-restart.txt bash postgresql/scripts/004-operations-lab.sh restart-primary &&
capture_file_010 main-after-restart.sha256 sha256sum -- "$PG_LAB_ROOT/primary/postgresql.conf" &&
cmp -- "$EVIDENCE_010/main-before.sha256" "$EVIDENCE_010/main-after-restart.sha256"
~~~

Expected: successful clean restart with unchanged audited main configuration hash, both standbys streaming and new primary start time. If the controller or readiness check fails, preserve status/logs, follow Chapter 009 and do not retry a competing start. This does not prove all include files or auto-conf bytes are identical; the diagnostic and effective snapshots below check the selected relevant layers.

## 7. Final acceptance and cleanup

~~~bash
capture_010 observer final-observer.csv && compare_010 observer final-observer.csv 0 &&
capture_010 app final-app.csv && compare_010 app final-app.csv 0 &&
capture_file_010 final-diagnostics.txt bash postgresql/scripts/008-config-session.sh admin <<'SQL'
SELECT 1 / CASE WHEN
  NOT EXISTS (SELECT FROM pg_catalog.pg_settings WHERE pending_restart)
  AND NOT EXISTS (SELECT FROM pg_catalog.pg_file_settings WHERE error IS NOT NULL OR
    (name IN ('shared_buffers','log_min_duration_statement')
      AND sourcefile=current_setting('data_directory') || '/postgresql.auto.conf'))
  AND NOT EXISTS (SELECT FROM pg_catalog.pg_hba_file_rules WHERE error IS NOT NULL)
  AND NOT EXISTS (
    SELECT FROM pg_catalog.pg_db_role_setting s
    CROSS JOIN LATERAL pg_catalog.unnest(s.setconfig) AS cfg(item)
    WHERE s.setdatabase IN (0,(SELECT oid FROM pg_catalog.pg_database WHERE datname='ops_lab'))
      AND s.setrole IN (0,(SELECT oid FROM pg_catalog.pg_roles WHERE rolname='lab_observer'),
                         (SELECT oid FROM pg_catalog.pg_roles WHERE rolname='lab_app'))
      AND split_part(cfg.item,'=',1) IN ('work_mem','statement_timeout','synchronous_commit','log_min_duration_statement'))
  THEN 1 ELSE 0 END AS final_gate;
\i postgresql/scripts/010-drift-inspection.sql
SQL
~~~

~~~bash
capture_file_010 final-topology.txt bash postgresql/scripts/004-operations-lab.sh verify
~~~

Require final_gate=1 and both comparisons 0, zero unrestricted error/pending counts, unchanged main-file hash, no exercise-created overrides, fresh authenticated app and observer sessions, original roles and expected streaming senders/probe. Record actual build, timestamps, configuration provenance, change references and all earlier acceptance evidence. A matching CSV is not a security audit, backup restore test or proof of performance.

Complete the chapter's Module 02 acceptance table using actual evidence from Chapters 006–010; mark any unexecuted gate pending. Invalid candidate rejection is not an actual failed-start recovery test, and the manual lab does not certify systemd operations. Keep evidence private; sanitize copies before publication. If interrupted, inspect actual state and remove only exact overrides owned by this run after review. Do not use RESET ALL, assume rollback is atomic, or overwrite unrelated configuration. Keep Chapter 004 for Chapter 011 or use its guarded stop/destroy action after reviewing the lab state.

[Return to Chapter 010](../chapters/010-configuration-drift-and-baseline-acceptance.md) · [Course index](../README.md)
