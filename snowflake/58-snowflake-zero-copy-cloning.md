# Chapter 58 — Snowflake Zero-Copy Cloning

## 58.1 Overview

A Snowflake clone gives you a writable copy of supported objects at a chosen point in time. This chapter focuses on standard Snowflake tables, schemas and databases. You will verify independent writes, inspect privileges and distinguish recovery candidates from valid later changes.

**Review status** — Technical, editorial and static SQL review completed. Live execution, access tests and recovery validation remain deferred.

**Synthetic drill.** Follow sections 58.6–58.7, 58.13–58.14, 58.18, 58.21–58.23 and 58.25–58.26. Run the permissions check in 58.56 before cleanup in 58.38. All other examples are separate references. Use [Chapter 56](56-snowflake-time-travel.md) for transaction and recovery prerequisites.

**Production response.** Start with sections 58.57–58.61. Creating a clone can expose the complete source dataset. Check destination access before creation.

## 58.2 Why it is called zero-copy

When a standard table is cloned, Snowflake creates a separate object whose metadata initially references the same immutable micro-partitions. The clone can therefore represent a large table without rewriting every row. Different object types and staged files have separate cloning rules.

## 58.3 Zero-Copy Does Not Mean Zero Storage Forever

Source and clone initially share unchanged micro-partitions. As either
object changes, new unique micro-partitions are created and storage
consumption can grow.

## 58.4 Copy-on-Write Concept

Existing unchanged micro-partitions can remain shared while new source
or clone modifications create separate micro-partitions.

## 58.5 What is independent?

Changes to stored table data on either side do not propagate automatically. Dependencies require separate review. A fully qualified reference in a cloned pipeline can still target the original table. Logical independence of the data alone cannot prevent a test job from writing to a live system.

## 58.6 Drill — prepare a synthetic source

Use a fresh session in a dedicated permanent sandbox schema with AUTOCOMMIT enabled. Replace LAB_DB.CLONE_LAB throughout the drill with your approved sandbox database and schema. Use unique table names and update the quoted filters too. Check existing and future grants before creating anything. Run statements individually and stop on errors or unexpected results.

```sql
SELECT CURRENT_ACCOUNT(), CURRENT_ROLE(), CURRENT_WAREHOUSE();
SHOW PARAMETERS LIKE 'AUTOCOMMIT' IN SESSION;
SHOW FUTURE GRANTS IN SCHEMA LAB_DB.CLONE_LAB;
SHOW TABLES IN SCHEMA LAB_DB.CLONE_LAB;
```

Use a role with access to the parent objects, CREATE TABLE on the destination schema and an approved warehouse. Confirm the source and target names are unused. Record each successful creation for cleanup.

```sql
CREATE TABLE LAB_DB.CLONE_LAB.C58_SOURCE (
    id NUMBER NOT NULL,
    status VARCHAR
) DATA_RETENTION_TIME_IN_DAYS = 1;

INSERT INTO LAB_DB.CLONE_LAB.C58_SOURCE (id, status)
VALUES (1, 'ACTIVE'), (2, 'ACTIVE'), (3, 'ACTIVE');
```

Expect three inserted rows. Keep other writers out of the sandbox. Complete the drill within the retention window. Compute and retained storage can incur charges.

## 58.7 Drill — create a current table clone

```sql
CREATE TABLE LAB_DB.CLONE_LAB.C58_COPY
CLONE LAB_DB.CLONE_LAB.C58_SOURCE;
```

Both objects should now contain IDs 1, 2 and 3. Skip the optional container examples and continue to section 58.13.

## 58.8 Optional schema clone

Use only a preapproved synthetic schema and an unused destination. This example is independent of the table drill.

```sql
CREATE SCHEMA LAB_DB.RELEASE_REVIEW
CLONE LAB_DB.SYNTHETIC_RELEASE;
```

Inventory supported child objects and compare with the source. Check external references in views, sequences, pipes and procedures. Keep outbound integrations isolated before testing.

## 58.9 Optional database clone

Use this wider scope only when the test needs multiple related schemas. Verify the source is sanitized, the destination is unused and the operator has the required privileges.

```sql
CREATE DATABASE LAB_RELEASE_REVIEW
CLONE LAB_SYNTHETIC_SOURCE;
```

The database clone can include existing privileges on child objects. Review container access before granting USAGE. Record a separate owner, expiration and cleanup plan for this database.

## 58.10 Database Clone Use Cases

Database clones are useful for release testing, upgrade testing, ETL
validation, incident investigation, reconciliation, development,
integration testing, and recovery validation.

## 58.11 Clone Naming Standard

Use clear names such as `CUSTOMER_DEV_CLONE`,
`CUSTOMER_RECOVERY_INC12345`, `PROD_DB_RELEASE_20261006`, or
`CUSTOMER_PRE_MIGRATION`.

## 58.12 Privileges and ownership

For an individual table clone, verify SELECT on the source, CREATE TABLE in the target schema and required parent access. For database cloning, check source USAGE and account CREATE DATABASE. For schema cloning, check source access and CREATE SCHEMA on the destination database. Managed access schemas have additional grant administration rules.

| Creation choice | Access to review |
|---|---|
| New table clone without COPY GRANTS | Explicit source table grants are omitted. Applicable future grants in the destination can take effect. |
| New table clone with COPY GRANTS | Source privileges except OWNERSHIP are copied. The new table does not inherit the schema’s future grants at creation. |
| Database or schema clone using defaults | The source container’s own grants are omitted. Child objects can retain grants from the source. |

The creating role normally owns a newly cloned table. Avoid replacing existing objects during recovery. Replacement can change which object supplies copied privileges.

## 58.13 Drill — inspect the clone

```sql
SHOW TABLES IN SCHEMA LAB_DB.CLONE_LAB
  ->> SELECT "name", "kind", "owner", "retention_time"
      FROM $1 WHERE "name" IN ('C58_SOURCE', 'C58_COPY');

SHOW GRANTS ON TABLE LAB_DB.CLONE_LAB.C58_COPY;
```

Expect two table names, the intended owner and at least one day of effective retention. Stop if the copy grants access outside the approved sandbox.

## 58.14 Drill — demonstrate independent writes

```sql
UPDATE LAB_DB.CLONE_LAB.C58_COPY
SET status = NULL WHERE id = 1;

SELECT s.id, s.status AS source_status, c.status AS copy_status
FROM LAB_DB.CLONE_LAB.C58_SOURCE s
JOIN LAB_DB.CLONE_LAB.C58_COPY c ON c.id = s.id
WHERE s.status IS DISTINCT FROM c.status;
```

Expect exactly one difference, ID 1 with ACTIVE in the source and NULL in the copy. IS DISTINCT FROM detects the NULL transition that a simple inequality would miss.

## 58.15 Clone Validation Checklist

Validate row counts, business keys, schema, columns, data types, null
patterns, expected objects, permissions, application access, and data
freshness.

## 58.16 Clone and Time Travel

Zero-copy cloning becomes especially useful when combined with Time
Travel because clones can represent historical states within the
applicable retention window.

## 58.17 Optional historical clone by timestamp

Replace the placeholder with a verified timestamp including its UTC offset. Use a point after creation of the source and within its available history. Choose a unique destination.

```sql
CREATE TABLE LAB_DB.CLONE_LAB.C58_AT_TIME
CLONE LAB_DB.CLONE_LAB.C58_SOURCE
AT (TIMESTAMP => '<VERIFIED_TIMESTAMP_WITH_OFFSET>'::TIMESTAMP_TZ);
```

Record the chosen point and validate it with a historical SELECT before relying on the result. This optional clone is outside the drill cleanup list.

## 58.18 Drill — capture a committed deletion

The following statement removes only synthetic ID 2. In the same session, run the second statement immediately afterward.

```sql
DELETE FROM LAB_DB.CLONE_LAB.C58_SOURCE WHERE id = 2;
SELECT LAST_QUERY_ID() AS delete_query_id;
```

Verify one deletion and confirm the ID belongs to the DELETE in query history. Other client statements or child statements can change LAST_QUERY_ID(). Substitute the verified ID for every `<DELETE_QUERY_ID>` in the drill, retaining the single quotes.

## 58.19 Understand the statement boundary

BEFORE refers to the instant just before the referenced statement completes. Other transactions committed during its execution may already be visible. AT includes changes at the boundary. This drill uses a single autocommitted DELETE. For multi-statement transactions, verify the commit boundary and rollback status independently.

Statement IDs must refer to queries from the last 14 days. An older retained version may still be accessible by a verified timestamp. Neither option extends retention.

## 58.20 Recovery Clone Pattern

Incident → identify destructive query → create historical clone →
validate → compare with current production → identify affected records →
selectively restore.

## 58.21 Drill — preserve later valid work

Simulate a later authorized deletion, an update and a new record. Then create a historical clone at the pre-incident boundary.

```sql
DELETE FROM LAB_DB.CLONE_LAB.C58_SOURCE WHERE id = 3;
UPDATE LAB_DB.CLONE_LAB.C58_SOURCE SET status = 'VERIFIED' WHERE id = 1;
INSERT INTO LAB_DB.CLONE_LAB.C58_SOURCE (id, status) VALUES (4, 'NEW');

CREATE TABLE LAB_DB.CLONE_LAB.C58_BEFORE
CLONE LAB_DB.CLONE_LAB.C58_SOURCE
BEFORE (STATEMENT => '<DELETE_QUERY_ID>');
```

The original C58_COPY is unsuitable as a clean recovery source because its ID 1 was modified in section 58.14.

## 58.22 Drill — compare three states

```sql
SELECT 'BEFORE' AS version_label, id, status FROM LAB_DB.CLONE_LAB.C58_BEFORE
UNION ALL
SELECT 'AT', id, status FROM LAB_DB.CLONE_LAB.C58_SOURCE
  AT (STATEMENT => '<DELETE_QUERY_ID>')
UNION ALL
SELECT 'CURRENT', id, status FROM LAB_DB.CLONE_LAB.C58_SOURCE
ORDER BY 1, 2;
```

| State | Expected IDs | Interpretation |
|---|---|---|
| BEFORE | 1, 2, 3 | All three were ACTIVE. |
| AT | 1, 3 | Only ID 2 was deleted by the incident. |
| CURRENT | 1, 4 | ID 1 is VERIFIED and ID 4 is NEW. |

Both AT and CURRENT have two rows. Comparing counts alone would miss the change in identity.

## 58.23 Drill — identify candidates without writing to the source

```sql
WITH after_delete AS (
    SELECT id FROM LAB_DB.CLONE_LAB.C58_SOURCE
      AT (STATEMENT => '<DELETE_QUERY_ID>')
)
SELECT b.id, b.status
FROM LAB_DB.CLONE_LAB.C58_BEFORE b
WHERE NOT EXISTS (SELECT 1 FROM after_delete a WHERE a.id = b.id)
  AND NOT EXISTS (SELECT 1 FROM LAB_DB.CLONE_LAB.C58_SOURCE c
                  WHERE c.id = b.id)
ORDER BY b.id;
```

Expect only 2 ACTIVE. Comparing the clone against current rows alone would also return ID 3, a legitimate deletion. Keep this result as a review list. In production, validate unique non-null keys, full tenant scope, the incident manifest and later authorized removals. An absent key can still be ineligible for restoration.

## 58.24 Do Not Blindly Replace Production

A historical clone should not automatically replace the entire
production object because valid post-incident writes may exist.

## 58.25 Drill — rehearse the repair on a separate clone

Clone the current state first. Apply the one confirmed synthetic key to the rehearsal object only. Run the insert once and check that exactly one row was inserted.

```sql
CREATE TABLE LAB_DB.CLONE_LAB.C58_REHEARSAL
CLONE LAB_DB.CLONE_LAB.C58_SOURCE;

INSERT INTO LAB_DB.CLONE_LAB.C58_REHEARSAL (id, status)
SELECT b.id, b.status FROM LAB_DB.CLONE_LAB.C58_BEFORE b
WHERE b.id = 2 AND b.status = 'ACTIVE'
  AND NOT EXISTS (SELECT 1 FROM LAB_DB.CLONE_LAB.C58_REHEARSAL r
                  WHERE r.id = b.id);
```

The literal ID is specific to the drill. A live repair needs a reviewed key set, coordinated writers, explicit columns, a rollback plan and owner authorization.

## 58.26 Drill — validate the rehearsal

```sql
SELECT 'REHEARSAL' AS object_label, id, status
FROM LAB_DB.CLONE_LAB.C58_REHEARSAL
UNION ALL
SELECT 'SOURCE', id, status FROM LAB_DB.CLONE_LAB.C58_SOURCE
ORDER BY 1, 2;
```

Expect exactly five rows across the two objects. The rehearsal contains 1 VERIFIED, 2 ACTIVE and 4 NEW. The source still contains 1 VERIFIED and 4 NEW. Neither contains ID 3.

For a faulty UPDATE, compare BEFORE, AT and current values using IS DISTINCT FROM. Preserve newer changes and check intervening audit records even when the current value matches the faulty one. See section 56.31 for a worked comparison.

## 58.27 Pre-deployment comparison

Record the migration version, source object IDs, freeze point, row counts and key-level checks. Create an isolated baseline before the deployment and use a separate writable clone for testing. Protect the baseline from test jobs. A rollback that restores old data must also reconcile writes made after that baseline.

## 58.28 ETL dependencies to inspect before testing

| Component | Clone behavior and test |
|---|---|
| Table load history | Previous load history is absent. A file that was already ingested can load again. Use a controlled manifest and verify idempotency. |
| Table stages | The cloned table stage starts empty. Verify required test inputs independently. |
| Named internal stages | Inventory separately. Including them in a container clone requires INCLUDE INTERNAL STAGES. |
| External tables | Database and schema clones omit them. Identify dependent queries. |
| Tasks and alerts | When cloned with a container they start suspended. Historical schema cloning can omit tasks. Verify inventory before enabling anything. |
| Pipes | Container clones omit pipes referencing internal stages. Inspect external-stage pipes for original destinations and auto-ingest state. |
| Clustering | The clustering key can carry over while Automatic Clustering starts suspended. Account for this during performance tests. |
| Storage lifecycle policies | Verify and apply the intended policy separately. It is not automatically attached to the clone. |

Before a test run, check every fully qualified table reference and external endpoint. Use a role unable to write to live systems.

## 58.29 Choose a safe development source

Prefer a synthetic or de-identified source approved for the target environment. A clone of regulated data can expose the original values immediately through existing grants. Obtain data owner and security approval for any production-derived workspace and keep it within the authorized access boundary.

Review schema and database future grants before creation. If isolation cannot be verified, stop and use a sanitized source. Do not rely on masking the clone after granting access.

## 58.30 Validate policy references

A direct table clone can retain masking and row access policy references from the source. When the policy and table are cloned together in the same container, the reference can point to the cloned policy. A reference outside the cloned scope can continue to use the original policy.

Test an allowed role and a restricted role against synthetic fixtures. Verify visible rows and masked values under each role. A successful owner query establishes neither least privilege nor de-identification.

## 58.31 Production-to-Development Security Rule

Validate data classification, masking policies, row-access policies,
roles, network controls, environment boundaries, and compliance
requirements before exposing cloned production data.

## 58.32 Clone Environment Access

Require approval and security validation before cloning production data
into a lower-trust environment, then restrict access appropriately.

## 58.33 Clone Storage Behavior

Unchanged source and clone data can remain shared. Additional storage
grows as either side changes and creates unique micro-partitions.

## 58.34 Inspect storage ownership

Use an authorized reporting role. The following query ranks owners of retained bytes across the account. Keep object IDs because names can be reused after replacement.

```sql
SELECT id, clone_group_id, table_catalog, table_schema, table_name,
       deleted, active_bytes, time_travel_bytes, failsafe_bytes,
       retained_for_clone_bytes,
       ROUND(retained_for_clone_bytes / POWER(1024, 3), 3) AS retained_gib
FROM SNOWFLAKE.ACCOUNT_USAGE.TABLE_STORAGE_METRICS
WHERE retained_for_clone_bytes > 0
ORDER BY retained_for_clone_bytes DESC
LIMIT 100;
```

CLONE_GROUP_ID identifies the oldest ancestor. RETAINED_FOR_CLONE_BYTES can include deleted data held by clones or write-once, read-many backups. The result cannot identify every dependent object or predict savings from dropping one clone. An empty result does not rule out shared active partitions.

## 58.35 Why Dropping Source May Not Release Storage

If a clone still references shared historical partitions, dropping the
source does not necessarily release all associated storage immediately.

## 58.36 Clone Lifecycle Matters

Every clone should have an owner, purpose, creation date, expected
expiration, and cleanup responsibility.

## 58.37 Clone Sprawl

Uncontrolled clone creation creates storage complexity, security
exposure, governance problems, confusing lineage, and unnecessary object
sprawl.

## 58.38 Drill cleanup

Complete section 58.56 first. Verify the rehearsal results, account, role, exact object names and creation records against section 58.6. Stop if ownership is uncertain or another workload depends on these tables. Remove only the synthetic tables you created. Skip any statement whose creation step failed.

```sql
DROP TABLE LAB_DB.CLONE_LAB.C58_REHEARSAL;
DROP TABLE LAB_DB.CLONE_LAB.C58_BEFORE;
DROP TABLE LAB_DB.CLONE_LAB.C58_COPY;
DROP TABLE LAB_DB.CLONE_LAB.C58_SOURCE;

SHOW TABLES IN SCHEMA LAB_DB.CLONE_LAB;
```

Verify that the four live names are absent. Historical storage can remain. Optional timestamp, schema and database examples require separate inventory and approved cleanup. Never drop a whole container to remove a single test table.

## 58.39 Clone Cleanup Checklist

Confirm incident closure, production/application validation, RCA
evidence, absence of dependencies/users, retention requirements, and
owner approval.

## 58.40 Clone Naming and Tags

Where supported by governance, track owner, environment, purpose,
incident ID, expiration date, and cost center.

## 58.41 Clone Cost Model

Initial clones minimize physical duplication. As source and clone
diverge, unique micro-partitions increase storage. Query and
modification compute is billed normally.

## 58.42 Clone Compute Cost

Zero-copy refers to storage creation behavior, not zero compute cost.

## 58.43 Clone Performance Testing

Performance depends on warehouse size, cache state, concurrency, query
history, data changes, cluster behavior, and configuration. A clone
alone does not reproduce the entire production workload.

## 58.44 Query optimization tests

Use a representative, approved dataset and an isolated warehouse. Compare output correctness first. Record warehouse size, cache state, concurrent queries, bytes scanned, partition pruning, spill, elapsed time and credits per successful run. Test more than one sample before recommending a production change.

## 58.45 Schema migration testing

Use the smallest approved clone scope that contains all dependencies. Apply migrations only to the test target. Verify column types, defaults, constraints, views, policy bindings and application compatibility. Rehearse rollback and a second migration run to expose non-repeatable steps.

## 58.46 Clone for Release Validation

A release workflow can create a production-like clone, deploy schema
changes, run integration/validation tests, approve or reject the
release, then remove the temporary clone.

## 58.47 Preserve the investigation state

When an incident affects a single table, capture the current table separately from its pre-incident version. Record each capture time and query ID. If the table is still changing, the current clone reflects only the capture boundary. Preserve later changes through a separate audit trail or replayable source.

## 58.48 Preserve Incident Evidence

An incident clone can preserve current production state for
investigation and RCA before remediation changes the environment.

## 58.49 Choose a current or historical clone

| Need | Point to select | Evidence |
|---|---|---|
| Test proposed changes | Current approved snapshot | Snapshot time and expected input |
| Preserve the damaged state | Current snapshot before repair | Capture time and job checkpoints |
| Recover a committed statement | BEFORE the verified statement | Query ID, commit scope and affected keys |
| Reconstruct an earlier consistent point | AT an explicit timestamp | UTC boundary and object availability |

Select the required recovery point on the original object when creating the clone. Record that boundary separately from the new clone’s creation time.

## 58.50 Check retention for every required object

A historical clone must be within the source’s available history and after its creation. A required child table with a shorter retention window can prevent a schema or database clone. IGNORE TABLES WITH INSUFFICIENT DATA RETENTION permits omissions. Use it only for explicitly accepted partial recovery and reconcile the resulting inventory. A successful statement alone cannot establish complete coverage.

## 58.51 Clone and Fail-safe

Customers cannot create normal historical clones directly from Fail-safe
data. Once Time Travel expires, historical cloning may no longer be
customer-controlled.

## 58.52 Clone and Replication

Cloning creates fast logical copies using Snowflake storage semantics.
Replication creates recovery copies in another supported target. They
solve different problems.

## 58.53 Clone Is Not Backup

A clone is useful for recovery but is not automatically an independent
backup. It remains within the Snowflake platform and initially shares
underlying storage.

## 58.54 Clone Is Not High Availability

Cloning does not provide application failover, traffic routing, region
failover, account failover, or cross-cloud availability.

## 58.55 Clone Is Not Data Masking

`CLONE != MASK`. Security review is mandatory for production clones.

## 58.56 Drill — verify grants before cleanup

```sql
SHOW GRANTS ON TABLE LAB_DB.CLONE_LAB.C58_COPY;
SHOW GRANTS ON TABLE LAB_DB.CLONE_LAB.C58_BEFORE;
SHOW GRANTS ON TABLE LAB_DB.CLONE_LAB.C58_REHEARSAL;
SHOW FUTURE GRANTS IN SCHEMA LAB_DB.CLONE_LAB;
```

Compare the recorded owner and grantees with the intended role list. Check parent USAGE, inherited roles and effective access, including database-level future grants. For managed access schemas, coordinate changes with the schema owner or authorized grants administrator. Record unexpected permissions before returning to section 58.38.

## 58.57 Clone Production Runbook

1.  Define clone purpose.
2.  Identify source object.
3.  Choose current vs. historical clone.
4.  Validate Time Travel if historical.
5.  Review sensitive-data classification.
6.  Determine target environment.
7.  Review roles.
8.  Create clone.
9.  Validate structure.
10. Validate row counts.
11. Validate business data.
12. Validate security policies.
13. Validate grants.
14. Record owner/purpose.
15. Set expiration.
16. Use clone.
17. Monitor storage/compute.
18. Complete validation/incident.
19. Capture evidence.
20. Drop clone when approved.

## 58.58 Recovery Clone Runbook

Detect corruption → stop faulty process → identify destructive query →
capture query ID → create historical clone → validate → compare
current/historical state → determine exact damage → selectively restore
→ validate application → monitor → RCA → cleanup clone.

## 58.59 Clone Troubleshooting --- Historical Data Unavailable

Check Time Travel expiration, query ID, source object, lifecycle
changes, timestamp, and privileges.

## 58.60 Clone Troubleshooting --- Permission Error

Check source privileges, target database/schema privileges, ownership
requirements, role hierarchy, and managed-access configuration. Avoid
broad administrative grants as a shortcut.

## 58.61 Clone Troubleshooting --- Unexpected Data

Verify current vs. historical clone, query ID, timestamp/time zone,
source object, multi-object impact, and writes surrounding the selected
recovery point.

## 58.62 Investigate growth within a clone family

Use the group ID from section 58.34 or a verified source inventory. Replace the sample number. Include dropped versions to avoid losing the original owner from the analysis.

```sql
SET family_id = 12345;

SELECT id, clone_group_id, table_catalog, table_schema, table_name,
       deleted, table_created, table_dropped,
       active_bytes, time_travel_bytes, failsafe_bytes, retained_for_clone_bytes
FROM SNOWFLAKE.ACCOUNT_USAGE.TABLE_STORAGE_METRICS
WHERE clone_group_id = $family_id
ORDER BY table_created, id;
```

Compare observations over time. Distinguish newly owned active partitions from retained history. The view can lag by 90 minutes. Match changes with load records, large rewrites, backup retention and clone expiration dates. See [Chapter 53](53-snowflake-storage-cost-analysis.md) for billing reconciliation.

## 58.63 Clone Inventory Review

Inventory database/schema/table clones, owner, purpose, creation date,
last use, expiration, and sensitive-data classification.

## 58.64 Weekly SRE/DBRE Clone Review

Review new production clones, incident clones, development clones,
expired clones, clone-retained storage, unowned clones, sensitive-data
exposure, unexpected grants, and large clone workloads.

## 58.65 Production Clone Governance Matrix

Use clones for incident recovery, release testing, conditional
development, performance testing, and temporary analysis with
appropriate controls. Do not treat clones as backup replacement or
cross-region DR.

## 58.66 Clone Ownership Standard

Every clone should identify owner, purpose, source, creation date,
deletion date, sensitive-data classification, and allowed roles.

## 58.67 Clone Automation

Clone creation and cleanup can be automated through CI/CD, Terraform,
Snowflake CLI, Python, scheduled governance, and incident tooling.
Automation must include cleanup.

## 58.68 Clone expiration policy

Set a review date when a clone is created. For a release clone, use the end of the agreed rollback window. For an incident clone, require recovery validation and evidence release. Automation should report unknown owners, dependencies and holds for manual review. Age alone is insufficient permission to delete.

## 58.69 Production scenario — reconcile a faulty MERGE

A deployment touched multiple tenants when the intended scope covered one. Contain the faulty writer and preserve the job manifest, query ID, commit time and subsequent change log. In the approved recovery boundary, capture the pre-change version, the state at the committed change and the current state.

| Difference across the incident boundary | Review before applying any fix |
|---|---|
| Key existed before and disappeared at the boundary | Confirm it was removed in error and remains eligible after subsequent events. |
| Key first appeared at the boundary | Verify its origin and downstream use before considering removal. |
| Same key, different values | Compare each changed field with later writes and business rules. |
| Duplicate or incomplete key | Isolate the conflict for the owner. |

Use the full tenant and record key. Reconcile valid later activity, including authorized erasure requests. Rehearse on a fresh current-state clone. Compare per-tenant counts, business totals and application reads while keeping sensitive values out of tickets.

Coordinate writers, repeat conflict checks and apply an approved bounded repair with rollback criteria. Validate downstream replay and restart from a verified checkpoint. Retain evidence until the incident owner approves cleanup.

## 58.70 Clone Maturity Model

Maturity progresses from ad-hoc clones → controlled creation → governed
naming/ownership/security/expiration → automated lifecycle → integrated
recovery, release validation, incident response, security governance,
cost monitoring, and cleanup.

## 58.71 Common Zero-Copy Cloning Mistakes

Avoid assuming zero-copy means zero storage forever, treating clones as
independent backup, exposing production data insecurely, ignoring
PII/PHI, leaving clones indefinitely, failing to assign owners, ignoring
retained storage, blindly replacing production, losing post-incident
writes, using wrong timestamps/query IDs, assuming clones reproduce full
production performance, ignoring permissions, substituting clones for
DR, or failing to clean up incident clones.

## 58.72 Production Standards

Use fully qualified names, define purpose and owner, standardize
naming/tags, review sensitive-data exposure, restrict access, use
historical clones for recovery validation, preserve current state when
required, validate before restoration, restore selectively, preserve
legitimate writes, track clone age/storage, define expiration, automate
cleanup, and never treat clones as the only backup or DR strategy.

## 58.73 SRE/DBRE Clone Checklist

Verify source/target, purpose, owner, current/historical decision, query
ID/timestamp/time zone, Time Travel availability, data classification,
target approval, access restrictions, clone creation, row/business
validation, policies/grants, expiration, storage/compute monitoring,
recovery/application validation, RCA evidence, and cleanup approval.

## 58.74 Operational Decision Tree

Determine why a copy is needed. For recovery, decide current
vs. historical and use `AT`/`BEFORE` as appropriate. For testing, create
a current clone. For development, complete security approval first.
Validate every clone, set expiration, monitor, and clean up.

## 58.75 Key Takeaways

1.  Zero-copy cloning primarily creates metadata references instead of
    immediately copying all data.
2.  Source and clone can initially share immutable micro-partitions.
3.  Zero-copy does not mean zero storage forever.
4.  Storage grows as objects diverge.
5.  Clones are logically independent.
6.  Supported tables, schemas, and databases can be cloned.
7.  Fully qualified names reduce mistakes.
8.  Clones are useful for testing, migrations, recovery, and
    investigations.
9.  Time Travel plus cloning is a powerful recovery combination.
10. `BEFORE (STATEMENT => ...)` is especially useful for
    destructive-query recovery.
11. Validate recovery clones before restoration.
12. Do not blindly replace production.
13. Preserve legitimate post-incident writes.
14. Production clones contain real production data.
15. Cloning does not mask sensitive information.
16. Review security before lower-environment use.
17. Monitor clone-retained storage.
18. Dropping a source may not immediately release shared storage.
19. Govern clone lifecycle and cleanup.
20. Zero-copy does not eliminate compute cost.
21. Clones do not reproduce every production performance characteristic.
22. Clones are not independent backup.
23. Clones are not DR.
24. Clones are not HA.
25. Every production clone needs an owner, purpose, security review, and
    expiration plan.

## 58.76 Chapter Completion Checklist

After completing this chapter, you should be able to explain zero-copy
cloning and copy-on-write behavior; create table, schema, database,
current, and historical clones; validate clone data and access; use
clones for DELETE/UPDATE recovery, migrations, ETL/release testing, and
incident investigation; preserve post-incident writes; understand
security and storage implications; monitor clone-retained storage;
establish naming, ownership, expiration, automation, and cleanup;
troubleshoot historical/permission/storage issues; execute
clone/recovery runbooks; and explain why cloning is not backup, HA, or
DR.

### Snowflake documentation

- [Clone syntax and limitations](https://docs.snowflake.com/en/sql-reference/sql/create-clone)
- [Table creation and COPY GRANTS](https://docs.snowflake.com/en/sql-reference/sql/create-table)
- [Historical boundaries](https://docs.snowflake.com/en/sql-reference/constructs/at-before)
- [Table storage metrics](https://docs.snowflake.com/en/sql-reference/account-usage/table_storage_metrics)
- [Grant inventory](https://docs.snowflake.com/en/sql-reference/sql/show-grants)
- [Database creation](https://docs.snowflake.com/en/sql-reference/sql/create-database)
- [Schema creation](https://docs.snowflake.com/en/sql-reference/sql/create-schema)
- [Last query ID](https://docs.snowflake.com/en/sql-reference/functions/last_query_id)
- [Cloning considerations](https://docs.snowflake.com/en/user-guide/object-clone)
- [Time Travel](https://docs.snowflake.com/en/user-guide/data-time-travel)
- [Storage costs](https://docs.snowflake.com/en/user-guide/cost-understanding-data-storage)

Next up is [Chapter 59 — Snowflake Backup & Recovery Strategies](59-snowflake-backup-recovery-strategies.md).
