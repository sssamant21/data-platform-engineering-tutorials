# Lab 007 — Initialization, Checksums, Locale and Encoding

[Chapter 007](../chapters/007-initialization-checksums-locale-and-encoding.md) · [Inventory SQL](../scripts/007-initialization-inventory.sql)

## Objective and boundaries

Initialize a fresh **offline** PostgreSQL 18 cluster, check its checksums and compare database text settings on the separate Chapter 004 primary.

Required: Linux, Bash/Python 3, coreutils and matching-major initdb, pg_controldata, pg_checksums and psql; a non-root OS account; the running Chapter 004 lab and its administrative login. Use a dedicated disposable lab shell from the repository root. Execute one block at a time, stop on a nonzero exit or unexpected output, and do not run concurrent lab operators or service actions. Do not run any of these actions against production. Never start the offline cluster; do not scan the running Chapter 004 data directory, alter libraries, change checksum policy or corrupt files.

## 1. Record prerequisites

~~~bash
id
locale -a
for tool in initdb pg_controldata pg_checksums psql; do
  command -v "$tool" || break
  "$tool" --version || break
done
~~~

Expected: non-root, PostgreSQL 18 tools (record exact versions and paths), OS locale inventory. ICU/builtin locale choices are not fully represented by locale -a.

Create a new private evidence directory. If it already exists, preserve it and move to a fresh review checkout rather than overwriting earlier evidence.

~~~bash
(
  umask 077
  mkdir -p evidence && [[ -d evidence && ! -L evidence && -O evidence ]] &&
    mkdir -m 700 evidence/chapter007
)
~~~

Retain nonsecret command outputs in evidence/chapter007. Do not store or publish passwords, raw credentials or the lab data directory.

## 2. Create the isolated initialization target

Use the following functions and steps in the same dedicated shell. The root is new and must never be reassigned to an existing cluster.

~~~bash
pg18_tools_ok() {
  [[ "$(id -u)" != 0 ]] || return 1
  local tool version
  for tool in initdb pg_controldata pg_checksums psql; do
    version=$("$tool" --version) || return 1
    [[ "$version" =~ \(PostgreSQL\)[[:space:]]18(\.|[[:space:]]|$) ]] || return 1
  done
}

evidence_ok() {
  [[ -d evidence && ! -L evidence && -O evidence &&
     -d evidence/chapter007 && ! -L evidence/chapter007 &&
     -O evidence/chapter007 && "$(stat -c %a -- evidence/chapter007)" == 700 ]]
}

offline_root_ok() {
  local root="${PG_INIT_LAB_ROOT:-}"
  [[ "$root" =~ ^/tmp/postgresql-init-lab\.[A-Za-z0-9]+$ &&
     -d "$root" && ! -L "$root" && -O "$root" &&
     "$(realpath -e -- "$root")" == "$root" &&
     "$(stat -c %a -- "$root")" == 700 &&
     -f "$root/LAB_MARKER" && ! -L "$root/LAB_MARKER" &&
     -O "$root/LAB_MARKER" &&
     "$(cat "$root/LAB_MARKER")" == chapter007-offline-disposable ]]
}

if pg18_tools_ok && evidence_ok && [[ -z "${PG_INIT_LAB_ROOT:-}" ]]; then
  umask 077
  PG_INIT_LAB_ROOT=$(mktemp -d /tmp/postgresql-init-lab.XXXXXXXX) &&
    export PG_INIT_LAB_ROOT &&
    printf '%s\n' chapter007-offline-disposable > "$PG_INIT_LAB_ROOT/LAB_MARKER" &&
    printf 'Offline lab root: %s\n' "$PG_INIT_LAB_ROOT"
else
  echo "STOP: invalid tools, evidence directory or existing offline root" >&2
  false
fi
~~~

Review the printed directory, then initialize only if it is still fresh. Choose a lab-only password at the prompts. It is not used further because this cluster is never started.

~~~bash
(
  pg18_tools_ok && evidence_ok && offline_root_ok &&
    [[ ! -e "$PG_INIT_LAB_ROOT/data" && ! -L "$PG_INIT_LAB_ROOT/data" ]] ||
    { echo "STOP: initialization target is not fresh and verified" >&2; exit 1; }
  set -o noclobber
  # stdout is retained; the interactive password prompt stays on the terminal.
  initdb -D "$PG_INIT_LAB_ROOT/data" \
    -U init_lab_admin --pwprompt \
    --auth-local=scram-sha-256 --auth-host=scram-sha-256 \
    --encoding=UTF8 --locale-provider=libc --locale=C \
    --data-checksums > evidence/chapter007/initdb.txt
)
~~~

Expected: successful UTF8/libc/C initialization with checksums enabled. Review initdb.txt. If initdb fails, preserve the root and evidence for investigation; never reinitialize over existing data. No listener, standby attachment or start is needed.

## 3. Verify checksums offline

The guard below checks the marked private root, data directory, actual WAL location, major, absence of PID entries (including dangling symlinks), local mount boundaries and clean control-file state. A missing PID file alone is not sufficient. Use it only for this never-started cluster.

~~~bash
offline_data_ok() {
  offline_root_ok && pg18_tools_ok &&
    [[ -d "$PG_INIT_LAB_ROOT/data" && ! -L "$PG_INIT_LAB_ROOT/data" &&
       -O "$PG_INIT_LAB_ROOT/data" &&
       "$(realpath -e -- "$PG_INIT_LAB_ROOT/data")" == "$PG_INIT_LAB_ROOT/data" &&
       -f "$PG_INIT_LAB_ROOT/data/PG_VERSION" &&
       ! -L "$PG_INIT_LAB_ROOT/data/PG_VERSION" &&
       "$(cat "$PG_INIT_LAB_ROOT/data/PG_VERSION")" == 18 &&
       -d "$PG_INIT_LAB_ROOT/data/pg_wal" && ! -L "$PG_INIT_LAB_ROOT/data/pg_wal" &&
       ! -e "$PG_INIT_LAB_ROOT/data/postmaster.pid" &&
       ! -L "$PG_INIT_LAB_ROOT/data/postmaster.pid" ]] || return 1
  python3 - "$PG_INIT_LAB_ROOT" <<'PY'
from pathlib import Path
import os, re, stat, sys
root = Path(sys.argv[1])
# Mountinfo escapes spaces, tabs and backslashes; decode before comparison.
for line in Path("/proc/self/mountinfo").read_text().splitlines():
    mount = re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), line.split()[4])
    if mount == str(root) or mount.startswith(str(root) + "/"):
        raise SystemExit("STOP: nested mount or bind mount")
uid, dev = os.getuid(), root.stat().st_dev
def fail(err):
    raise err
for parent, dirs, files in os.walk(root, followlinks=False, onerror=fail):
    for name in dirs + files:
        p = Path(parent) / name
        s = p.lstat()
        if (s.st_uid != uid or s.st_dev != dev or
            not (stat.S_ISDIR(s.st_mode) or stat.S_ISREG(s.st_mode)) or
            (stat.S_ISREG(s.st_mode) and s.st_nlink != 1)):
            raise SystemExit(f"STOP: unexpected file type, link, owner or mount: {p}")
PY
}

offline_control() {
  offline_data_ok || return 1
  local control
  control=$(LC_ALL=C pg_controldata "$PG_INIT_LAB_ROOT/data") || return 1
  printf '%s\n' "$control"
  grep -Eq '^Database cluster state:[[:space:]]+shut down$' <<<"$control" &&
    grep -Eq '^Data page checksum version:[[:space:]]+[1-9][0-9]*$' <<<"$control"
}

(
  evidence_ok || exit 1
  set -o noclobber
  offline_control > evidence/chapter007/controldata.txt ||
    { echo "STOP: control-file or offline target evidence failed" >&2; exit 1; }
  LC_ALL=C pg_checksums --check -D "$PG_INIT_LAB_ROOT/data" \
    > evidence/chapter007/checksums.txt \
    2> evidence/chapter007/checksums-errors.txt ||
    { echo "STOP: checksum scan failed; preserve evidence" >&2; exit 1; }
  printf '%s\n' PASS > evidence/chapter007/checksums-pass.txt
)
~~~

Expected: clean shutdown, positive checksum version, zero bad checksums, scan exit status 0 and PASS receipt. Review both output files and preserve failures. The offline scan does not demonstrate a successful backup restore. Never disable detection to pass the check.

## 4. Inspect the existing primary's defaults

Use the **separate Chapter 004** PG_LAB_ROOT, not PG_INIT_LAB_ROOT. The function below checks local lab credentials and validates the database identity **in the same psql session** before reading metadata or making any change. It uses explicitly scoped connection/session options in a clean environment to avoid inherited service, address, password or role overrides. Loopback-only unencrypted connections are specific to this Chapter 004 lab, not a production pattern.

~~~bash
primary_root_ok() {
  local root="${PG_LAB_ROOT:-}"
  [[ "$root" =~ ^/tmp/postgresql-dbre-lab\.[A-Za-z0-9]+$ &&
     -d "$root" && ! -L "$root" && -O "$root" &&
     "$(realpath -e -- "$root")" == "$root" &&
     "$(stat -c %a -- "$root")" == 700 &&
     -f "$root/LAB_MARKER" && ! -L "$root/LAB_MARKER" && -O "$root/LAB_MARKER" &&
     "$(cat "$root/LAB_MARKER")" == postgresql18-dbre-sre-disposable &&
     -f "$root/credentials.pgpass" && ! -L "$root/credentials.pgpass" &&
     -O "$root/credentials.pgpass" &&
     "$(stat -c %a -- "$root/credentials.pgpass")" == 600 ]]
}

guarded_psql() (
  set -o pipefail
  local role="$1" db="$2" oid="${3:-0}"
  primary_root_ok && evidence_ok && pg18_tools_ok || exit 1
  case "$role:$db" in
    lab_observer:ops_lab|lab_admin:postgres|lab_admin:chapter007_libc|lab_admin:chapter007_builtin) ;;
    *) echo "STOP: unexpected database/role" >&2; exit 1 ;;
  esac
  [[ "$oid" =~ ^[0-9]+$ ]] || exit 1
  {
    cat <<'GUARD'
SELECT 1 / CASE WHEN current_setting('data_directory') = :'expected_data'
  AND current_database() = :'expected_db'
  AND session_user = :'expected_role' AND current_user = :'expected_role'
  AND host(inet_server_addr()) = '127.0.0.1' AND inet_server_port() = 55432
  AND NOT pg_is_in_recovery()
  AND current_setting('server_version_num')::integer / 10000 = 18
  AND (:'expected_oid' = '0' OR EXISTS (
    SELECT FROM pg_catalog.pg_database
    WHERE datname = current_database() AND oid::text = :'expected_oid'
      AND pg_catalog.pg_get_userbyid(datdba) = 'lab_admin' AND NOT datistemplate))
  THEN 1 ELSE 0 END AS target_guard \gset
GUARD
    cat
  } | env -i PATH="$PATH" HOME="$HOME" \
    PGPASSFILE="$PG_LAB_ROOT/credentials.pgpass" PGCONNECT_TIMEOUT=5 \
    PGAPPNAME=chapter007 PGCLIENTENCODING=UTF8 PGSSLMODE=disable PGGSSENCMODE=disable \
    PGOPTIONS='-c search_path=pg_catalog -c statement_timeout=30s -c lock_timeout=2s' \
    psql -X -w -qAt -v ON_ERROR_STOP=1 -v VERBOSITY=verbose \
      -v expected_data="$PG_LAB_ROOT/primary" -v expected_role="$role" \
      -v expected_db="$db" -v expected_oid="$oid" \
      -h 127.0.0.1 -p 55432 -U "$role" -d "$db"
)

capture() (
  evidence_ok || exit 1
  umask 077
  local name="$1"; shift
  [[ "$name" =~ ^[A-Za-z0-9_-]+$ ]] || exit 1
  set -o noclobber
  "$@" > "evidence/chapter007/$name.txt" 2> "evidence/chapter007/$name-errors.txt"
)

capture inventory-before guarded_psql lab_observer ops_lab <<'SQL'
\i postgresql/scripts/007-initialization-inventory.sql
SQL
~~~

Expected: successful inventory with UTF8 and checksums on for the unmodified Chapter 004 primary. Inspect both files. The guard deliberately errors before the body if identity fails; do not bypass it. The observer must have the Chapter 004 settings-reader privileges.

## 5. Create comparison databases

Each creation uses its own psql session, an unused-name check and a subsequent receipt of the specific database OID. Do not run concurrently with another learner or administrator. Failure leaves evidence and may leave a partially created database; do not assume a name or empty receipt proves ownership.

~~~bash
capture libc-oid guarded_psql lab_admin postgres <<'SQL'
SELECT 1 / CASE WHEN NOT EXISTS (
  SELECT FROM pg_catalog.pg_database
  WHERE datname IN ('chapter007_libc','chapter007_builtin')
) THEN 1 ELSE 0 END AS unused_name \gset
CREATE DATABASE chapter007_libc
  TEMPLATE template0 ENCODING 'UTF8'
  LOCALE_PROVIDER libc LOCALE 'C';
SELECT oid FROM pg_catalog.pg_database
WHERE datname = 'chapter007_libc' AND NOT datistemplate
  AND pg_catalog.pg_get_userbyid(datdba) = 'lab_admin';
SQL
~~~

Review the result and confirm libc-oid.txt contains exactly one positive numeric OID. Stop on failure or an existing name. Only then run the second creation, separately:

~~~bash
capture builtin-oid guarded_psql lab_admin postgres <<'SQL'
SELECT 1 / CASE WHEN NOT EXISTS (
  SELECT FROM pg_catalog.pg_database WHERE datname = 'chapter007_builtin'
) THEN 1 ELSE 0 END AS unused_name \gset
CREATE DATABASE chapter007_builtin
  TEMPLATE template0 ENCODING 'UTF8'
  LOCALE_PROVIDER builtin LOCALE 'C' BUILTIN_LOCALE 'PG_UNICODE_FAST';
SELECT oid FROM pg_catalog.pg_database
WHERE datname = 'chapter007_builtin' AND NOT datistemplate
  AND pg_catalog.pg_get_userbyid(datdba) = 'lab_admin';
SQL
~~~

Expected: both created. CREATE DATABASE is not run within a transaction block. If creation fails or a receipt is missing, inspect the evidence before deciding how to clean up; never drop a database just because it has the expected name.

~~~bash
capture inventory-after guarded_psql lab_observer ops_lab <<'SQL'
\i postgresql/scripts/007-initialization-inventory.sql
SQL
~~~

Verify both database OIDs, UTF8, different provider codes, and builtin metadata identifying PG_UNICODE_FAST. Null version metadata can be legitimate; the inventory distinguishes matching, unavailable, incomplete and mismatching versions.

## 6. Compare text behavior

Use the receipts to check the identity of databases before every connection.

~~~bash
receipt_oid() {
  evidence_ok || return 1
  local file="evidence/chapter007/$1-oid.txt" oid
  [[ "$1" == libc || "$1" == builtin ]] || return 1
  [[ -f "$file" && ! -L "$file" && -O "$file" &&
     "$(stat -c %a -- "$file")" == 600 ]] || return 1
  oid=$(cat "$file") || return 1
  [[ "$oid" =~ ^[1-9][0-9]*$ ]] || return 1
  printf '%s\n' "$oid"
}

(
  for kind in libc builtin; do
    oid=$(receipt_oid "$kind") || exit 1
    capture "text-$kind" guarded_psql lab_admin "chapter007_$kind" "$oid" <<'SQL' || exit 1
SHOW server_encoding;
SHOW client_encoding;
SELECT txt, upper(txt) AS uppercase
FROM (VALUES ('a'),('A'),(U&'\00E9'),(U&'\00DF')) AS sample(txt)
ORDER BY txt;
SELECT length(U&'\20AC') AS character_count,
       octet_length(U&'\20AC') AS byte_count,
       encode(convert_to(U&'\20AC','UTF8'),'hex') AS utf8_hex;
SQL
  done
)
~~~

Expected in UTF8: euro character_count 1, byte_count 3, utf8_hex e282ac. Record observed ordering/case results rather than inventing a language-specific order. Identical ordering for a small sample is not proof of equivalent semantics.

## 7. Reproduce a representability error

The following block deliberately catches only SQLSTATE 22P05 (untranslatable_character). If conversion succeeds unexpectedly or fails for another reason, the exercise fails. A healthy connection is checked afterward in the same session.

~~~bash
(
  oid=$(receipt_oid libc) || exit 1
  capture conversion guarded_psql lab_admin chapter007_libc "$oid" <<'SQL'
DO $exercise$
BEGIN
  PERFORM pg_catalog.convert_to(U&'\20AC','LATIN1');
  RAISE EXCEPTION 'STOP: expected untranslatable_character was not raised';
EXCEPTION WHEN SQLSTATE '22P05' THEN
  RAISE NOTICE 'PASS: observed SQLSTATE 22P05 (untranslatable_character)';
END;
$exercise$;
SELECT 1 AS connection_healthy;
SQL
)
~~~

Expected: the notice appears in conversion-errors.txt, the query returns 1 in conversion.txt and psql exits 0 because the exact expected error was handled. A general nonzero status alone is not evidence of this conversion failure. This reads a literal; it neither corrupts nor changes stored data.

## 8. Discuss collation drift

Using the inventory's recorded and actual versions, write:
- Which providers/locales expose version metadata? Which are unversioned or unavailable?
- What dependent indexes, constraints and stored ordering assumptions could be affected?
- Why must rebuild and validation precede metadata refresh?
- What capacity, locks, replicas and restore tests are needed for a production change?

Do not refresh versions, edit catalogs or downgrade libraries during this lab.

## 9. Cleanup

Close all exercise sessions connected to the comparison databases. Review each saved OID and the inventory. For each database created by this run, verify its receipt and current name/owner/OID in the same authenticated maintenance session before dropping it. Run only after reviewing the receipts; never run concurrently with another administrator. Do not use FORCE or drop a database with an absent or ambiguous receipt.

~~~bash
(
  for kind in libc builtin; do
    oid=$(receipt_oid "$kind") || exit 1
    db="chapter007_$kind"
    # The two allowed names below are fixed, not arbitrary SQL input.
    capture "drop-$kind" guarded_psql lab_admin postgres <<SQL || exit 1
SELECT 1 / CASE WHEN EXISTS (
  SELECT FROM pg_catalog.pg_database
  WHERE datname = '$db' AND oid::text = '$oid'
    AND pg_catalog.pg_get_userbyid(datdba) = 'lab_admin' AND NOT datistemplate
) THEN 1 ELSE 0 END AS receipt_guard \gset
DROP DATABASE $db;
SQL
  done
)
~~~

If an open session blocks cleanup, identify and close only your exercise session. Stop after any failure; preserve the receipt, inspect the remaining state, and handle partial cleanup explicitly. Do not re-run this block blindly.

Retain the never-started initialization cluster if there is a failure or any uncertainty about its lifecycle. Otherwise, after reviewing the checksum PASS receipt and reconfirming the printed exact root, the following guard removes only the new offline tree. It rejects mount points, symlinks, unexpected owners and hard links via offline_control before removal. It assumes no concurrent operator/daemon or mount changes; never substitute an unguarded removal command.

~~~bash
(
  evidence_ok && offline_control &&
    [[ -f evidence/chapter007/checksums-pass.txt &&
       ! -L evidence/chapter007/checksums-pass.txt &&
       -O evidence/chapter007/checksums-pass.txt &&
       "$(cat evidence/chapter007/checksums-pass.txt)" == PASS ]] || exit 1
  printf 'Type the exact offline root to confirm removal: '
  IFS= read -r confirmed
  [[ "$confirmed" == "$PG_INIT_LAB_ROOT" ]] || exit 1
  offline_control >/dev/null || exit 1
  python3 - "$PG_INIT_LAB_ROOT" <<'PY'
from pathlib import Path
import os, re, shutil, sys
root = Path(sys.argv[1])
if not re.fullmatch(r"/tmp/postgresql-init-lab\.[A-Za-z0-9]+", str(root)):
    raise SystemExit("STOP: unexpected root")
if (root.is_symlink() or not root.is_dir() or root.resolve() != root or
    root.stat().st_uid != os.getuid() or root.stat().st_mode & 0o777 != 0o700):
    raise SystemExit("STOP: unexpected root identity")
pid = root / "data/postmaster.pid"
if pid.exists() or pid.is_symlink():
    raise SystemExit("STOP: PID entry present")
shutil.rmtree(root)
print("Offline initialization lab removed")
PY
)
~~~

Verify the offline root is absent, both comparison databases are absent and the main primary still responds. Inspect replication status against the Chapter 004 expected two streaming standbys (if the topology has changed, investigate rather than accepting an unexpected count).

~~~bash
(
  [[ ! -e "$PG_INIT_LAB_ROOT" && ! -L "$PG_INIT_LAB_ROOT" ]] || exit 1
  capture cleanup-verification guarded_psql lab_observer ops_lab <<'SQL'
SELECT count(*) AS remaining_exercise_databases
FROM pg_catalog.pg_database
WHERE datname IN ('chapter007_libc','chapter007_builtin');
SELECT application_name, state, sync_state
FROM pg_catalog.pg_stat_replication ORDER BY application_name;
SQL
)
~~~

Expected: zero remaining exercise databases and the expected Chapter 004 replication rows. Capture actual results; do not treat a query exit status alone as a pass. Keep nonsecret evidence private, close this dedicated shell and leave the main lab intact.

## 10. Acceptance

| Check | Pass condition |
|---|---|
| Identity | Exact PostgreSQL 18 tool versions, non-root account, verified private paths |
| Initialization | Fresh target with explicit UTF8/libc/C/SCRAM/checksums |
| Offline check | Clean shutdown state, checksum scan exits 0 and PASS receipt |
| Database creation | Two unused comparison names created standalone, OIDs retained |
| Metadata | Provider, locale, encoding, versions and checksum statistics recorded |
| Text | Actual ordering/classification and byte/character results retained |
| Conversion | Exact SQLSTATE 22P05 handled and healthy connection verified |
| Drift reasoning | Rebuild-before-refresh procedure explained |
| Cleanup | Only receipt-matched databases and offline root removed; main lab intact |

Actual command outputs are required before marking this lab verified. Static review is recorded separately.

[Return to Chapter 007](../chapters/007-initialization-checksums-locale-and-encoding.md) · [Course index](../README.md)
