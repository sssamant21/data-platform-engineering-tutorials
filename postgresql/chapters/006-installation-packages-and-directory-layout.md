# 006 — Installation, Packages and Directory Layout

[Master plan](../MASTER-PLAN.md) · [Previous chapter](005-psql-system-catalogs-and-safe-administrative-sql.md) · [Hands-on lab](../labs/006-package-and-directory-inventory-lab.md) · [Path inventory SQL](../scripts/006-path-inventory.sql)

## 1. Operational problem and objectives

“PostgreSQL is installed” does not establish which server binaries a service uses, which data directory it owns or whether the client on PATH matches the intended major version.

An installation can contain several PostgreSQL majors and multiple instances. Package installation, database initialization and service startup are separate lifecycle events, although some distributions combine them automatically.

**Audience:** DBRE/SRE only. **Reference major:** PostgreSQL 18. **Prerequisites:** Chapters 001–005 and an isolated Linux VM or the Chapter 004 environment. **Effort:** 60–90 minutes.

By the end you should be able to choose a supported installation source, review package changes, identify binary provenance, map live configuration/data paths and distinguish package rollback from data recovery.

## 2. Choose the deployment and source

| Installation route | Suitable use | Operational requirement |
|---|---|---|
| Distribution packages | Standard OS-managed deployments | Confirm available PostgreSQL major and vendor lifecycle |
| PostgreSQL project repository packages | Explicit major versions and project package stream | Approved signed repository, OS/architecture support and patch policy |
| Source build | Controlled custom requirements | Reproducible build, dependency and patch ownership |
| Container image | Container/operator deployment | Pin image identity, inspect entrypoint behavior and persistent storage |
| Managed service | Provider-operated engine | Use provider-supported versions, upgrade policy and responsibility boundary |

This chapter's installation exercise uses Debian/Ubuntu packages on a fresh disposable VM. The existing Chapter 004 lab can take the inventory-only route. RPM-family notes explain the corresponding differences; they are not a second mandatory installation.

Use the official distribution-specific download page to confirm current support before adding a repository. Do not guess a repository URL from another OS release or disable signature verification.

A generic package named postgresql may select the distribution's default major rather than 18. Select the explicit major package when using this curriculum.

## 3. Pre-installation evidence and boundaries

On the intended lab host:

~~~bash
date -u
cat /etc/os-release
uname -m
command -v psql || true
command -v postgres || true
systemctl list-units --type=service --all 'postgresql*'
ss -ltn
~~~

Record existing packages (including other PostgreSQL majors), instances, listeners and data locations before changing anything. On an Apt host, use `dpkg-query -W 'postgresql*'` to identify package records and distinguish installed packages from residual configuration; on an RPM host, use the actual package inventory. Missing tools or no matching packages are inventory findings, not evidence that no PostgreSQL process exists. If this is not an empty disposable host, use the inventory-only route unless an approved change plan covers it.

Installation requires an administrator. PostgreSQL initialization and the Chapter 004 script require the intended non-root database/lab account.

Reserve storage and identify mount points before starting an instance. Keep the disposable installation VM isolated from external clients; a package script can create or start a service during installation. Compare listener and service states before and after every package change. Do not let a missing data mount redirect an initialization into the wrong filesystem.

## 4. Debian/Ubuntu installation example

First confirm your actual distribution release and architecture are supported by the official PostgreSQL Apt repository.

On a fresh lab VM, the project documents a packaged repository helper:

~~~bash
sudo apt-get update
apt-cache policy postgresql-common
sudo apt-get -s --no-remove install postgresql-common
~~~

Stop on repository/authentication errors (including failed fetch warnings), an unexpected source or an unsafe dependency plan. If the plan is approved, install the repository helper package on this disposable host only:

~~~bash
sudo apt-get --no-remove install postgresql-common
~~~

Review the installed helper and the repository changes it proposes:

~~~bash
less /usr/share/postgresql-common/pgdg/apt.postgresql.org.sh
~~~

Stop here for review. Only after approving the helper and its changes, run the following in the disposable VM and check the update output for failed repositories:

~~~bash
sudo /usr/share/postgresql-common/pgdg/apt.postgresql.org.sh &&
  sudo apt-get update
~~~

The helper path is for the PostgreSQL project Apt workflow. If it is absent or the release is unsupported, stop and follow the current official instructions rather than downloading a substitute script from an unrelated source. Confirm the resulting repository URL, distribution codename/suite, architecture and `Signed-By` key match that workflow. Verify the key fingerprint using the current official instructions. Do not bypass signature or freshness verification, add an unverified global trusted key, or expose repository credentials in the evidence.

Inspect candidates, their origins and all relevant versions:

~~~bash
apt-cache policy postgresql-18 postgresql-client-18
~~~

Select the exact approved server and client package versions from that output (including epoch/revision where present), replacing both placeholders. Simulate the same versioned request that will be installed:

~~~bash
PG_SERVER_DEB_VERSION='REPLACE_WITH_APPROVED_SERVER_VERSION'
PG_CLIENT_DEB_VERSION='REPLACE_WITH_APPROVED_CLIENT_VERSION'
sudo apt-get -s --no-remove install \
  "postgresql-18=$PG_SERVER_DEB_VERSION" \
  "postgresql-client-18=$PG_CLIENT_DEB_VERSION"
~~~

Expected: selected versions from the approved source and a reviewed dependency plan. If the simulation fails, versions change or the plan unexpectedly removes/upgrades packages or affects existing services, stop. A simulation does not reserve the plan and does not execute maintainer scripts. Only after reviewing the exact successful simulation and confirming the candidate source, install interactively (do not use `-y`):

~~~bash
sudo apt-get --no-remove install \
  "postgresql-18=${PG_SERVER_DEB_VERSION:?Set the reviewed server version}" \
  "postgresql-client-18=${PG_CLIENT_DEB_VERSION:?Set the reviewed client version}"
~~~

Compare the actual transaction summary to the approved plan if prompted. Apt can proceed without asking when the request entails no additional actions. Complete the approval before invoking the installation command. `--no-remove` prevents package removal but is not a substitute for dependency and service-impact review. Do not add force/unauthenticated options to overcome a failed plan. During simulation, stop if the package manager proposes a downgrade or other unapproved change.

Server package installation can initialize or start a default instance through distribution tooling. Inspect the actual outcome; do not assume installation was binary-only.

~~~bash
pg_lsclusters
dpkg-query -W -f '${binary:Package}\t${Version}\t${Architecture}\t${db:Status-Abbrev}\n' \
  postgresql-18 postgresql-client-18 postgresql-common
dpkg -L postgresql-18
ss -ltn
systemctl list-units --type=service --all 'postgresql*'
~~~

Check that package status is installed (`ii` in the status abbreviation) and the exact versions match the reviewed request. Record the complete installed versions and package origin from the transaction/candidate evidence; the dpkg record alone does not prove repository origin. pg_lsclusters reports Debian-family cluster metadata, including major, name, port, status and paths. It is not a universal PostgreSQL command.

If a default package-managed instance exists, record it as a separate instance. Do not delete it to make this tutorial match an expected screenshot. Chapter 004's manual instances use different ports and directories.

## 5. RPM-family equivalent

For RHEL/Rocky/AlmaLinux and related systems, choose the exact platform, release and architecture on the official PostgreSQL RPM download page. Follow the generated repository setup for that platform.

After the approved repository is configured, inspect versioned candidates. For a PGDG installation, versioned packages commonly use names such as postgresql18 and postgresql18-server:

~~~bash
dnf info --available postgresql18 postgresql18-server
dnf list --showduplicates postgresql18 postgresql18-server
~~~

Select exact reviewed package identifiers (name, epoch if relevant, version, release and architecture); verify command syntax for your installed DNF version. Replace both placeholders with the actual package specifications from the approved repository:

~~~bash
PG_CLIENT_RPM='REPLACE_WITH_APPROVED_CLIENT_PACKAGE_NEVRA'
PG_SERVER_RPM='REPLACE_WITH_APPROVED_SERVER_PACKAGE_NEVRA'
sudo dnf install --assumeno "$PG_CLIENT_RPM" "$PG_SERVER_RPM"
~~~

The assume-no command declines the transaction and can return nonzero; that alone does not prove the plan resolved successfully. Inspect the actual resolved source/version/dependency plan. Stop on missing packages, signature errors or unexpected changes. Install only on the disposable host after review, using the identical package specs, and compare the interactive transaction summary (no `--allowerasing` or signature bypass):

~~~bash
sudo dnf install "${PG_CLIENT_RPM:?Set the reviewed client package}" \
  "${PG_SERVER_RPM:?Set the reviewed server package}"
rpm -q --qf '%{NAME}\t%{EPOCH}:%{VERSION}-%{RELEASE}\t%{ARCH}\n' postgresql18 postgresql18-server
rpm -ql postgresql18-server
~~~

Use package metadata as the authority for actual paths and service names. Distribution packages can use unversioned names and different layout.

Module-stream handling, initialization helpers and service enablement vary by OS/package source. Do not universally disable module streams or run an initialization helper over an existing data directory. Follow the selected repository's platform-specific instructions.

For the Chapter 004 manual lab, installing correct binaries is sufficient; its script initializes its own fresh directories. Package-managed service initialization and startup are covered separately.

## 6. Binary identity and PATH

Common examples, to verify rather than assume:

| Installation | Possible binary directory |
|---|---|
| Debian/Ubuntu versioned packages | /usr/lib/postgresql/18/bin |
| PGDG RPM versioned packages | /usr/pgsql-18/bin |
| Custom source build | Chosen installation prefix/bin |
| Container | Image-specific filesystem path |

Inspect:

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

Some distributions provide wrappers or symlinks. `type -P` asks Bash for an executable path rather than using a shell function or alias; the real path may still be a wrapper rather than the final versioned executable. If needed, prepend the verified major-18 binary directory from the actual package file list to PATH in the dedicated lab shell, clear Bash's cached command locations with `hash -r`, and repeat version checks. Do not alter the system-wide PATH or service files to make a diagnostic command work. Package ownership and the identity-checked running service executable give stronger evidence than an unqualified command name.

If installed, pg_config identifies one build's installation directories:

~~~bash
pg_config --version
pg_config --bindir
pg_config --sharedir
pg_config --pkglibdir
~~~

pg_config on PATH can describe a different installed build; it is not a query against the running database. It can also be absent when the corresponding package is not installed.

The connected server's version is authoritative for that endpoint:

~~~sql
SELECT current_database(), session_user, current_user, inet_server_addr(),
       inet_server_port(), pg_is_in_recovery(),
       current_setting('server_version') AS server_version,
       current_setting('server_version_num') AS server_version_num;
~~~

A client and server reporting different versions is a compatibility/ownership item, not automatic proof of failure. For these labs use the selected PostgreSQL 18 binaries consistently and record exact minor versions.

## 7. Directory map: discover from the running instance

| Category | How to identify it | Operational purpose |
|---|---|---|
| Binaries | Package file list and executable path | Patch/build provenance |
| Main configuration | config_file | Effective configuration entrypoint |
| Authentication | hba_file and ident_file | Connection and identity rules |
| Data | data_directory | Database files and internal state |
| WAL | Data directory/pg_wal, with resolved links | Recovery and retention capacity |
| Tablespaces | pg_tablespace and actual target paths | Additional persistent storage |
| Logs | Collector settings or service/container logging | Incident evidence and retention |
| Extensions | Available/installed extension metadata and matching packages | Compatibility and upgrade planning |
| Backups | Backup-tool configuration/inventory | Recovery chain and isolation |

Configuration can be outside the data directory. PGDATA or a service -D option can refer to the directory used to locate configuration, while data_directory points elsewhere. Discover effective settings rather than equating every path.

`postgresql.auto.conf` resides in the actual data directory and holds ALTER SYSTEM overrides, which are read after the main configuration file. Include it in configuration review; precedence is covered in Chapter 008.

On the actual server host and in the same mount namespace as the server, resolve `pg_wal` and each user-defined tablespace target using an existence-requiring path resolver (`realpath -e`); inspect the data, WAL and tablespace mounts independently. Built-in `pg_default` and `pg_global` have empty external locations and use the data directory's `base` and `global` storage respectively. Do not equate a tablespace entry with verified free space or assume a copied data directory includes externally located configuration and tablespaces.

Log directory settings are relevant when the logging collector is used. Without it, logs may be collected by systemd, a container runtime, syslog, or manually redirected with `pg_ctl -l` (as in Chapter 004). The collector parameters alone do not prove the actual destination. A relative log_directory is interpreted relative to the data directory.

## 8. Extensions and version provenance

~~~sql
SELECT extname,extversion FROM pg_catalog.pg_extension ORDER BY extname;
SELECT name,default_version,installed_version
FROM pg_catalog.pg_available_extensions
ORDER BY name LIMIT 30;
~~~

Available extension control files for the running server installation and installed extensions in the connected database are different inventories. `default_version` is the default for installation and can differ from `installed_version`; an installed extension can be absent from the available list if its files are missing. Do not infer application database extension state from another database or merely from `pg_config`. Some extensions also require matching shared libraries, preload settings or restart. Do not issue CREATE EXTENSION merely because a package is available.

Record the package source, complete package versions, repository configuration, OS release, architecture and installed extension versions. Retain a reproducible manifest without credentials.

Pin the exact versions used for acceptance evidence. Separately define how supported minor updates will be reviewed and rolled out; a permanently frozen vulnerable package is not a patch policy.

## 9. Production procedure and recovery boundaries

**Prechecks:** inventory existing instances, confirm approved source, inspect dependency plan, verify storage mounts, prepare backups and define restart impact.

**Stop conditions:** unsupported platform, unverified signature, missing candidate, package removal surprises, wrong major, unknown data-directory ownership or unplanned service changes.

**Verification:** check installed package identity, actual service/endpoint, server version, directory mapping, process executable and application connectivity. An on-disk executable/package may have been replaced during patching while a running process still uses old code; an unresolved `/proc/PID/exe` (for example, a deleted binary) is a gap to investigate, not proof the service was upgraded. An installed package does not prove the service is usable.

**Rollback:** repository/package changes and database state are different. Reinstalling an older major cannot make a newer-major data directory compatible. Do not downgrade binaries over incompatible data or purge packages as a substitute for recovery. Use a reviewed upgrade/migration recovery plan.

For this disposable lab, leave newly installed binaries available for later chapters. Only remove a lab instance through the guarded Chapter 004 cleanup. Do not remove shared repositories, packages or default instances automatically.

## 10. Troubleshooting and acceptance

| Symptom | Evidence and next action |
|---|---|
| No PostgreSQL 18 candidate | Verify OS/architecture and approved repository metadata |
| Wrong psql version | Inspect wrappers, PATH and package ownership |
| Binary installed; service absent | Initialization/startup may be separate; inspect package workflow |
| SQL path differs from expected package path | Effective configuration or custom instance; map it explicitly |
| Default instance already running | Record it separately; do not overwrite |
| Extension library fails to load | Compare extension package, server major and runtime library path |
| Package review proposes removals | Stop and reconcile dependencies with platform owner |

Complete the inventory lab and record package provenance and live path mapping. Actual installation/runtime evidence is required before marking lab verified.



## 11. Official references

- [Ubuntu packages](https://www.postgresql.org/download/linux/ubuntu/)
- [Debian packages](https://www.postgresql.org/download/linux/debian/)
- [RPM-family packages](https://www.postgresql.org/download/linux/redhat/)
- [PostgreSQL 18 file locations](https://www.postgresql.org/docs/18/runtime-config-file-locations.html)
- [Database file layout](https://www.postgresql.org/docs/18/storage-file-layout.html)
- [pg_config](https://www.postgresql.org/docs/18/app-pgconfig.html)
- [Versioning and upgrade policy](https://www.postgresql.org/support/versioning/)
- [Debian pg_lsclusters](https://manpages.debian.org/trixie/postgresql-common/pg_lsclusters.1.en.html)
- [Debian apt-get (simulation, exact versions, no-remove)](https://manpages.debian.org/trixie/apt/apt-get.8.en.html)
- [Debian apt-secure archive authentication](https://manpages.debian.org/trixie/apt/apt-secure.8.en.html)
- [Debian dpkg-query package evidence](https://manpages.debian.org/trixie/dpkg/dpkg-query.1.en.html)
- [DNF command reference](https://dnf.readthedocs.io/en/latest/command_ref.html)
- [PostgreSQL 18 pg_settings](https://www.postgresql.org/docs/18/view-pg-settings.html)
- [PostgreSQL 18 system information and tablespace functions](https://www.postgresql.org/docs/18/functions-info.html)
- [PostgreSQL 18 logging configuration](https://www.postgresql.org/docs/18/runtime-config-logging.html)
- [PostgreSQL 18 available extensions](https://www.postgresql.org/docs/18/view-pg-available-extensions.html)
- [PostgreSQL 18 libpq environment variables](https://www.postgresql.org/docs/18/libpq-envars.html)
- [PostgreSQL 18 client session timeouts](https://www.postgresql.org/docs/18/runtime-config-client.html)

### Additional primary sources

- [PostgreSQL 18 · pg_is_in_recovery](https://www.postgresql.org/docs/18/functions-admin.html)
- [PostgreSQL 18 · pg_basebackup](https://www.postgresql.org/docs/18/app-pgbasebackup.html)
- [PostgreSQL 18 · pg_ctl](https://www.postgresql.org/docs/18/app-pg-ctl.html)
- [RPM query formats and package file lists](https://rpm.org/docs/4.20.x/man/rpm.8.html)

[Previous · 005](005-psql-system-catalogs-and-safe-administrative-sql.md) · [Course index](../README.md) · [Lab 006](../labs/006-package-and-directory-inventory-lab.md) · [Next · 007 — Initialization, Checksums, Locale and Encoding](007-initialization-checksums-locale-and-encoding.md)
