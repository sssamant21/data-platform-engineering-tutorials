# Chapter 083 — Configuration Management, IaC and Drift Detection Lab

**PostgreSQL 18 · Disposable environment · [Partial test results](../REVIEW-081-090.md) · Acceptance pending**

## 1. Define the scope

Use an isolated PostgreSQL 18 cluster, direct TLS profiles, a separate administrator session, a known-good declaration and a tested restoration path. Identify the authoritative configuration owner. Never edit generated files or change production memory, connections, logging, authentication or replication settings for this exercise.

From the postgresql tutorial directory prepare a private copy of the [baseline](acceptance/083-configuration-baseline.csv) named baseline.csv. Replace the example endpoint with the actual server IP and port, database and application login. Use the same format as the [capture query](sql/083-capture.sql). Set expected values and sources from reviewed policy, including the real shared_buffers value. Do not resize memory to match the example. Use one environment per file. Record the Git revision, instance identity, UTC collection window and policy exception expiry separately.

## 2. Capture a baseline

Set ADMIN_SERVICE and APP_SERVICE to verified direct psql profiles on the same node. Keep passwords out of command arguments. Run in Bash with protected output.

~~~bash
set -eu
umask 077
work=$(mktemp -d)
psql -X "service=${ADMIN_SERVICE:?}" -f labs/sql/083-configuration-drift-inspect.sql
psql -X -q --csv "service=${APP_SERVICE:?}" -f labs/sql/083-capture.sql > "$work/before.csv"
python3 scripts/drift_083.py baseline.csv "$work/before.csv"
~~~

The [admin inspection](sql/083-configuration-drift-inspect.sql) needs file-view access. If unavailable, preserve the applicable provider evidence and mark remaining visibility gaps. The role catalog uses OID zero for an unrestricted database or role dimension. Check for startup options and pool overrides. Keep raw paths and identity reports restricted.

The [offline comparator](../scripts/drift_083.py) returns 0 for matching observations, 1 for findings and 2 for invalid CSV input. Investigate a nonzero baseline before continuing. Require all three settings per scope. For multiple nodes concatenate fresh captures under one header and supply the corresponding baseline rows. Compare the evidence against the infrastructure inventory to catch a node absent from both files.

## 3. Rehearse session drift

Use a single-scope baseline for the following before, during and after comparisons. A multi-node baseline paired with a single capture also reports the other nodes missing. Use the example only when 7 MB differs from the approved work_mem. The psql options below run in one connection. SET LOCAL ends at rollback or disconnect. No workload is executed at the changed value.

~~~bash
psql -X -q --csv -v ON_ERROR_STOP=1 "service=$APP_SERVICE" \
  -c "BEGIN READ ONLY" -c "SET LOCAL work_mem = '7MB'" \
  -f labs/sql/083-capture.sql -c "ROLLBACK" > "$work/during.csv"
status=0
python3 scripts/drift_083.py baseline.csv "$work/during.csv" || status=$?
test "$status" -eq 1
psql -X -q --csv "service=$APP_SERVICE" -f labs/sql/083-capture.sql > "$work/after.csv"
python3 scripts/drift_083.py baseline.csv "$work/after.csv"
~~~

Inspect the findings. With the example policy require VALUE and SOURCE on work_mem only, then a clean fresh sample. Another mismatch cannot substitute for that observation. Verify that the owner declaration and files did not change. Session drift alone cannot satisfy a reload or IaC gate.

## 4. Rehearse controller reconciliation

Use a separate disposable staging profile where the controller owns an explicit statement_timeout default of 2s. Confirm the application receives that default with no stronger overrides. Preserve the exact original revision. Agree on a bounded test interval and automatic restoration. Use synthetic queries only.

1. Review a temporary test revision setting the file default to 3s. Retain the original approved baseline for comparison. Preview the plan and stop on unrelated changes.
2. Apply through the owner and request the supported reload. Inspect processing order, errors, controller status and server logs. Verify a new direct application backend reports 3000 ms. Expect VALUE even if SOURCE stays unchanged.
3. Revert the temporary declaration through the same owner even if observation fails. Verify 2000 ms, original source and path, no unresolved errors, pool refresh and application health. Repeat the plan to confirm no further change.
4. Record approved exception owner, expiry, diff and rollback evidence. Never use ALTER SYSTEM RESET to reconstruct an unknown earlier override.

If the controller is unavailable, leave the live deployment and reload gates NOT VERIFIED. For a managed parameter group use its supported settings and application semantics. Record any provider-specific restart or reconnect requirement.

## 5. Restart review and acceptance

Inspect shared_buffers without changing it. Document replica readiness, capacity, fencing, order of maintenance, abort conditions and post-restart connection checks. Only an authorized live drill with restart and recovery evidence satisfies the restart execution gate. Never restart solely because a comparison reports a difference.

Complete the [scorecard](acceptance/083-configuration-drift-scorecard.csv). Record declared, deployed and observed state independently, with timestamps and evidence references. Preserve unexecuted scenarios as NOT VERIFIED.

[Return to Chapter 083](../chapters/083-postgresql-configuration-management-infrastructure-as-code-and-drift-detection.md) · [Course index](../README.md)
