# Chapter 59 — Snowflake Backup & Recovery Strategies

## 59.1 Overview

A pipeline removes orders at 10:00 UTC. Another team records a valid shipment at 10:05. Restoring the entire table to 09:59 would undo the shipment. This chapter shows how to recover the missing orders while preserving later work.

Start with the scenario matrix in §59.23. For an isolated restore from an existing backup set, see §§59.30–31. For a self-contained Time Travel drill, use §§59.65–67.

Prerequisites include [Time Travel](56-snowflake-time-travel.md), [Fail-safe](57-snowflake-fail-safe.md) and [zero-copy cloning](58-snowflake-zero-copy-cloning.md).

## 59.2 Native Snowflake Backups

A **backup set** groups recovery points for one supported database, schema or table. A **backup policy** schedules creation and defines expiration. Use a retained backup when the clean point might need to outlive Time Travel. Check object coverage, storage cost and restore compute before choosing the schedule.

Native backups are available across editions. Backup contents are immutable, but authorized deletion is possible by default. Retention lock provides write-once, read-many (WORM) protection. Retention lock and legal holds require Business Critical or higher. Review the consequences with compliance and cost owners before locking a policy. A locked set with unexpired backups cannot simply be dropped.

## 59.3 Backup Is a Recovery Requirement

The objective is not merely to have backups. The objective is to recover
required data and service within acceptable data-loss and recovery-time
limits. Define RPO, RTO, criticality, failure scenarios, mechanisms,
ownership, validation, and testing.

## 59.4 Recovery Point Objective — RPO

RPO defines how much data loss the business can tolerate. Different
workloads can have different RPOs.

## 59.5 Recovery Time Objective — RTO

RTO defines how quickly required service or data must be restored.

## 59.6 Measure Both Objectives

Suppose the service fails at 10:00 UTC. The last verified clean point is 09:40 and service passes application checks at 11:10. Without replay, the data gap is 20 minutes and recovery took 70 minutes. A 15-minute RPO was missed by five minutes even though a four-hour RTO was met. To close the gap, test replay through at least 09:45 or increase the frequency of usable recovery points.

## 59.7 Data Classification

Classify datasets by criticality, from authoritative
customer/transaction data through rebuildable analytics and temporary
staging. Recovery design should follow business criticality.

## 59.8 Source of Truth

For every critical table determine whether Snowflake is authoritative or
whether the data can be rebuilt from another durable source.

## 59.9 Example — Rebuildable Table

If `RAW.CLAIMS` is loaded from durable S3 objects, source replay may be
the most appropriate recovery mechanism.

## 59.10 Example — Snowflake Is Authoritative

If `PROD_DB.CUSTOMER.CUSTOMER_PROFILE` contains changes that exist only
in Snowflake, stronger recovery protection is required.

## 59.11 Recovery Layers

Choose by failure type. A retained snapshot can recover older data, a replica can restore availability and a versioned deployment can reconstruct missing configuration. Test each path against its own failure scenario.

## 59.12 Layer 1 — Prevent Data Loss

Use least privilege, change management, deployment validation,
destructive-DML controls, pipeline validation, data-quality checks,
row-count checks, auditing, and monitoring.

## 59.13 Layer 2 — Time Travel

Time Travel should normally be the first recovery mechanism for
accidental DELETE, incorrect UPDATE/MERGE, accidental DROP, bad ETL, and
incorrect deployments.

## 59.14 Inspect Historical Data

These examples assume a synthetic orders table in an isolated lab. Replace the placeholder with the verified DELETE query ID. Check both the object’s actual retention and the 14-day statement ID limit. For an older point still retained, use a verified timestamp with an explicit time zone.

```sql
SELECT order_id, status
FROM LAB_DB.RECOVERY_LAB.ORDERS
BEFORE (STATEMENT => '<DELETE_QUERY_ID>')
WHERE order_id = 2;
```

BEFORE refers to just before the statement completed. Concurrent commits may be visible. AT includes the statement’s effects. Check transaction boundaries before treating either result as clean.

## 59.15 Layer 3 — Recovery Clone

Use a restricted schema and a fresh destination name. Verify access policies before sharing results.

```sql
CREATE TABLE LAB_DB.RECOVERY_LAB.ORDERS_BEFORE_INC59
CLONE LAB_DB.RECOVERY_LAB.ORDERS
BEFORE (STATEMENT => '<DELETE_QUERY_ID>');
```

A clone initially shares storage with its source. It provides a workspace for comparison and has its own lifecycle. Plan for retained storage and approved cleanup.

## 59.16 Why Recovery Clones Matter

Clones enable historical validation, current-vs-historical comparison,
selective restoration, investigation, application testing, and evidence
preservation without immediately modifying production.

## 59.17 Layer 4 — Fail-safe

After Time Travel, eligible permanent table data enters a seven-day Fail-safe period. Contact Snowflake Support promptly if ordinary recovery paths are exhausted. Recovery is best effort with no guaranteed completion time. Transient and temporary tables have no Fail-safe.

## 59.18 Layer 5 — Replication

Replication can support region-level, cross-region/cross-cloud, account-level, and business-continuity recovery requirements **for supported objects and configurations**. It is asynchronous, may require eligible Snowflake editions/features, and does not automatically provide a complete account recovery or prevent logical corruption from being replicated. Define and test actual replication lag, failover prerequisites, object coverage, dependencies, and RPO/RTO before claiming disaster-recovery readiness.

## 59.19 Layer 6 — Source-System Replay

For rebuildable data, authoritative sources such as S3, Kafka,
applications, or upstream databases can provide independent
reconstruction paths.

## 59.20 Source Replay Requirements

Replay requires retained source data, reproducible
ordering/updates/deletes, known schema history, available pipeline code,
and functioning dependencies. Test these assumptions.

## 59.21 External Data Exports

Independent exports may be required for compliance, archive, legal,
vendor-independence, historical-retention, or cross-platform recovery
requirements.

## 59.22 Export Is Not Automatically a Backup

Know what was exported, when, completeness, encryption, storage location, retention, restore procedure, and restore duration. Verify that the recovery set includes required DDL, access controls, object dependencies, and a consistent recovery point; data files alone may not reconstruct a working Snowflake environment.

## 59.23 Recovery Scenario Matrix

| Incident | First action | Check before resuming |
| --- | --- | --- |
| Invalid DELETE, UPDATE or MERGE | Stop the writer and inspect retained history | Reconcile keys against later valid changes |
| Dropped table | Inspect history and evaluate UNDROP | Verify object identity, grants and consumers |
| Clean point outside Time Travel | Inspect retained native backups and replay sources | Measure missing changes since the clean point |
| Bad transformation | Fix and replay the affected batches in isolation | Verify ordering, deletes and duplicate handling |
| Region unavailable | Invoke the tested DR plan | Confirm replica freshness, dependencies and single-writer routing |
| Compromised account | Coordinate containment with security | Recover from a trusted point using clean credentials |

## 59.24 Logical Corruption

Logical corruption includes incorrect DELETE, UPDATE, MERGE, application
bugs, pipeline bugs, and incorrect transformations while the platform
itself remains healthy.

## 59.25 Why Replication Does Not Solve Every Recovery Problem

Replication can replicate corrupted data. Therefore replication is not
protection from logical corruption; historical recovery remains
necessary.

## 59.26 Physical / Regional Failure

Region/account availability failures may require replication, failover
groups, secondary databases, cross-region design, or cross-cloud design.

## 59.27 Recovery Strategy by Failure Domain

Ask which dependencies remain available. An in-account clone cannot serve traffic during a regional outage. A healthy replica may already contain a bad write. Record the newest independently verified clean point before deciding whether to promote, restore or replay.

## 59.28 Production Recovery Principle

Use the least disruptive recovery mechanism that safely solves the
problem. Do not restore an entire database for a small row-level
incident.

## 59.29 Selective Recovery

Identify exact damage → create recovery dataset → validate → restore
only affected records.

## 59.30 Find a Native Backup

First preserve the current state in a restricted workspace if accessible. This separate example assumes an existing backup set for a permanent lab table. Check the role’s access to the set and permission to create a table in the destination schema.

```sql
SHOW BACKUPS IN BACKUP SET LAB_DB.RECOVERY_LAB.ORDERS_BACKUPS;
```

Inspect `created_on`, `expire_on` and `backup_id`. Choose an available point before the first corrupt write. If no point meets the RPO, identify a verified replay source or escalate the gap.

## 59.31 Restore Under a New Name

Replace the placeholder with the selected backup ID. Stop if the destination exists. This operation can incur restore charges.

```sql
CREATE TABLE LAB_DB.RECOVERY_LAB.ORDERS_RESTORED_INC59
FROM BACKUP SET LAB_DB.RECOVERY_LAB.ORDERS_BACKUPS
IDENTIFIER '<BACKUP_ID>';
```

Validate data, grants, policies and external dependencies such as sequences. Reconcile changes since the backup. The backup set still tracks the original object. If you promote the restored table, explicitly verify its future backup coverage.

## 59.32 Recovery Reconciliation

Compare current state, historical state, source-system state, and
application expectations to determine the correct final production
state.

## 59.33 Recovery Is Not Always Rollback

Recovery may require historical records plus valid new records and
updates minus corrupted changes, not simply restoring everything to an
older timestamp.

## 59.34 Accidental DELETE Strategy

Stop the faulty process, identify the committed DELETE and isolate the prior state. Intersect missing keys with the confirmed incident scope. Exclude later authorized deletions and obtain owner approval for conflicts. Recheck the target under a controlled write pause before applying the reviewed repair.

## 59.35 Accidental UPDATE Strategy

Identify UPDATE → create historical clone → compare changed columns →
determine affected rows → restore only incorrect values.

## 59.36 Accidental MERGE Strategy

Analyze incorrect inserts, incorrect updates, missing updates, and
logical duplicates separately.

## 59.37 Accidental DROP Strategy

Inspect the history first. Confirm the intended version, retention, ownership and absence of a live object with the same name. Stop on ambiguity. Run the second statement only for the approved dropped lab table.

```sql
SHOW TABLES HISTORY LIKE 'ORDERS' IN SCHEMA LAB_DB.RECOVERY_LAB;
```

```sql
UNDROP TABLE LAB_DB.RECOVERY_LAB.ORDERS;
```

Verify dependencies and access before reconnecting consumers.

## 59.38 Bad TRUNCATE Strategy

Treat TRUNCATE as urgent logical data loss. Capture the statement and
immediately evaluate Time Travel/historical-clone recovery.

## 59.39 Bad CREATE OR REPLACE Strategy

Replacement creates a new object identity. Preserve the replacement and inspect dropped-object history for the prior version. A query against the new object cannot reach across its creation boundary. Plan a controlled name change if necessary for UNDROP, then verify grants, streams and backup coverage.

## 59.40 Pipeline Corruption Strategy

Disable the faulty pipeline before recovery so it cannot immediately
corrupt restored data again.

## 59.41 Source Replay vs. Time Travel

Use Time Travel for fast historical recovery inside Snowflake. Use
source replay when data can be reliably reconstructed from an
authoritative source. Some incidents use both.

## 59.42 Recovery Dependency Mapping

Document source systems, stages, streams, tasks, dynamic tables, pipes,
views, materialized views, applications, exports, and data shares.

## 59.43 Recovery Order

Recover authoritative/base data first, then dependent tables, derived
datasets, views/applications, and downstream consumers.

## 59.44 Metadata Recovery

Recovery may require databases, schemas, tables, views, stages, file
formats, sequences, streams, tasks, pipes, policies, roles, grants,
tags, and integrations, not only rows.

## 59.45 Infrastructure as Code

Maintain Snowflake configuration in Terraform, version-controlled
SQL/DDL, CI/CD, and policy/role definitions where practical.

## 59.46 Why DDL Version Control Matters

Version-controlled DDL provides a known historical metadata definition
and reproducible reconstruction path.

## 59.47 Recovery Security

Use dedicated recovery roles, least privilege, controlled temporary
elevation, audit logging, approvals, and incident documentation.

## 59.48 Recovery Role

A recovery role may require controlled ability to inspect query history,
read historical data, create recovery clones/tables, restore supported
objects, perform controlled DML, and inspect grants.

## 59.49 Recovery Warehouse

Inspect available compute before requesting capacity. Check sizing, auto-suspend, budget and access with the owner. Native backup restores use Snowflake-managed compute. Budget separately for comparison and reconciliation queries.

```sql
SHOW WAREHOUSES LIKE 'RECOVERY_WH';
```

## 59.50 Why Use a Recovery Warehouse

Benefits include workload isolation, cost attribution, reduced
production contention, independent scaling, and clearer incident
monitoring.

## 59.51 Recovery Compute Cost

Monitor warehouse size, runtime, repeated scans, concurrency, and large
reconciliation queries even during urgent recovery.

## 59.52 Recovery Performance

For very large tables, avoid unnecessary full-table comparisons when
incident time, date key, business key, source system, or batch ID can
safely narrow the scope.

## 59.53 Recovery Query Example

For the example in §59.31, inspect only the incident key. Expect one row with the owner-confirmed status. A missing or duplicate key needs investigation.

```sql
SELECT order_id, status, COUNT(*) AS copies
FROM LAB_DB.RECOVERY_LAB.ORDERS_RESTORED_INC59
WHERE order_id = 2
GROUP BY order_id, status;
```

## 59.54 Recovery Validation Levels

Validate technical state → data → business meaning → application
behavior → downstream consumers.

## 59.55 Technical Validation

Check object existence, schema, columns, data types, permissions, and
dependencies.

## 59.56 Data Validation

Check row counts, business keys, duplicates, nulls, expected ranges,
affected records, and historical comparisons.

## 59.57 Business Validation

Application/data owners should validate expected customers,
transactions, balances, statuses, and reporting.

## 59.58 Application Validation

Verify application reads/writes, APIs, batch processing, dashboards,
reports, and downstream consumers.

## 59.59 Recovery Acceptance Criteria

Confirm faulty process correction, required data restoration,
preservation of valid current changes, row/business validation,
application/downstream/security validation, normal monitoring, evidence
retention, and RCA initiation.

## 59.60 Backup and Recovery Inventory

Maintain criticality, source of truth, RPO, RTO, and recovery method for
every important data domain.

## 59.61 Recovery Runbook Inventory

Maintain runbooks for DELETE, UPDATE, MERGE, TRUNCATE, DROP
table/schema/database, bad deployments, pipeline corruption, Time Travel
expiration, regional/account failures, and security incidents.

## 59.62 Recovery Ownership

Define Incident Commander, Snowflake SRE/DBRE, application owner, data
owner, security, platform/cloud team, Snowflake Support, and business
approver responsibilities.

## 59.63 Recovery Communication

Communicate what happened, affected data, whether corruption continues,
recovery mechanism, known facts, unknowns, and validation requirements.
Avoid unsupported recovery-time promises.

## 59.64 Recovery Evidence

Capture incident ID, query IDs, timestamps, users, roles, warehouses,
objects, row counts, commands, validation, Support cases, application
validation, and final state.

## 59.65 Recovery Drill — Set Up Synthetic Orders

Use a fresh nonproduction session with an approved warehouse, a restricted lab role, AUTOCOMMIT enabled and no open transaction. Confirm the database and schema are permanent, Time Travel is available and the three CH59 names below are unused. Stop on any error or collision. Run each step separately. DDL can commit an open transaction.

```sql
SELECT CURRENT_ACCOUNT(), CURRENT_ROLE(), CURRENT_WAREHOUSE();
SHOW PARAMETERS LIKE 'AUTOCOMMIT' IN SESSION;
SHOW TABLES LIKE 'CH59%' IN SCHEMA LAB_DB.RECOVERY_LAB;
```

After checking the results, create the fixture.

```sql
CREATE TABLE LAB_DB.RECOVERY_LAB.CH59_ORDERS (
    order_id NUMBER, status VARCHAR
) DATA_RETENTION_TIME_IN_DAYS = 1;

INSERT INTO LAB_DB.RECOVERY_LAB.CH59_ORDERS (order_id, status)
VALUES (1, 'OPEN'), (2, 'OPEN'), (3, 'OPEN');
```

## 59.66 Recover One Deleted Order

Start the timer. Delete one synthetic order, then capture the previous statement ID immediately in the same session. Verify the ID in Query History, especially if the client issues additional statements. Confirm exactly one deletion.

```sql
DELETE FROM LAB_DB.RECOVERY_LAB.CH59_ORDERS WHERE order_id = 2;
SELECT LAST_QUERY_ID() AS delete_query_id;
```

Simulate a legitimate shipment after the incident. Substitute the verified query ID below. Create one historical source and one current working copy.

```sql
UPDATE LAB_DB.RECOVERY_LAB.CH59_ORDERS SET status = 'SHIPPED' WHERE order_id = 1;

CREATE TABLE LAB_DB.RECOVERY_LAB.CH59_HISTORY
CLONE LAB_DB.RECOVERY_LAB.CH59_ORDERS
BEFORE (STATEMENT => '<DELETE_QUERY_ID>');

CREATE TABLE LAB_DB.RECOVERY_LAB.CH59_WORK
CLONE LAB_DB.RECOVERY_LAB.CH59_ORDERS;

SELECT 'history' AS origin, order_id, status FROM LAB_DB.RECOVERY_LAB.CH59_HISTORY
UNION ALL
SELECT 'work', order_id, status FROM LAB_DB.RECOVERY_LAB.CH59_WORK
ORDER BY origin, order_id;
```

Proceed only if history contains three OPEN orders and the working copy contains exactly 1 SHIPPED and 3 OPEN. Keep other writers out of the drill. Repair only the working copy.

```sql
INSERT INTO LAB_DB.RECOVERY_LAB.CH59_WORK (order_id, status)
SELECT h.order_id, h.status
FROM LAB_DB.RECOVERY_LAB.CH59_HISTORY AS h
WHERE h.order_id = 2
  AND NOT EXISTS (
      SELECT 1 FROM LAB_DB.RECOVERY_LAB.CH59_WORK AS w
      WHERE w.order_id = h.order_id
  );
```

## 59.67 Verify the Repair and Clean Up

```sql
SELECT 'repaired' AS origin, order_id, status FROM LAB_DB.RECOVERY_LAB.CH59_WORK
UNION ALL
SELECT 'source', order_id, status FROM LAB_DB.RECOVERY_LAB.CH59_ORDERS
ORDER BY origin, order_id;
```

Expect exactly five rows across both results. The repaired copy must contain 1 SHIPPED, 2 OPEN and 3 OPEN. The source must still contain only 1 SHIPPED and 3 OPEN. A whole-table rollback would have lost the shipment.

Record query IDs, counts, elapsed time and any discrepancy. This measures an isolated repair. A service RTO test also requires application and downstream validation. After evidence review, remove only the three objects you created, with cleanup approval.

```sql
DROP TABLE LAB_DB.RECOVERY_LAB.CH59_WORK;
DROP TABLE LAB_DB.RECOVERY_LAB.CH59_HISTORY;
DROP TABLE LAB_DB.RECOVERY_LAB.CH59_ORDERS;
```

## 59.68 RTO Testing

If a one-hour RTO requires four hours in a drill, the architecture does
not satisfy the requirement. Improve automation, runbooks, retention,
compute, replication, monitoring, or replay capability.

## 59.69 RPO Testing

Validate whether each recovery mechanism actually reaches the required
recovery point. A six-hour replay lag cannot satisfy a 15-minute RPO by
itself.

## 59.70 Recovery Automation

Automate safe evidence collection, query-history lookup, clone creation,
validation, naming, permission checks, inventory, and cleanup reminders.

## 59.71 Do Not Fully Automate Dangerous Recovery

Do not automatically drop/replace production, mass-update production,
delete current data, or perform uncontrolled failover without validation
and approval.

## 59.72 Backup Strategy for Critical Snowflake Data

Critical data may combine scheduled native backups, Time Travel, recovery cloning, Fail-safe,
replication/failover, source replay, external archive where required,
version-controlled metadata, and tested runbooks.

## 59.73 Backup Strategy for Rebuildable Data

For rebuildable data, prioritize durable source retention, reproducible
pipelines, schema versioning, and replay testing.

## 59.74 Backup Strategy for Regulatory Data

Account for retention, legal hold, encryption, auditing, independent
archive, geographic restrictions, deletion requirements, and recovery
testing.

## 59.75 Recovery Monitoring

Alert on missed backups, unexpected expiration, stale recovery points and failed restores. Monitor failed pipelines, abnormal row-count changes, mass DML,
DROP/TRUNCATE, unexpected schema changes, replication lag, task
failures, and data-quality failures.

## 59.76 Recovery Readiness Dashboard

Track critical objects with approved retention, missing RPO/RTO, age of the newest usable backup, last
recovery test, recovery duration, replication health, replay readiness,
unowned critical objects, expired recovery clones, and open risks.

## 59.77 Weekly SRE/DBRE Recovery Review

Review recent destructive queries, recovery incidents, critical Time
Travel retention, recovery clone lifecycle, replication health, source
replay readiness, failed drills, RPO/RTO violations, recovery-role
access, and runbook changes.

## 59.78 Monthly Recovery Governance Review

Review classification, RPO/RTO, retention, permanent/transient design,
DR configuration, tests, Fail-safe incidents, source replay, archive
requirements, ownership, and open RCA actions.

## 59.79 Production Recovery Runbook

1.  Declare incident.
2.  Stop ongoing corruption.
3.  Identify affected objects.
4.  Capture evidence.
5.  Determine source of truth.
6.  Determine scope.
7.  Identify recovery point.
8.  Evaluate Time Travel.
9.  Evaluate historical clone.
10. Evaluate UNDROP.
11. Evaluate native backups and source replay.
12. Evaluate DR copy.
13. Escalate Fail-safe if necessary.
14. Preserve current state.
15. Create recovery workspace.
16. Validate recovered data.
17. Design reconciliation.
18. Perform controlled restoration.
19. Validate technical state.
20. Validate data.
21. Validate business state.
22. Validate application.
23. Validate downstream systems.
24. Resume workloads.
25. Monitor.
26. Capture final evidence.
27. Complete RCA.
28. Update recovery controls.

## 59.80 Recovery Decision Tree

1. Is corruption continuing? Contain it and preserve evidence first.
2. Is service unavailable? Check the DR target for freshness and corruption before promotion.
3. Is the clean state still in Time Travel? Use a historical clone or evaluate UNDROP.
4. Otherwise, inspect native backups and replay sources. Escalate immediately to Support if eligible Fail-safe data may be needed.
5. Can the candidate meet the approved objectives? Document gaps and obtain a business decision before cutover.

## 59.81 Production Scenario — Faulty MERGE

A batch inserts 20 duplicate orders and resets 12 valid shipments to OPEN. Three affected orders have since been cancelled legitimately. Pause ingestion and preserve the batch manifest, query ID and current state.

Match the manifest to historical values and later application events. Review duplicate identities separately from status changes. Preserve the three cancellations and verify the other nine shipment states against the authoritative source. Rehearse the approved repair in isolation, reconcile counts and test downstream fulfillment before restarting the corrected pipeline.

## 59.82 Recovery Maturity Model

Maturity progresses from reactive recovery → documented procedures →
governed RPO/RTO/retention/ownership → regularly tested recovery →
resilient, monitored, measured, safely automated recovery integrated
with DR and incident management.

## 59.83 Common Backup and Recovery Mistakes

Avoid forcing traditional backup assumptions onto Snowflake, treating
Time Travel as unlimited backup, treating Fail-safe as normal backup,
treating clones as independent backup, assuming replication protects
logical corruption, using transient tables for critical data without
review, lacking RPO/RTO/source-of-truth documentation, claiming
rebuildability without replay testing, restoring entire objects
unnecessarily, overwriting legitimate changes, ignoring
metadata/security, lacking recovery roles/runbooks/tests, and retaining
temporary recovery clones indefinitely.

## 59.84 Production Standards

Every critical dataset should have an owner, classification, source of
truth, RPO, and RTO. Time Travel should align with recovery
requirements. Review critical transient usage. Pre-establish recovery
roles. Use isolated clones and selective restoration where appropriate.
Preserve current state and legitimate changes. Version-control metadata.
Test source replay and DR where relied upon. Treat Fail-safe as last
resort. Schedule drills, measure recovery time, retain evidence, perform
RCA, and clean up temporary recovery objects.

## 59.85 SRE/DBRE Backup and Recovery Checklist

Validate data classification, owner, source of truth, RPO/RTO, Time
Travel, object type, Fail-safe understanding, clone/UNDROP/replay
testing, replication requirements, metadata version control, recovery
role/warehouse strategy, application/downstream dependencies, runbooks,
drills, measured recovery time, monitoring, escalation contacts, and
cleanup.

## 59.86 Key Takeaways

1.  Snowflake recovery is not based solely on traditional
    full/incremental backups.
2.  Recovery architecture starts with business requirements.
3.  RPO defines acceptable data loss.
4.  RTO defines acceptable recovery time.
5.  Critical data should be classified.
6.  Every important dataset needs a known source of truth.
7.  Time Travel handles many logical corruption incidents.
8.  Historical clones provide safe recovery workspaces.
9.  Fail-safe is last resort.
10. Replication addresses broader service/regional recovery.
11. Replication does not inherently protect against logical corruption.
12. Source replay is useful only when reproducible.
13. External archives may be required by policy/compliance.
14. Recovery should normally be selective.
15. Preserve legitimate post-incident writes.
16. Preserve current state when appropriate.
17. Validate technical, data, business, application, and downstream
    state.
18. Metadata recovery matters.
19. Infrastructure-as-code improves reconstruction.
20. Recovery privileges should be pre-established.
21. Recovery compute can be isolated.
22. Runbooks must be tested.
23. Validate RPO/RTO through drills.
24. Detect corruption before recovery windows expire.
25. Verify backup coverage after replacement or restore.

## 59.87 Chapter Completion Checklist

- [ ] Choose a recovery path for a bad write, an expired historical point and a regional outage.
- [ ] Identify a clean backup and explain how to protect the restored object.
- [ ] Demonstrate selective recovery without losing a later shipment.
- [ ] Compare measured data loss and recovery time with both business objectives.
- [ ] Record evidence, owners, remaining risks and cleanup.

### Snowflake references

- [Backups and restore](https://docs.snowflake.com/en/user-guide/backups)
- [CREATE BACKUP SET](https://docs.snowflake.com/en/sql-reference/sql/create-backup-set)
- [CREATE BACKUP POLICY](https://docs.snowflake.com/en/sql-reference/sql/create-backup-policy)
- [Fail-safe](https://docs.snowflake.com/en/user-guide/data-failsafe)
- [Replication and failover](https://docs.snowflake.com/en/user-guide/account-replication-intro)
- [AT and BEFORE](https://docs.snowflake.com/en/sql-reference/constructs/at-before)
- [Cloning](https://docs.snowflake.com/en/sql-reference/sql/create-clone)
- [UNDROP TABLE](https://docs.snowflake.com/en/sql-reference/sql/undrop-table)
- [LAST_QUERY_ID](https://docs.snowflake.com/en/sql-reference/functions/last_query_id)
- [Transactions](https://docs.snowflake.com/en/sql-reference/transactions)

Next chapter — [Accidental DELETE and DROP Recovery Runbook](60-snowflake-accidental-delete-drop-recovery-runbook.md)
