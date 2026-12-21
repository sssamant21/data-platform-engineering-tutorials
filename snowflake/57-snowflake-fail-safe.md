# Chapter 57 — Snowflake Fail-safe

## 57.1 Overview

**During a data-loss incident**, contain the faulty process, preserve evidence and verify the last known good state. Start with sections 57.31–57.35 for triage and escalation. Use section 57.43 to coordinate recovery.

Snowflake Fail-safe is a last resort for eligible permanent data after Time Travel. Only Snowflake can attempt recovery. The outcome, recovery point and completion time are uncertain. Design critical services around tested recovery paths that your team can operate.

**Review status** — Technical, editorial and static SQL review completed. Live execution and recovery remain untested.

Use a dedicated session with an approved reporting warehouse and access to the required metadata views. The SQL examples read metadata or synthetic values and set session options. They do not create copies, change production records or open a support case. Reporting queries can incur compute charges.

## 57.2 What Fail-safe Is

Fail-safe is an additional data-recovery period maintained by Snowflake
for eligible permanent objects after Time Travel expires. Customers
cannot directly query Fail-safe data.

## 57.3 Duration and eligibility

The Fail-safe period lasts seven days for eligible permanent Snowflake tables after their applicable Time Travel period. It applies to historical data. A live table can contain active data while older versions of some partitions are in Fail-safe.

Detection time does not start the seven-day clock. A long-running Time Travel query can delay the transition. Shared partitions can also affect when bytes move through the lifecycle. Treat timeline calculations as triage estimates and escalate without waiting for a calculated expiry.

## 57.4 Which settings matter?

The Fail-safe duration is fixed. For permanent tables, determine the effective Time Travel window from the greater of DATA_RETENTION_TIME_IN_DAYS and the account minimum MIN_DATA_RETENTION_TIME_IN_DAYS. The minimum does not extend transient or temporary tables.

```sql
ALTER SESSION SET TIMEZONE = 'UTC';
SHOW TABLES HISTORY LIKE 'CUSTOMER' IN SCHEMA LAB_DB.RECOVERY;
SHOW PARAMETERS LIKE 'MIN_DATA_RETENTION_TIME_IN_DAYS' IN ACCOUNT;
```

Replace the example database, schema and table with verified identifiers. Inspect kind, retention_time, created_on and dropped_on. For a replaced table, find the version that existed during the event. Compare current settings with the historical change record. A missing object in a role-limited result does not establish expiry.

## 57.5 Work through the timeline

Suppose a committed DELETE affects a permanent table at 10:00 UTC on June 1. Assume one day of effective Time Travel and no delayed transitions.

| Approximate point | Operational implication |
|---|---|
| June 1 at 10:00 | Record the statement ID and verify the pre-change state. |
| June 2 at 10:00 | The affected history reaches the nominal end of Time Travel. Check independent copies and escalate if necessary. |
| June 9 at 10:00 | The nominal seven-day Fail-safe period has elapsed. Continue with independent recovery sources. |

These dates describe one set of changed records. They cannot establish whether Support can retrieve a requested version. The team should act at detection, even when the elapsed time is uncertain.

## 57.6 Choose the recovery path

| Evidence | Next action |
|---|---|
| Eligible history is accessible | Use [Chapter 56](56-snowflake-time-travel.md) to preserve the historical state and reconcile changes. |
| A verified backup or replayable source meets the target | Restore or replay in an isolated workspace and validate. |
| Critical permanent data is beyond self-service recovery | Request a Fail-safe assessment from Snowflake Support and document other attempts. |
| Transient or temporary history has expired | Use independent backups, source replay or a tested rebuild. |
| Permission, time zone or object identity is uncertain | Resolve the access or identification issue before declaring history expired. |

## 57.7 Why Fail-safe Exists

Fail-safe provides an additional recovery layer for exceptional
situations where critical historical data is no longer available through
Time Travel.

## 57.8 Fail-safe Is Not for Routine Recovery

Normal operational recovery should use Time Travel, recovery clones, and
selective restoration. Fail-safe should remain a last resort.

## 57.9 Customer Cannot Query Fail-safe

There is no normal SQL interface for customers to query Fail-safe
historical data.

## 57.10 Customer Cannot Clone Fail-safe Data

Historical cloning is a Time Travel capability. Fail-safe does not
provide a customer SQL command to clone its historical state.

## 57.11 Customer Cannot UNDROP Through Fail-safe

`UNDROP` operates through Time Travel capabilities. Once outside that
recovery window, normal customer-controlled `UNDROP` is unavailable.

## 57.12 Permanent table protection

For standard permanent tables, Standard Edition supports zero or one day of Time Travel. Enterprise Edition and higher support zero through 90 days. An effective zero-day setting removes the normal self-service window. Eligible permanent data still has the fixed Fail-safe period.

## 57.13 Transient Tables

Transient tables do not have Fail-safe protection. Do not use them for
critical production data solely to reduce storage cost without a
recovery-impact review.

## 57.14 Temporary tables

Temporary tables have zero or one day of Time Travel, bounded by their session lifetime. Dropping the table or ending the session ends that protection. No Fail-safe period follows. Preserve needed results through an approved durable process before the session closes.

## 57.15 Choose the table type from recovery requirements

For rebuildable data, establish which source can reproduce it, how far back that source goes and how long a full rebuild takes. A two-hour rebuild fails a 30-minute recovery objective even if every record is reproducible. Test the full sequence, including application validation, before approving reduced protection.

## 57.16 Why Teams Use Transient Tables

Appropriate uses include staging data, intermediate ETL data,
rebuildable datasets, temporary transformations, and short-lived
pipelines.

## 57.17 When Transient Tables Become Dangerous

Avoid using transient storage blindly for authoritative customer data,
critical transaction history, regulatory records, production master
data, or irreplaceable source data.

## 57.18 Separate storage evidence from recovery evidence

Use daily account averages to measure trends and current table metrics to locate owners. These figures overlap. FAILSAFE_BYTES measures retained storage. It cannot identify which rows survived, prove a particular snapshot exists or authorize a restore. Never delay escalation while waiting for a storage report.

## 57.19 Inspect versions that own Fail-safe bytes

```sql
SELECT id, clone_group_id, table_catalog, table_schema, table_name,
       deleted, is_transient, table_dropped, table_entered_failsafe,
       active_bytes, time_travel_bytes, failsafe_bytes, retained_for_clone_bytes
FROM SNOWFLAKE.ACCOUNT_USAGE.TABLE_STORAGE_METRICS
WHERE failsafe_bytes > 0
ORDER BY failsafe_bytes DESC
LIMIT 100;
```

This view can lag by 90 minutes. Dropped versions can have NULL names or other missing metadata. Retain the ID and use recorded inventory to resolve the owner. TABLE_ENTERED_FAILSAFE concerns dropped tables. It cannot date individual row changes on a live table. For transient tables this field can mark Time Travel expiry even though no Fail-safe exists.

## 57.20 Measure account growth in GiB

Use a UTC session. The exclusive end date is midnight at least three hours ago to accommodate the account and database history views. Run this setup before section 57.28.

```sql
ALTER SESSION SET TIMEZONE = 'UTC';
SET report_end = TO_DATE(DATEADD(hour, -3, CURRENT_TIMESTAMP()));

WITH daily AS (
    SELECT usage_date, failsafe_bytes
    FROM SNOWFLAKE.ACCOUNT_USAGE.STORAGE_USAGE
    WHERE usage_date >= DATEADD(day, -31, $report_end)
      AND usage_date < $report_end
)
SELECT d.usage_date,
       ROUND(d.failsafe_bytes / POWER(1024, 3), 2) AS failsafe_gib,
       ROUND((d.failsafe_bytes - p.failsafe_bytes) / POWER(1024, 3), 2)
           AS change_gib
FROM daily d
LEFT JOIN daily p ON p.usage_date = DATEADD(day, -1, d.usage_date)
WHERE d.usage_date >= DATEADD(day, -30, $report_end)
ORDER BY d.usage_date DESC;
```

STORAGE_USAGE reports daily averages and can lag by two hours. A date gap leaves the following change unknown. Check missing dates separately. Dividing bytes by 1,024³ yields GiB. For currency reconciliation and other storage tiers, use [Chapter 53](53-snowflake-storage-cost-analysis.md).

## 57.21 Why Fail-safe Storage Can Grow

Large tables, high DELETE/UPDATE volume, large MERGE operations, table
replacements, full reloads, and high data churn can increase historical
storage.

## 57.22 High-churn example

A table has 500 GiB of active data. Suppose a daily job replaces 100 GiB of distinct compressed partitions per run. With stable churn, no shared references and seven complete cohorts in Fail-safe, those cohorts account for roughly 700 GiB. A change to the job reaches Fail-safe only after the applicable history ages through Time Travel. Use observed bytes to validate this simplified estimate.

## 57.23 Fail-safe and DELETE

A large DELETE does not necessarily release physical historical storage
immediately because deleted data can remain retained through applicable
recovery lifecycle periods.

## 57.24 Fail-safe and DROP

Dropping a permanent table does not necessarily create an immediate
equivalent storage reduction because historical data may remain
protected during its recovery lifecycle.

## 57.25 Fail-safe and Table Replacement

Repeated `CREATE OR REPLACE`, large CTAS replacements, full reloads, and
refresh patterns can contribute to historical storage.

## 57.26 Cloning and retained bytes

A clone can preserve a reference to an older partition. For example, a transient clone of a permanent table can delay the shared bytes entering Fail-safe after the source is dropped. RETAINED_FOR_CLONE_BYTES can also include references from write-once, read-many backups. Check the clone group and protected backup inventory before assigning cause. Do not remove a dependency to accelerate storage release during an incident.

## 57.27 Fail-safe Cost Investigation

Identify high-consuming tables, compare active size, inspect churn,
review recent DELETE/MERGE/replacement operations, examine clone
relationships, and determine whether the storage lifecycle is expected.

## 57.28 Rank databases by seven-day change

Compare daily averages seven calendar days apart using database IDs. Run section 57.20 first. Database history can lag by three hours.

```sql
WITH samples AS (
    SELECT usage_date, database_id, database_name, average_failsafe_bytes
    FROM SNOWFLAKE.ACCOUNT_USAGE.DATABASE_STORAGE_USAGE_HISTORY
    WHERE usage_date IN (DATEADD(day, -1, $report_end),
                         DATEADD(day, -8, $report_end))
), recent AS (
    SELECT * FROM samples WHERE usage_date = DATEADD(day, -1, $report_end)
), prior_week AS (
    SELECT * FROM samples WHERE usage_date = DATEADD(day, -8, $report_end)
)
SELECT COALESCE(r.database_id, p.database_id) AS database_id,
       COALESCE(r.database_name, p.database_name) AS database_name,
       ROUND(p.average_failsafe_bytes / POWER(1024, 3), 2) AS prior_gib,
       ROUND(r.average_failsafe_bytes / POWER(1024, 3), 2) AS recent_gib,
       ROUND((r.average_failsafe_bytes - p.average_failsafe_bytes)
             / POWER(1024, 3), 2) AS change_gib
FROM recent r FULL OUTER JOIN prior_week p ON p.database_id = r.database_id
ORDER BY change_gib DESC NULLS LAST;
```

Investigate missing endpoints separately for new, retired or missing databases. Compare the largest changes with prior table snapshots. A table that ranks first today may have been equally large last week.

## 57.29 Fail-safe Storage Is Not Necessarily Waste

High Fail-safe storage may represent expected historical protection.
Investigate what changed, how much changed, when it changed, and whether
the storage trend matches the expected lifecycle.

## 57.30 Fail-safe Recovery Scenario

If critical data loss is discovered after the Time Travel window
expires, evaluate whether the affected permanent object may still be
eligible for Fail-safe recovery.

## 57.31 Preserve the incident timeline

Stop the faulty producer where authorized. Record the account, region, affected object IDs, last known good point, discovery time, business impact and pipeline checkpoints. Use UTC and retain the original time zone. Preserve subsequent valid writes.

The example searches a 30-minute window centered on a simulated event nine days ago. Replace the variable with the incident time from the application logs. Narrow busy windows or filter by a known query ID.

```sql
ALTER SESSION SET TIMEZONE = 'UTC';
SET incident_time = DATEADD(day, -9, CURRENT_TIMESTAMP());

SELECT query_id, transaction_id, query_type, start_time, end_time,
       execution_status, warehouse_name, rows_inserted, rows_updated, rows_deleted
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE start_time < DATEADD(minute, 15, $incident_time)
  AND end_time >= DATEADD(minute, -15, $incident_time)
ORDER BY start_time
LIMIT 200;
```

Query History can lag by 45 minutes. Capture query IDs from application logs when needed. A completed statement can be part of a transaction that later rolled back. Confirm commit status, affected object and predicate in a restricted investigation. Keep raw query text and personal data out of shared incident notes.

## 57.32 Verify Time Travel and independent recovery paths

1. Resolve the exact object version and distinguish an access error from missing history. Check effective retention at the time of the incident.
2. For a committed data change, test the verified BEFORE boundary. It refers to just before statement completion and can include concurrent commits. Query ID references have a 14-day limit even if the table retains longer history. Use a verified offset-aware timestamp for older retained data.
3. For a dropped object, verify the original parent, drop time and name reuse before considering UNDROP. Record the result of the eligibility check without performing a speculative restore.
4. Check existing Snowflake Backups, previously preserved clones and authoritative replay sources. Confirm the point, completeness, access and rebuild time for each. A fresh clone of current data cannot recover history already outside Time Travel.

Document why each attempted path failed or cannot meet the recovery need. Escalate as soon as critical permanent data appears beyond self-service recovery. Continue evaluating alternatives in parallel.

## 57.33 Do Not Wait During a Recovery Incident

If Time Travel is unavailable and critical data is affected, escalate
promptly because the recovery opportunity is finite.

## 57.34 Contact Snowflake Support

Provide account/region information, affected objects, approximate incident time, query ID, data-loss type, retention, business impact, requested recovery point, severity, and contacts. Preserve the current state and avoid additional destructive DDL/DML while coordinating with the incident commander and Snowflake Support. Do not send credentials, private keys, or patient/customer records in a support ticket.

## 57.35 Example Support request

> **Subject** — Urgent assessment of possible Fail-safe recovery for incident INC-12345
>
> A committed deletion affected [account and region], [fully qualified object and ID], at [UTC time]. The affected table was permanent with [N] days of effective Time Travel. We discovered the incident at [UTC time]. The impact is [affected workflow and service impact].
>
> We need the state immediately before [query ID or verified UTC boundary]. The historical read returned [sanitized result]. We tested [backup, clone or replay options] and found [specific limitation]. We stopped the faulty job and preserved [current-state reference].
>
> Please assess whether any eligible data can be recovered, confirm the available recovery scope and advise on preservation steps. Our incident lead is [approved contact]. Our next operational decision is due at [UTC time].

Use the approved support channel. Include a severity consistent with actual impact. Do not attach credentials, record-level exports or sensitive literals.

## 57.36 Communicate uncertainty

Example status update for stakeholders

> The affected pipeline is paused. The requested state is outside the verified Time Travel window. We have asked Snowflake Support to assess recovery and are testing source replay in parallel. Recovery scope and timing remain unconfirmed. Our next update is due at [UTC time].

Use this wording only after confirming each action. If a case has not been opened, state who is preparing it.

## 57.37 Recovery time

Snowflake describes recovery as potentially taking several hours to several days. That range provides planning context only. Set a decision deadline for degraded service, replay or alternate processing based on the business recovery objective. Do not wait for a Support estimate before preparing continuity options.

## 57.38 Application Continuity During Fail-safe Recovery

Evaluate whether applications can operate without the affected data,
whether reads can use another dataset, whether writes are safe, whether
pipelines should stop, and whether source replay or temporary recovery
datasets are possible.

## 57.39 Preserve current production state

If the affected table still exists, use an approved isolated current-state clone or backup where appropriate. Record its creation time, source object ID, owner and access controls. Preserve job manifests, audit evidence and change-stream checkpoints independently. For a dropped table, preserve surviving sources and any replacement object.

A current-state copy protects legitimate changes made after the incident. Keep it separate from recovered historical data. Verify access restrictions before exposing either workspace. See [Chapter 58](58-snowflake-zero-copy-cloning.md) for clone behavior.

## 57.40 Why Current-State Preservation Matters

Historical recovery may predate legitimate post-incident changes. The
objective is to reconcile recovered historical data with valid current
changes, not blindly replace production.

## 57.41 Reconcile historical and current data

Build a reviewed list of affected business keys from statement evidence, source audit logs or batch manifests. Use the full key, including tenant or source identifiers. A missing current row alone cannot distinguish an accidental deletion from a later authorized removal.

| Evidence | Disposition |
|---|---|
| Confirmed incident key, missing now, no later authorized deletion | Candidate for reviewed restoration |
| Current record exists with newer valid values | Preserve the current version |
| Later authorized deletion or erasure request | Exclude from restoration |
| Duplicate, disputed or incomplete identity | Hold for owner review |
| Historical record outside the incident scope | Exclude from this repair |

Before applying a reviewed change, coordinate writers and repeat the conflict check. Validate the result in a controlled transaction with explicit rollback criteria. Reconcile downstream events and replay checkpoints before restarting.

## 57.42 Validate Recovered Data

Validate the object, recovery point, row count, business keys, critical
records, schema, data types, null patterns, duplicate risk, and
application expectations.

## 57.43 Fail-safe recovery runbook

| Phase | Lead | Action and exit criterion |
|---|---|---|
| Contain | Incident commander and workload owner | Stop the faulty path, identify impacted services and preserve subsequent valid work. |
| Assess | DBRE/SRE | Identify the exact version and commit boundary. Record Time Travel and independent recovery results. |
| Escalate | Authorized Support contact | Request assessment promptly for eligible loss. Record the case ID and next update. |
| Maintain service | Application and data owners | Select safe degraded operation or replay. Track backlog and freshness. |
| Evaluate outcome | Recovery lead | Record what Support can supply, if anything. Isolate recovered data and confirm its point and scope. |
| Reconcile | Data owner and DBRE/SRE | Approve eligible keys, preserve newer changes, verify values and test rollback. |
| Resume | Workload owner | Restart from a verified checkpoint. Confirm correct outputs and no duplicate delivery. |
| Close | Incident commander | Record remaining loss, measured recovery time, owner sign-off and prevention actions. |

**If recovery is partial or unavailable**, keep unresolved keys separate. Rebuild from a verified source where possible. Quantify missing intervals and business impact, notify the responsible owners and document any accepted gap. A closed Support case alone cannot establish service recovery.

## 57.44 Fail-safe Incident Checklist

Validate that the faulty workload is stopped, affected objects/query
IDs/timestamps are captured, Time Travel and alternate recovery paths
are evaluated, current state is preserved, Support is engaged,
application continuity is addressed, recovered data is validated,
reconciliation is complete, and RCA is initiated.

## 57.45 Fail-safe Troubleshooting Decision Tree

Start with Time Travel. If unavailable, determine object type and
possible Fail-safe eligibility. If Fail-safe may apply, engage Support
promptly; otherwise evaluate alternate recovery sources.

## 57.46 Recovery point objective (RPO)

RPO is the maximum acceptable data loss expressed in time. For a 15-minute RPO and a failure at 14:00 UTC, the team needs a verified consistent state at 13:45 UTC or later, before corruption. A 13:30 backup alone misses the target. Determine whether replay can close the gap.

## 57.47 Recovery time objective (RTO)

RTO is the target time to restore the required service. A two-hour target from a 14:00 UTC outage means recovery and service validation by 16:00 UTC. Include decision time, restore, reconciliation and application checks in the drill. A pending best-effort assessment cannot establish that the service will meet this objective.

## 57.48 Fail-safe Is Not Disaster Recovery

Disaster recovery addresses broader
region/account/application/network/identity failures. Fail-safe
addresses exceptional historical data recovery.

## 57.49 Replication and logical corruption

A replica can receive the same faulty change. Check the last successful refresh, source commit boundary and destination contents before using a replica for recovery. Coordinate any refresh hold or failover with the DR owner. Preserve a verified clean point when available.

## 57.50 Fail-safe Is Not High Availability

High availability maintains service during failures. Fail-safe provides
exceptional historical data recovery.

## 57.51 Recovery Defense in Depth

A mature architecture combines application controls, transaction safety,
Time Travel, recovery clones, replication/DR, and Fail-safe.

## 57.52 Preventing the Need for Fail-safe

Improve incident detection, data-quality monitoring, pipeline alerts,
retention policies, change management, destructive SQL controls,
recovery drills, and query auditing.

## 57.53 Alert on Large Data Changes

Monitor mass DELETE, large UPDATE, unexpected MERGE, TRUNCATE, DROP,
CREATE OR REPLACE, and abnormal row-count changes so incidents remain
within the Time Travel window.

## 57.54 Destructive Change Controls

Use restricted DML/DROP privileges, peer-reviewed deployments, change
windows, validation, pipeline safeguards, row-count sanity checks, and
dry-run validation.

## 57.55 Example pipeline safety check

Suppose an approved batch manifest lists 48,000 keys while a dry run identifies 4.8 million. The candidate count is 100 times the expected volume. Block the write and check tenant filters, join cardinality and manifest version. Even equal counts require a key-level comparison. Recheck against the same consistent input before committing.

## 57.56 Set a detection target inside Time Travel

For a 24-hour effective window, suppose detection takes 4 hours, investigation 3 hours and preserving a verified recovery point 2 hours. The team has used 9 hours, leaving 15 hours of nominal margin. Measure this from the destructive change. Include weekend coverage, alert routing delays and on-call handoffs in the drill.

## 57.57 Fail-safe Storage Optimization

Investigate unnecessary churn, full reloads, excessive updates,
DELETE/INSERT cycles, poor CDC design, table replacement, and clone
lifecycle before weakening recovery protection.

## 57.58 Full Reload vs. Incremental Processing

Full reloads can create greater historical churn. Incremental processing
changes only affected data and may reduce historical storage, depending
on workload design.

## 57.59 Monitor Storage Trend

Track whether Fail-safe storage is increasing, which tables are
responsible, whether recent bulk operations explain the trend, and
whether storage declines according to lifecycle expectations.

## 57.60 Fail-safe Cost Review

Monthly reviews should cover top Fail-safe consumers, storage trends,
large DML operations, full reloads, object classification, recovery
requirements, Time Travel configuration, clone-retained storage, and
anomalies.

## 57.61 Production Object Classification

Classify objects by criticality and rebuild capability. Critical
authoritative data generally requires stronger durable recovery
protection than rebuildable staging data.

## 57.62 Fail-safe Governance Standard

Document which data requires permanent storage, which may be transient,
the source of truth, rebuild time, RPO/RTO, and available recovery
mechanisms.

## 57.63 Tabletop drill and read-only reconciliation exercise

Use a synthetic incident. Draft the escalation using section 57.35 without sending it. Assign a lead for continuity and simulate both a partial recovery and an unavailable recovery. Never cause production data loss or wait for retention to expire to test Fail-safe.

The following fixture assumes one tenant, unique record IDs and a reviewed history of later deletions. It classifies four historical keys without writing data.

```sql
WITH recovered AS (
    SELECT column1 AS record_id FROM VALUES (101), (102), (103), (104)
), incident_keys AS (
    SELECT column1 AS record_id FROM VALUES (101), (102), (103)
), current_keys AS (
    SELECT 102 AS record_id
), later_deletions AS (
    SELECT 103 AS record_id
)
SELECT r.record_id,
       CASE WHEN i.record_id IS NULL THEN 'OUTSIDE SCOPE'
            WHEN d.record_id IS NOT NULL THEN 'EXCLUDE DELETION'
            WHEN c.record_id IS NOT NULL THEN 'KEEP CURRENT'
            ELSE 'REVIEW FOR RESTORE' END AS disposition
FROM recovered r
LEFT JOIN incident_keys i ON i.record_id = r.record_id
LEFT JOIN current_keys c ON c.record_id = r.record_id
LEFT JOIN later_deletions d ON d.record_id = r.record_id
ORDER BY r.record_id;
```

Expect 101 as the only review candidate, 102 preserved, 103 excluded after a later deletion and 104 outside scope. A real workflow must also detect duplicates, verify authoritative source evidence and check concurrent writes. Do not convert this classification directly into an INSERT.

Pass the exercise only when responders document the chosen recovery point, correct four dispositions, contingency plan, elapsed decision time and unresolved gaps. Record live Support recovery as untested.

## 57.64 Incident evidence template

| Field | Capture |
|---|---|
| Identity | Incident ID, account, region, database, schema, object name, object ID and type |
| Timeline | UTC change, detection, containment, last known good state and next decision |
| Evidence | Query and transaction IDs, job run, effective retention, sanitized errors |
| Alternatives | Backup dates, clean replica point, replay range, estimated rebuild time |
| Preservation | Isolated copy, checkpoint, access owner and cleanup date |
| Escalation | Severity, case ID, authorized contact, next update |
| Validation | Recovered scope, excluded keys, conflicts, residual loss and owner approval |
| Outcome | Service restoration time, measured RPO/RTO, follow-up owner and due date |

## 57.65 Common Fail-safe Mistakes

Avoid treating Fail-safe as backup, assuming recovery is guaranteed or
immediate, waiting too long to escalate, using transient tables for
critical data without review, reducing Time Travel because Fail-safe
exists, ignoring historical storage, blindly replacing production,
ignoring post-incident writes, failing to preserve current state/query
IDs, confusing Fail-safe with DR/HA, or failing to test escalation.

## 57.66 Production Fail-safe Standards

Critical data should use appropriate durable object types. Time Travel
remains the primary historical recovery mechanism. Fail-safe is last
resort, not normal RPO/RTO. Monitor destructive changes, document
Support escalation, preserve current state, validate recovered data,
retain legitimate post-incident writes, review Fail-safe storage, and
perform RCA.

## 57.67 SRE/DBRE Fail-safe Checklist

Understand Time Travel and Fail-safe, identify critical
permanent/transient objects, review Fail-safe storage and high-churn
tables, monitor destructive operations, maintain Support escalation
procedures, capture query IDs, preserve current state,
validate/reconcile recovered data, validate applications, review
retention after incidents, and test escalation.

## 57.68 Operational Decision Tree

For data loss: stop the destructive process → test Time Travel → if
unavailable, evaluate object type and Fail-safe eligibility → engage
Support if appropriate → preserve current state → validate recovered
data → reconcile → validate production → complete RCA and prevention.

## 57.69 Production scenario — discovery nine days later

A permanent table on an eligible edition has seven days of effective Time Travel. A committed deletion occurs on June 1 at 10:00 UTC and is discovered on June 10 at 10:00 UTC. Nine days have elapsed. Under a simple timeline, Time Travel ended June 8 and the nominal Fail-safe period would extend to June 15. The arithmetic cannot confirm recovery eligibility.

The incident lead contains the job and assigns separate owners for Support escalation and source replay. The data owner verifies which records should still exist. A restricted recovery team preserves the current state and checks whether the last clean backup plus replay meets the required point. If Support can recover data, compare both sources before applying any repair.

For the postmortem, explain why detection took nine days, which check should have fired on June 1 and whether the detection target fits the approved retention window. Assign an owner and test date to each preventive action.

## 57.70 Fail-safe Maturity Model

Maturity progresses from misunderstanding Fail-safe as backup →
documented understanding → governed object/retention policies →
operational escalation/reconciliation → resilient early detection where
Fail-safe is rarely required.

## 57.71 Key Takeaways

1.  Fail-safe is a Snowflake-managed last-resort recovery mechanism.
2.  It follows the applicable Time Travel period.
3.  Eligible permanent data receives a 7-day Snowflake-managed Fail-safe
    period.
4.  Customers cannot directly query Fail-safe data.
5.  `AT`, `BEFORE`, historical clones, and `UNDROP` are Time Travel
    capabilities.
6.  Fail-safe recovery requires Snowflake Support.
7.  Fail-safe should not be the normal backup, RPO, or strict-RTO
    strategy.
8.  Transient and temporary tables do not provide Fail-safe protection.
9.  Object type is a recovery architecture decision.
10. Fail-safe historical data contributes to storage consumption.
11. High churn can increase historical storage.
12. Large DELETE/MERGE/full-refresh workloads should be investigated
    when historical storage grows.
13. Preserve current state before reconciliation.
14. Validate recovered historical data.
15. Preserve legitimate post-incident writes.
16. Escalate critical incidents promptly.
17. Monitor destructive operations so incidents remain within Time
    Travel.
18. Maintain Snowflake Support escalation procedures.
19. Fail-safe is not HA, DR, or replication.
20. Mature systems detect and recover incidents before Fail-safe is
    needed.

## 57.72 Chapter Completion Checklist

After completing this chapter, you should be able to explain Fail-safe,
distinguish it from Time Travel, understand its recovery timeline and
object-type implications, analyze Fail-safe storage, investigate
high-churn consumers, determine when escalation may be required,
preserve current state, gather Support evidence, communicate recovery
uncertainty, validate and reconcile recovered data, execute the recovery
runbook, relate Fail-safe to RPO/RTO/DR/HA, establish governance, and
test the escalation process.

### Snowflake documentation

- [Fail-safe scope and recovery](https://docs.snowflake.com/en/user-guide/data-failsafe)
- [Time Travel](https://docs.snowflake.com/en/user-guide/data-time-travel)
- [Temporary and transient tables](https://docs.snowflake.com/en/user-guide/tables-temp-transient)
- [Storage costs for historical data](https://docs.snowflake.com/en/user-guide/data-cdp-storage-costs)
- [Table storage metrics](https://docs.snowflake.com/en/sql-reference/account-usage/table_storage_metrics)
- [Account storage history](https://docs.snowflake.com/en/sql-reference/account-usage/storage_usage)
- [Database storage history](https://docs.snowflake.com/en/sql-reference/account-usage/database_storage_usage_history)
- [Query history](https://docs.snowflake.com/en/sql-reference/account-usage/query_history)
- [Historical query boundaries](https://docs.snowflake.com/en/sql-reference/constructs/at-before)
- [Table inventory and history](https://docs.snowflake.com/en/sql-reference/sql/show-tables)
- [Cloning](https://docs.snowflake.com/en/sql-reference/sql/create-clone)
- [Account and object parameters](https://docs.snowflake.com/en/sql-reference/parameters)

Next up is [Chapter 58 — Snowflake Zero-Copy Cloning](58-snowflake-zero-copy-cloning.md).
