# Lab 006 — Package and Directory Inventory

[Chapter 006](../chapters/006-installation-packages-and-directory-layout.md) · [Inventory SQL](../scripts/006-path-inventory.sql)

## Objective and routes

Build an evidence-backed installation manifest and live-instance directory map.

**Reference:** PostgreSQL 18 on Linux. Use the running Chapter 004 lab for inventory-only execution, or a separate fresh Debian/Ubuntu VM for the installation route.

Choose and record exactly one route:

- **Inventory-only:** no package changes; identify installed binaries, packages and a running lab instance.
- **Fresh installation plus inventory:** review and perform the chapter's approved repository/package procedure on a disposable VM, then initialize the Chapter 004 lab as the non-root lab account.

Do not run package installation against an existing production host for this exercise. Root/administrator access is only needed for the installation route; runtime inspection uses authorized accounts.

## 1. Record the baseline

On the intended database host:

~~~bash
umask 077
if mkdir -p evidence && mkdir -m 700 evidence/chapter006; then
  date -u
  cat /etc/os-release
  uname -m
  type -a psql
  systemctl list-units --type=service --all 'postgresql*'
else
  echo 'STOP: choose a fresh private evidence directory; do not overwrite a prior run.' >&2
fi
~~~

If psql or systemd is absent, record that fact and use the chosen platform's appropriate tools. Do not conceal missing prerequisites as successful checks.

For Debian/Ubuntu, collect:

~~~bash
dpkg-query -W -f '${binary:Package}\t${Version}\t${Architecture}\t${db:Status-Abbrev}\n' \
  postgresql-18 postgresql-client-18 postgresql-common
apt-cache policy postgresql-18 postgresql-client-18
pg_lsclusters
~~~

Record package status and the candidate origin separately; a residual (not fully installed) dpkg package record is not an installed binary. For a PGDG RPM installation, collect the corresponding versioned package query and repository information. Unversioned distribution packages require their actual names.

## 2. Installation route, if selected

Review the official repository support list for your exact OS and architecture. Follow Chapter 006's helper, candidate review, package simulation and installation steps.

Record:

- Repository/source and signature-verification policy, including approved key and scoped trust configuration (do not include credentials).
- Complete candidate package versions.
- Dependency plan before installation (review both the helper installation and the version-specific server/client installation; do not proceed on unexpected removals or upgrades).
- Actual installed versions afterward.
- Any automatically initialized or started instance.
- Service/listener changes compared with baseline.

Expected: PostgreSQL 18 server/client packages from the approved source. If candidates are absent, signatures fail or the transaction has unexpected removals, stop. An exact-version simulation/declined DNF transaction does not establish that dependencies or maintainer scripts have actually run. Confirm the step separately with installed package state and service/listener comparison.

After installation, use Chapter 004's script as the non-root lab account to create its separate primary/standbys. Do not initialize over a default package-managed data directory.

Inventory-only learners skip this mutation step and label package installation **not performed**.

## 3. Verify executable provenance

~~~bash
type -a psql postgres initdb pg_ctl pg_basebackup
for tool in psql postgres initdb pg_ctl pg_basebackup; do
  if path=$(type -P "$tool"); then
    printf '%s: %s\n' "$tool" "$path"
    realpath -e -- "$path"
    "$path" --version
  else
    printf 'GAP: %s not in PATH\n' "$tool" >&2
  fi
done
~~~

If needed, select the verified major-18 directory in PATH as described in the chapter, using a dedicated lab shell and clearing Bash's cached command locations (`hash -r`). Run the checks again and stop before operating the lab if any required tool is not major 18.

On Debian-family installations, compare a wrapper and a versioned executable:

~~~bash
dpkg-query -S -- "$(type -P psql)"
dpkg-query -S -- /usr/lib/postgresql/18/bin/psql
~~~

The first path may belong to the common client wrapper package while the second belongs to the versioned client package (use the actual paths from package metadata). Interpret the evidence rather than requiring identical package ownership.

On RPM installations use rpm -qf with the actual executable path. A source build may have no package owner; record its build provenance instead.

If available:

~~~bash
pg_config --version
pg_config --bindir
pg_config --pkglibdir
~~~

Record whether this pg_config belongs to the selected major. Do not infer the running server version solely from it.

## 4. Inspect the actual Chapter 004 primary

Use the actual PG_LAB_ROOT in a dedicated Chapter 004 lab shell, never a production terminal. Clear inherited PostgreSQL connection/profile overrides before setting the private loopback-only lab parameters:

~~~bash
# Disposable Chapter 004 lab shell only.
while IFS= read -r var; do
  case "$var" in PG_LAB_ROOT) ;; PG*) unset "$var" ;; esac
done < <(compgen -e)
export PGPASSFILE="${PG_LAB_ROOT:?Use the exact Chapter 004 lab root}/credentials.pgpass"
export PGCONNECT_TIMEOUT=5 PGSSLMODE=disable PGGSSENCMODE=disable
export PGAPPNAME=chapter006-inventory
export PGOPTIONS='-c statement_timeout=5s -c lock_timeout=1s -c idle_in_transaction_session_timeout=60s -c transaction_timeout=120s'
~~~

From the repository root, the following guard checks the marked private lab directory and password file, authenticated data directory, database, session/effective identity, loopback port and primary state **before** collection. Its checks assume a single-operator lab; rerun after endpoint/lifecycle changes.

~~~bash
(
  [[ "$PG_LAB_ROOT" =~ ^/tmp/postgresql-dbre-lab\.[A-Za-z0-9]+$ &&
     -d "$PG_LAB_ROOT" && ! -L "$PG_LAB_ROOT" && -O "$PG_LAB_ROOT" &&
     "$(realpath -e -- "$PG_LAB_ROOT")" == "$PG_LAB_ROOT" &&
     "$(stat -c %a -- "$PG_LAB_ROOT")" == 700 &&
     -f "$PG_LAB_ROOT/LAB_MARKER" && ! -L "$PG_LAB_ROOT/LAB_MARKER" && -O "$PG_LAB_ROOT/LAB_MARKER" &&
     "$(cat "$PG_LAB_ROOT/LAB_MARKER")" == postgresql18-dbre-sre-disposable &&
     "${PGPASSFILE:-}" == "$PG_LAB_ROOT/credentials.pgpass" &&
     -z "${PGHOSTADDR:-}${PGSERVICE:-}${PGPASSWORD:-}" &&
     -f "$PGPASSFILE" && ! -L "$PGPASSFILE" && -O "$PGPASSFILE" &&
     "$(stat -c %a -- "$PGPASSFILE")" == 600 &&
     -d evidence/chapter006 && ! -L evidence/chapter006 && -O evidence/chapter006 &&
     "$(stat -c %a -- evidence/chapter006)" == 700 ]] ||
    { echo "STOP: invalid lab root, connection, credential or evidence directory" >&2; exit 1; }
  expected="$PG_LAB_ROOT/primary|ops_lab|lab_observer|lab_observer|127.0.0.1|55432|f"
  actual=$(psql -X -w -v ON_ERROR_STOP=1 -At -F '|' \
    -h 127.0.0.1 -p 55432 -U lab_observer -d ops_lab \
    -c "SELECT current_setting('data_directory'), current_database(),
               session_user, current_user, host(inet_server_addr()),
               inet_server_port(), pg_is_in_recovery();") || exit 1
  [[ "$actual" == "$expected" ]] ||
    { echo "STOP: unexpected database identity" >&2; exit 1; }
  # Preserve earlier evidence, including if a prior run already created files.
  set -o noclobber
  psql -X -w -v ON_ERROR_STOP=1 \
    -h 127.0.0.1 -p 55432 -U lab_observer -d ops_lab \
    -f postgresql/scripts/006-path-inventory.sql \
    > evidence/chapter006/paths.txt \
    2> evidence/chapter006/paths-errors.txt
)
echo $?
~~~

Expected: status 0, identity, settings/tablespace/extension results and COMMIT. Existing output files are not overwritten; select a fresh evidence path consistently for a new run. Stop on nonzero status or a mismatched actual identity; a partial evidence file is not success. The SQL caps effective timeouts without loosening tighter limits, flags unavailable settings explicitly and reports total inventory versus its at-most-30-row samples; retrieve the remaining required entries using approved, bounded queries rather than treating samples as complete. If restricted values are hidden or a function is denied, document the boundary and have an approved settings reader collect that section.

The Chapter 004 manual lab usually has configuration inside its data directory. A package-managed instance may use external configuration paths. Record actual values; neither layout is universally required.

The default pg_default and pg_global tablespaces normally have empty external locations. An empty value is not evidence of missing storage.

## 5. Map SQL paths to filesystem paths

Only after step 4 succeeded, on the actual lab host and server mount namespace, use the verified data_directory value. Do not infer the path from a client filesystem or package defaults:

~~~bash
PG_LAB_DATA_PATH="$PG_LAB_ROOT/primary" # Must exactly match verified SQL evidence.
(
  [[ -d "$PG_LAB_DATA_PATH" && ! -L "$PG_LAB_DATA_PATH" &&
     -O "$PG_LAB_DATA_PATH" &&
     "$(realpath -e -- "$PG_LAB_DATA_PATH")" == "$PG_LAB_DATA_PATH" &&
     -f "$PG_LAB_DATA_PATH/PG_VERSION" && ! -L "$PG_LAB_DATA_PATH/PG_VERSION" &&
     "$(cat "$PG_LAB_DATA_PATH/PG_VERSION")" == 18 ]] ||
    { echo "STOP: unexpected data path or major" >&2; exit 1; }
  wal=$(realpath -e -- "$PG_LAB_DATA_PATH/pg_wal") &&
    [[ -d "$wal" ]] ||
    { echo "STOP: missing or inaccessible WAL target" >&2; exit 1; }
  ls -ld -- "$PG_LAB_DATA_PATH" "$wal" || exit 1
  printf 'Resolved WAL: %s\n' "$wal"
  for path in "$PG_LAB_DATA_PATH" "$wal"; do
    findmnt -T "$path" -o TARGET,SOURCE,FSTYPE || exit 1
    df -hT -- "$path" || exit 1
    df -i -- "$path" || exit 1
  done
)
~~~

Expected: owned data directory, major 18, resolved WAL location and backing mount.

For this lab, pg_wal is normally an ordinary directory. `realpath -e` requires an existing target (unlike `readlink -f` when only the final component is missing). Compare each actual mount source, target and filesystem to the expected deployment inventory; a successful df alone does not prove a required separate volume is mounted. Check free bytes and inode evidence where meaningful. For each user-defined tablespace reported by the SQL inventory, resolve its approved absolute path using `realpath -e` and repeat `findmnt -T`, `df -hT` and `df -i` on that resolved path. Do not automatically execute a path pulled from a catalog or modify a mount during inspection; stop on missing or unexpected targets.

Confirm the paths returned for config_file, hba_file and ident_file exist on the server. Inspect directory/file metadata rather than exporting sensitive configuration contents.

## 6. Compare package and lab lifecycle

On Debian-family systems, pg_lsclusters may list only package-managed clusters, not Chapter 004's manual instances.

After checking the SQL target again if the service changed, verify the PID file belongs to the same active local node and resolve the actual running executable. Do not interpret a bare PID or stale PID file as process identity. The following is read-only Linux inspection in the lab's PID/mount namespaces:

~~~bash
(
  node="$PG_LAB_ROOT/primary"
  [[ -d "$node" && ! -L "$node" && -O "$node" &&
     -f "$node/postmaster.pid" && ! -L "$node/postmaster.pid" && -O "$node/postmaster.pid" ]] ||
    { echo "STOP: unexpected data directory or PID file" >&2; exit 1; }
  mapfile -t -n 4 fields < "$node/postmaster.pid"
  pid="${fields[0]:-}"
  [[ "$pid" =~ ^[1-9][0-9]*$ && "${fields[1]:-}" == "$node" &&
     "${fields[3]:-}" == 55432 && -d "/proc/$pid" && -O "/proc/$pid" &&
     "$(readlink -e -- "/proc/$pid/cwd")" == "$node" ]] ||
    { echo "STOP: unresolved or mismatched PostgreSQL PID identity" >&2; exit 1; }
  exe=$(readlink -e -- "/proc/$pid/exe") || exit 1
  [[ "${exe##*/}" == postgres ]] ||
    { echo "STOP: PID is not the expected PostgreSQL executable" >&2; exit 1; }
  printf 'Verified postmaster PID: %s\nRunning executable: %s\n' "$pid" "$exe"
  pg_ctl -D "$node" status
)
~~~

If the executable is unresolved or its package version differs from the selected binary, record a gap; never signal an unverified PID. Query package ownership of the verified executable path with `dpkg-query -S -- /actual/executable` or `rpm -qf /actual/executable` as appropriate. Compare with authenticated SQL:

~~~bash
psql -X -w -v ON_ERROR_STOP=1 \
  -h 127.0.0.1 -p 55432 -U lab_observer -d ops_lab \
  -c "SELECT current_setting('server_version'), session_user, current_user, inet_server_port(), pg_is_in_recovery();"
~~~

Expected: manual primary running, port 55432, PostgreSQL 18 and false for recovery.

Explain why absence from pg_lsclusters does not prove the manual lab is down. Likewise, a package-managed unit's status does not describe this separate manual primary.

## 7. Create the manifest

Write evidence/chapter006/installation-manifest.md:

| Field | Required evidence |
|---|---|
| Route | Inventory-only or fresh installation plus inventory |
| OS/architecture | Actual host values |
| Source | Distribution, PGDG repository, image or custom build |
| Package/build versions | Complete identifiers |
| Executables | Selected paths and ownership |
| Server endpoint/version | Authenticated SQL result |
| Data/config/authentication | Effective paths |
| WAL/tablespaces | Resolved locations and mounts |
| Logs | Collector/service/runtime destination |
| Extensions | Available versus installed distinction |
| Service supervision | Package manager, manual pg_ctl or runtime |
| Patch policy | Accountable owner and approved review process |
| Gaps | Unknowns with owner and follow-up |

Do not put passwords or full sensitive configuration in the manifest.

## 8. Cleanup, troubleshooting and acceptance

No database state changes are needed for inventory. Close the dedicated lab shell rather than reusing its local connection settings for production. Keep newly installed lab binaries for future chapters. If retiring the disposable Chapter 004 instances, use its guarded stop/destroy procedure.

Do not purge packages, delete default clusters or remove shared repositories as an automatic cleanup step.

Pass when:

- The selected route is documented truthfully.
- Package/build source and exact versions are known.
- Client executable identity is distinguished from server identity.
- Effective data/config/WAL paths map to the actual server filesystem.
- Package-managed and manual instance inventories are reconciled.
- Extension availability is distinguished from installation.
- No unrelated instance or repository was changed.

Troubleshooting: missing candidate → supported repository/OS review; wrong PATH → selected major directory; unexpected cluster → inventory before action; restricted path → authorized reader; invalid mount → stop and engage platform owner.

Static authoring checks do not certify actual package installation or running PostgreSQL.

[Return to Chapter 006](../chapters/006-installation-packages-and-directory-layout.md) · [Course index](../README.md)
