# Chapter 082 — Version Upgrades, Compatibility Testing and Rollback Planning Lab

**PostgreSQL 17 to 18 · Linux · Copy mode · [Partial test results](../REVIEW-081-090.md) · Acceptance pending**

## 1. Isolate the rehearsal

Restore a trusted PostgreSQL 17 backup on an isolated host. Do not use live data directories. Remap every tablespace, external WAL directory, service and archive destination onto lab storage. Disable external jobs, subscriber connections, production routing and competing HA automation. Protect the rehearsal files and recovery credentials. Keep a separate tested backup and restore target. Record change owner, downtime budget, latest abort decision, loss tolerance and independent recovery path.

The commands assume standard layouts with configuration in each data directory. Adapt distribution-specific layouts through supported tooling. This lab uses a fixed source major so its catalog queries can be tested against a defined pair. Other sources need a version-specific review.

## 2. Inventory and initialize

From the postgresql tutorial directory run the [inventory](sql/082-upgrade-preflight.sql) against each accessible restored source database and later on the upgraded target. Use an authorized direct service profile with catalog visibility. Record any gaps explicitly.

~~~bash
psql -X "service=${LAB_SERVICE:?}" -f labs/sql/082-upgrade-preflight.sql
~~~

Complete the [decision matrix](acceptance/082-upgrade-decision-matrix.csv). Record exact builds, tablespace placement and sizes, peak free space during copy, roles, ownership, HBA, locale providers, current checksum setting, logical consumers, prepared transactions and application tests. Keep connection strings and archive commands private. Verify the source restore with a known application marker and capture expected request IDs externally.

Install target-major extension packages following [Chapter 081](081-postgresql-extensions-compatibility-and-operational-lifecycle-lab.md). Use PostgreSQL 18 initdb on a separate empty lab directory with compatible locale, encoding and checksum settings. Use --no-data-checksums only for a source with checksums off. Do not load application schemas or create extension definitions in the new cluster. Confirm matching bootstrap administrator and secure local authentication. Compare settings while each server is available, then stop both cleanly.

## 3. Check compatibility

Use the non-root PostgreSQL OS account. Set OLD_BIN, NEW_BIN, OLD_DATA and NEW_DATA to verified absolute paths. Confirm the server executables report 17 and 18 respectively and both control files report clean shutdown via the matching pg_controldata. Verify ports 55417 and 55418 are free. Use a short private writable working path and a clean environment without production service defaults.

~~~bash
set -eu
python3 scripts/upgrade_check_082.py --confirmed-isolated \
  --old-bin "${OLD_BIN:?}" --new-bin "${NEW_BIN:?}" \
  --old-data "${OLD_DATA:?}" --new-data "${NEW_DATA:?}"
~~~

The [check helper](../scripts/upgrade_check_082.py) always passes --check --copy to the target pg_upgrade. It checks basic paths, version files, PID markers and the reported major versions of both postgres executables and the target pg_upgrade. Use trusted release binaries. A custom version banner may require manual review. It cannot prove isolation, shutdown or binary compatibility. The actual check may temporarily start servers. Preserve stdout, stderr and the private work directory. Resolve failures and repeat. Never delete a PID marker to satisfy the wrapper.

## 4. Execute a separate approved rehearsal

Only after successful checks, restore proof and a fresh identity and shutdown check, use the following **migration** in a new private working directory. This command changes the target. Use the same absolute paths and the same method as the preflight.

~~~bash
set -eu
umask 077
work=$(mktemp -d)
cd "$work"
"${NEW_BIN:?}/pg_upgrade" --copy --old-bindir="${OLD_BIN:?}" --new-bindir="$NEW_BIN" \
  --old-datadir="${OLD_DATA:?}" --new-datadir="${NEW_DATA:?}" \
  --old-port=55417 --new-port=55418 --socketdir="$work"
~~~

On failure keep the target isolated, retain diagnostics and reconstruct a clean target for retry. Leave old-cluster deletion scripts untouched. Review generated actions and configuration before starting the upgraded server on the isolated route. Complete required rebuilds and extension tasks before using affected objects. Follow the emitted statistics instructions and investigate collation drift before refreshing metadata.

## 5. Verify service and recovery

Repeat the inventory. Compare application keys, critical totals, sequences, privileges, TLS, RLS, prepared queries, plans and latency against the source. Verify slots, subscribers, replica rebuilds, archive retrieval, monitoring and a fresh target backup restored independently. A disposable test write on the target still creates a divergence to document. Track the freeze, last source acknowledgment, target startup, first target write, sustained application recovery and redundancy restoration in UTC.

Rehearse two separate branches from fresh copies. Before target business writes, isolate the copy-mode target and verify the unchanged source alone can resume service. After target writes, keep the source fenced. Restore a separate target backup and replay through a known target-only marker or execute a supported reverse migration. Reconcile all acknowledged IDs and record any missing or ambiguous outcomes. An old backup alone cannot prove recovery of target-era writes.

## 6. Score and retire

Complete the [scorecard](acceptance/082-upgrade-acceptance-scorecard.csv). Record evidence and owners for each gate. Treat alternative transfer modes as tabletop cases unless rehearsed separately with their exact flags. Preserve failed attempts, remediation and retest evidence. Leave skipped controls NOT VERIFIED. Retire lab resources through the provisioning system after signoff.

[Return to Chapter 082](../chapters/082-postgresql-version-upgrades-compatibility-testing-and-rollback-planning.md) · [Course index](../README.md)
