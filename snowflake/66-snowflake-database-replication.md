# Chapter 66 — Snowflake Database Replication

## 66.1 Overview

A reporting team needs a second account to serve reads during a regional outage. This chapter replicates one synthetic database using a **replication group**. You will refresh the target, reconcile a committed batch and measure the age of the latest successful snapshot.

| Requirement | Mechanism | Operational boundary |
| --- | --- | --- |
| Serve a read-only copy | Replication group containing databases | The secondary group cannot be promoted |
| Resume writes in another account | Failover group with tested dependencies | Requires Business Critical Edition or higher and authorized promotion |
| Repair a bad write | Historical recovery, backups or replay | A refresh may already have copied the bad change |

**Lab route.** Read §§66.12–21 first. Use two approved nonproduction accounts in one organization. Run §§66.22–27 manually, skip the optional schedule, then complete §§66.30–40. See §66.80 for cleanup. The exercise does not perform a failover.

## 66.2 Replication vs. Sharing

Secure Data Sharing provides consumer access to provider-controlled
data. Database Replication creates and maintains a secondary database
copy according to the configured replication process.

## 66.3 Protect against logical corruption

Replication can propagate accidental deletes and incorrect updates. Keep independent recovery points and tested procedures for historical reconstruction. See [Chapter 59](59-snowflake-backup-recovery-strategies.md) for backup sets and selective restoration.

## 66.4 Primary database

The source account owns the writable CH66_LAB database. Record every writer, including tasks, applications, pipelines and manual operators.

## 66.5 Secondary database

The target receives a read-only database also named CH66_LAB. Separate account sessions distinguish the copies. The target replication group is named CH66_TARGET_RG. Do not create the database manually in the target.

## 66.6 Replication Direction

Basic database replication follows PRIMARY → SECONDARY. Do not assume
arbitrary active-active writes. Clearly understand primary/secondary
ownership.

## 66.7 Topology and edition

Source and target must belong to the same Snowflake organization. Database replication through replication groups is available across editions. Check feature support for the specific clouds, region groups, object types and security configuration. Cross-account replication within one region can test mechanics but cannot demonstrate regional resilience.

## 66.8 Recovery point objective (RPO)

RPO is the maximum acceptable loss of recent data, expressed in time. For example, a service owner might tolerate a 15-minute gap between the outage and the most recent recoverable business state.

## 66.9 Recovery time objective (RTO)

RTO is the time allowed from service interruption to validated restoration. A 60-minute RTO includes detection, decisions, routing and application checks. A queryable replica alone does not establish service recovery.

## 66.10 Replication Frequency Must Support RPO

A four-hour replication schedule cannot satisfy a 15-minute RPO.

## 66.11 Refresh completion and snapshot time

At 10:22 UTC the latest successful refresh finished at 10:20 using a 10:04 primary snapshot. The refresh finished two minutes ago, but the snapshot is 18 minutes old. This exceeds a 15-minute snapshot-age threshold by three minutes. Use source transaction evidence to quantify actual missing writes. An idle source might have lost none.

## 66.12 Prepare the lab

Reserve CH66_LAB and CH66_SOURCE_RG in the source and CH66_LAB and CH66_TARGET_RG in the target. Use a separate existing target database CH66_OPS for Information Schema queries and an approved warehouse in each account for data checks. Substitute a verified operations database if needed.

Confirm creation, monitoring, refresh and query privileges with the owners. Review outbound data scope, target access, cost, quota and residency. Use dedicated sessions, replace angle-bracket placeholders and stop on any collision or ambiguous account identity.

## 66.13 Check naming and membership

In each account inspect visible databases and groups. Have an administrator verify object absence when your role has limited visibility.

```sql
SHOW DATABASES LIKE 'CH66_LAB';
SHOW REPLICATION GROUPS;
SHOW FAILOVER GROUPS;
```

Match exact names because LIKE treats underscores as wildcards. A database can belong to only one replication or failover group. Never remove an existing relationship to make the lab work.

## 66.14 Object Inventory

Document schemas, tables, views, secure views, materialized views,
sequences, stages, pipes, tasks, streams, policies, functions,
procedures, and other dependencies.

## 66.15 Review object support

The lab uses one permanent Snowflake table. Temporary and external tables are excluded from database replication. Inventory dependencies outside the database, including policies and views referencing other databases. Unsupported objects or missing dependencies can leave a successful replica unusable.

This database-only group does not replicate account users, roles or warehouses. Verify target grants separately and test as the intended target reader. Review the linked object support matrix before changing scope.

## 66.16 External Dependencies

Identify external stages, cloud storage, secrets, network policies,
external functions, integrations, notification services, Kafka, ETL
systems, and other dependencies. Database replication alone does not
make these DR-ready.



## 66.17 Verify source identity

```sql
SELECT CURRENT_ORGANIZATION_NAME(), CURRENT_ACCOUNT_NAME(),
       CURRENT_REGION(), CURRENT_ROLE(), CURRENT_WAREHOUSE();
```

Capture the exact organization and source account names used in §66.23.

## 66.18 Verify target identity

Repeat §66.17 in the target session. Require the same organization and a different account. Record the target account name for §66.22. For a regional drill require a different region and verify the client can reach the target independently.

## 66.19 Region Selection

Choose the secondary region based on failure domain, business
requirements, residency, latency, cloud strategy, cost, and regulatory
requirements.

## 66.20 Avoid Same Failure Domain

If regional DR is required, placing both copies in the same region does
not satisfy that objective.



## 66.21 Enable replication and verify permissions

An organization administrator must enable replication for both accounts. In a replication-enabled account, use ACCOUNTADMIN to inspect eligibility.

```sql
SHOW REPLICATION ACCOUNTS;
```

If an account is missing, the authorized organization administrator can enable that account after confirming the organization and account name. Skip this change for accounts already enabled. Verify both entries afterward.

```sql
SELECT SYSTEM$GLOBAL_ACCOUNT_SET_PARAMETER(
    '<ORG>.<ACCOUNT_NAME>', 'ENABLE_ACCOUNT_DATABASE_REPLICATION', 'true'
);
```

| Operation | Required authority |
| --- | --- |
| Create the synthetic database and table | Source database creation and object privileges |
| Create the primary group | CREATE REPLICATION GROUP on the source account and MONITOR on CH66_LAB |
| Create the secondary group | CREATE REPLICATION GROUP on the authorized target account |
| Refresh | Target group owner or role with REPLICATE on that group |
| Validate | Appropriate database, schema, table and warehouse access in the relevant account |

The organization setting and the primary group’s allowed account list are separate controls. Preserve existing account security restrictions.

## 66.22 Source — create one database and authorize the target

Only in the source account, prepare a fixed two-row batch. Use a fresh lab session with autocommit enabled. Run each statement separately and stop on errors.

```sql
CREATE DATABASE CH66_LAB;
CREATE SCHEMA CH66_LAB.VALIDATION;
CREATE TABLE CH66_LAB.VALIDATION.ORDERS (
    batch_id NUMBER NOT NULL,
    order_id NUMBER NOT NULL,
    amount_cents NUMBER NOT NULL
);
INSERT INTO CH66_LAB.VALIDATION.ORDERS (batch_id, order_id, amount_cents)
VALUES (1, 101, 1250), (1, 102, 2750);
```

Confirm the approved target and the absence of other databases in scope. Leave scheduling unset for controlled manual refreshes.

```sql
CREATE REPLICATION GROUP CH66_SOURCE_RG
    OBJECT_TYPES = DATABASES
    ALLOWED_DATABASES = CH66_LAB
    ALLOWED_ACCOUNTS = <ORG>.<TARGET_ACCOUNT>;
SHOW REPLICATION GROUPS;
```

Verify the primary flag, object type and target. The standalone ALTER DATABASE replication setup is a separate mechanism. Do not combine it with this group.

## 66.23 Target — create the secondary group

Recheck §66.18 before executing this block. The fully qualified source refers to the primary **group**, not the database.

```sql
CREATE REPLICATION GROUP CH66_TARGET_RG
    AS REPLICA OF <ORG>.<SOURCE_ACCOUNT>.CH66_SOURCE_RG;
SHOW REPLICATION GROUPS;
```

Verify CH66_TARGET_RG is secondary and points to the intended source. Stop on an unexpected source, schedule or existing refresh.

## 66.24 Target — perform the initial refresh

The exercise leaves automated scheduling off. Confirm there is no active refresh and issue the following only when the initial synchronization is needed. For a scheduled deployment check whether creation already initiated the first refresh.

```sql
ALTER REPLICATION GROUP CH66_TARGET_RG REFRESH;
```

Wait for completion and inspect §66.31 before reading the data. Large initial copies can incur transfer, compute and target storage costs.

## 66.25 Target — verify the first snapshot

```sql
SHOW DATABASES LIKE 'CH66_LAB';
SHOW SCHEMAS IN DATABASE CH66_LAB;
SELECT batch_id, COUNT(*) AS orders_found, SUM(amount_cents) AS total_cents
FROM CH66_LAB.VALIDATION.ORDERS
GROUP BY batch_id;
```

Expect only batch 1, with two orders and 4,000 cents. Verify the target reader has appropriate grants. A missing permission and a missing replica require different fixes.

## 66.26 Source — commit a second batch

Switch to the verified source session. Run this insert once, after confirming batch 2 is absent. Keep both batches unchanged through validation.

```sql
INSERT INTO CH66_LAB.VALIDATION.ORDERS (batch_id, order_id, amount_cents)
VALUES (2, 103, 900), (2, 104, 1100);
```

Record the successful query ID and commit time. Before another manual refresh, rerun §66.25 on the target. With no other refresh it should still show batch 1 only. Unexpected new rows indicate another refresh or a session mix-up.

## 66.27 Target — refresh and record evidence

```sql
ALTER REPLICATION GROUP CH66_TARGET_RG REFRESH;
```

Check the terminal status in §66.31 and compare the two accounts in §§66.36–39. Do not issue repeated refreshes to hide an unexplained mismatch.

## 66.28 Optional source-side schedule

Skip this in the manual exercise. For a separately approved deployment the primary group owner can configure an interval. This example initiates ongoing billable work.

```sql
ALTER REPLICATION GROUP CH66_SOURCE_RG SET REPLICATION_SCHEDULE = '10 MINUTE';
```

Check SHOW REPLICATION GROUPS in the target for schedule, secondary state and next scheduled refresh. Verify actual completion across several cycles. A ten-minute interval does not guarantee a ten-minute recovery point.

## 66.29 Refresh Frequency

Choose frequency from business requirements and measure actual
replication lag rather than treating schedule as a guarantee.



## 66.30 Replication Monitoring

Monitor last successful/attempted refresh, refresh duration, replication
lag, bytes transferred, failure status/error, and secondary state.

## 66.31 Target — inspect refresh history

Use a target role with a privilege on the secondary group and access to CH66_OPS. The Information Schema function defaults to the last 12 hours and retains up to 14 days. Specify both range endpoints when investigating an older incident.

```sql
SELECT job_uuid, phase_name, start_time, end_time,
       primary_snapshot_timestamp, total_bytes, object_count, error
FROM TABLE(CH66_OPS.INFORMATION_SCHEMA.REPLICATION_GROUP_REFRESH_HISTORY(
    'CH66_TARGET_RG'
))
ORDER BY start_time DESC, end_time DESC;
```

Group phase records by JOB_UUID. Check COMPLETED, FAILED or CANCELED for the outcome. An unfinished phase is not proof of success. Capture the failed job ID and restricted error details before retrying.

## 66.32 Target — measure successful snapshot age

Use a successful job’s source snapshot time. Join phases by job ID so a failed or running job cannot advance the metric.

```sql
WITH history AS (
    SELECT job_uuid, phase_name, primary_snapshot_timestamp
    FROM TABLE(CH66_OPS.INFORMATION_SCHEMA.REPLICATION_GROUP_REFRESH_HISTORY(
        'CH66_TARGET_RG'
    ))
), successful AS (
    SELECT job_uuid, MAX(primary_snapshot_timestamp) AS snapshot_at
    FROM history
    GROUP BY job_uuid
    HAVING MAX(CASE WHEN phase_name = 'COMPLETED' THEN 1 ELSE 0 END) = 1
)
SELECT MAX(snapshot_at) AS latest_successful_snapshot,
       DATEDIFF('second', MAX(snapshot_at), CURRENT_TIMESTAMP()) AS age_seconds
FROM successful;
```

Treat NULL as unknown. Check permissions, the time range, missing timestamps and terminal status. Alert on missing telemetry independently. Compare the latest snapshot with a known committed source batch before claiming that the business recovery point is usable.

## 66.33 Set alerts before the deadline

For a 15-minute objective, an illustrative warning is 600 seconds and a critical alert is 900 seconds. Page sooner if detection and repair typically require more than five minutes. Failed refreshes and unknown age need separate alerts.

## 66.34 Failed Refresh

A failed refresh should alert immediately. Do not wait for a DR test to
discover persistent failures.

## 66.35 Repeated Failures

Escalate when repeated failures threaten the RPO. Incident severity
should reflect business impact and remaining recovery margin.



## 66.36 Source — verify the frozen batches

```sql
SELECT batch_id, COUNT(*) AS orders_found,
       COUNT(DISTINCT order_id) AS unique_orders, SUM(amount_cents) AS total_cents
FROM CH66_LAB.VALIDATION.ORDERS
WHERE batch_id IN (1, 2)
GROUP BY batch_id ORDER BY batch_id;
```

Use the verified source session after §66.26. Retain the grouped output and the batch manifest.

## 66.37 Target — verify the frozen batches

```sql
SELECT batch_id, COUNT(*) AS orders_found,
       COUNT(DISTINCT order_id) AS unique_orders, SUM(amount_cents) AS total_cents
FROM CH66_LAB.VALIDATION.ORDERS
WHERE batch_id IN (1, 2)
GROUP BY batch_id ORDER BY batch_id;
```

Run after §66.27 in the target session. Require both rows.

| Batch | Orders | Unique orders | Total cents |
| --- | ---: | ---: | ---: |
| 1 | 2 | 2 | 4,000 |
| 2 | 2 | 2 | 2,000 |

## 66.38 Distinguish source freshness from replication age

Confirm the batch 2 commit preceded the successful snapshot and that both orders are present. A fresh snapshot of an overdue source pipeline is still stale business data. Track the source delivery deadline separately.

## 66.39 Check exact rows in both sessions

```sql
SELECT batch_id, order_id, amount_cents
FROM CH66_LAB.VALIDATION.ORDERS
ORDER BY batch_id, order_id;
```

Compare all four rows with the two inserts. Swapping two amounts preserves counts and totals while changing individual orders. For production, use an immutable batch manifest or consistent cutoff and reconcile by business key.

## 66.40 Validate Schema

Compare required schemas, tables, columns, data types, views, policies,
and other supported replicated objects.



## 66.41 Verify target security independently

Test a designated read-only role, authentication, network boundaries and audit delivery. Confirm that a user without the required grants cannot read the lab table. Verify private connectivity and key-management requirements in the target account separately. Record results before treating the copy as usable.

## 66.42 Replicated Data Classification

Replication does not change classification. PHI in the primary remains
PHI in the secondary.

## 66.43 Data Residency

Validate regulatory restrictions, contracts, residency requirements,
security requirements, and legal approval before cross-region/cloud
replication.

## 66.44 Least Privilege

Only authorized administrators should control replication and DR
promotion.



## 66.45 Replication Has Cost

Potential costs include secondary storage, replication transfer,
cross-region/cross-cloud transfer, replication services/compute where
applicable, DR testing, and secondary workloads.

## 66.46 Initial vs. Incremental Cost

Initial replication can be substantially larger than later incremental
refreshes. Actual behavior depends on architecture and change volume.

## 66.47 High-Churn Databases

Frequent INSERT, UPDATE, DELETE, and MERGE activity can generate more
replication work than mostly static databases.

## 66.48 Monitor cost by refresh

Track transferred bytes, object count, elapsed time, target storage and validation warehouse usage. Compare full initialization with subsequent refreshes. Avoid counting a refresh once per phase. Reconcile cost with Snowflake metering data because the volume changed by source SQL is not the volume billed for replication.

## 66.49 Replication and Production Workload

Observe replication duration/lag alongside source change volume,
ingestion, and large batch jobs.

## 66.50 Large Batch Ingestion

A large batch can temporarily increase replication duration and lag.
Plan large loads with DR objectives in mind.

## 66.51 RPO During Large Loads

Do not assume normal replication behavior during abnormal ingestion.
Monitor actual lag.



## 66.52 Replication Can Propagate Bad Changes

An accidental destructive statement can eventually be replicated to the
secondary.

## 66.53 Contain the source and check in-flight work

Stop the destructive writer and external refresh automation. For a scheduled secondary group, the authorized target operator can suspend future scheduled refreshes during containment.

```sql
ALTER REPLICATION GROUP CH66_TARGET_RG SUSPEND;
SHOW REPLICATION GROUPS;
```

Skip this command for the unscheduled lab. Check refresh progress separately. SUSPEND does not cancel a running job. SUSPEND IMMEDIATE can cancel scheduled work but does not cancel a manual refresh. Cancellation during metadata or data download can leave the target inconsistent. Evaluate the active phase and involve the replication owner before interrupting work.

## 66.54 Protect a clean recovery point

Compare the destructive transaction time, the last completed snapshot and any in-flight refresh. Verify actual affected keys on the target before using it as evidence. Restrict manual refresh authority during investigation. Recover and validate the primary, reconcile legitimate writes and obtain approval before resuming any schedule that was active before the incident.

## 66.55 Recover logical damage

Use retained history, isolated recovery copies or a verified replay source. Follow [Chapter 60](60-snowflake-accidental-delete-drop-recovery-runbook.md) to identify the destructive statement and reconcile affected keys. Validate the repaired source before allowing a new refresh.

## 66.56 Database Replication and DR

Replication provides the data-copy foundation for DR, but complete DR
also requires compute, users, roles, integrations, network,
applications, endpoints, secrets, pipelines, and operational runbooks.

## 66.57 Database-Level Recovery

A database replica may be sufficient when only database availability is
required and surrounding dependencies already exist.

## 66.58 Account-level recovery

[Chapter 67](67-snowflake-account-replication.md) covers broader account replication. Document which users, roles, warehouses, integrations and policies must be synchronized or rebuilt independently. Test the dependencies under the intended application identity.

## 66.59 Choose the correct promotion mechanism

| Existing architecture | Writable recovery path |
| --- | --- |
| Replication group used in this lab | No group promotion. Use the documented read-only contingency or a preplanned failover design. |
| Failover group | Authorized promotion of the secondary failover group with the FAILOVER privilege |
| Standalone database replication | Separate database promotion procedure only after failover has been enabled for the approved target |

Failover and failback require Business Critical Edition or higher. Do not issue ALTER DATABASE PRIMARY against a database managed by the lab group. Dropping a group to make a copy writable bypasses coordinated failover and can create competing writers.

## 66.60 Plan for failback before promotion

In a failover-enabled design, document how to prevent writes at the old endpoint, confirm the new primary and reroute clients. When the former primary returns, keep writers blocked there until it is resynchronized and validated. Treat return to the original region as a separately approved switchover.

## 66.61 Pre-promotion decision

Confirm the incident authority, eligible failover architecture, current primary, target integrity, traffic controls and expected transaction gap. Verify that applications, authentication, compute and external integrations work. Stop if two write paths may remain active or the recovery point is untrusted.

## 66.62 Quantify potential loss

Compare the latest durable source transaction or batch with target evidence. If the primary is unreachable, use external acknowledgments and downstream logs. Report the uncertainty and known missing keys separately from snapshot age. Escalate any gap beyond the business tolerance before accepting writes.

## 66.63 Replication Without Testing Is Not DR

Test data, queries, applications, authentication, integrations,
pipelines, and operational procedures.

## 66.64 DR Test Frequency

Choose frequency based on business criticality, such as quarterly,
semiannual, or annual.

## 66.65 Measure the drill

Record interruption, detection, decision, first valid target query, service acceptance and the latest confirmed business transaction in UTC. Compare observed data loss and elapsed recovery time against the approved RPO and RTO. The lab measures replication and read validation only.

## 66.66 Successful DR Test

A test is complete only when the defined business service can operate
within approved objectives.



## 66.67 Secondary creation fails

Check both entries in SHOW REPLICATION ACCOUNTS, organization-qualified names, target authorization, CREATE REPLICATION GROUP, database MONITOR on the source, object eligibility and naming collisions. Verify whether an existing standalone or group relationship is already present. Never drop an existing target as a diagnostic step.

## 66.68 Refresh fails

Capture JOB_UUID, the last phase, the error, the last clean snapshot and recent object changes. Verify target REPLICATE authority, source availability and dependencies. Check for a refresh already in progress. Retry only after resolving the cause and excluding source corruption.

## 66.69 Replication Lag Increasing

Investigate large ingestion, high change rate, large DELETE/MERGE
operations, failures, network/region issues, platform incidents, or
changed frequency.

## 66.70 Secondary Missing Object

Check whether the object is supported, existed before refresh, belongs
to the replicated database, has external dependencies, or requires
account-level replication.

## 66.71 Row Counts Differ

Check replication point, active source writes, refresh completion,
transaction timing, and freshness. Compare data at a consistent point.

## 66.72 Secondary Data Stale

Check last refresh, refresh status, lag, automation, failed schedules,
and source update timestamps.

## 66.73 Replication Cost Spike

Investigate large loads, high update/delete activity, replication
frequency, new large tables, cross-region/cloud transfer, and DR
testing.



## 66.74 Minimum Dashboard

Track primary/secondary databases and regions, last successful
replication, duration, lag, status, RPO target/compliance, database
size, change volume, and failure count.

## 66.75 Alert levels

| Signal | Action |
| --- | --- |
| Healthy refresh and validated batch | Record evidence and update the trend |
| Snapshot age nearing objective | Investigate before the remaining margin disappears |
| Failed or canceled refresh | Notify the owner and reassess remaining recovery margin |
| Missing or expired telemetry | Mark recovery status unknown and investigate visibility |
| Snapshot age reaches the limit | Escalate and quantify business exposure immediately |

## 66.76 Operational Ownership

Every replicated database should have business, database, DR, on-call,
and security ownership.



## 66.77 Schema Changes

Consider replication implications before large table creation, reloads,
DELETE/MERGE operations, object replacement, or new dependencies.

## 66.78 Large Rebuild

A multi-terabyte rebuild can affect change volume, replication duration,
lag, cost, and RPO.

## 66.79 Control membership changes

Review the full proposed ALLOWED_DATABASES list before applying a change. Removing a database from the primary replication group causes its copy to be dropped on the next refresh of a linked secondary group. Check every target, preserve required recovery points and obtain explicit change approval before removing members.

## 66.80 Setup and lab cleanup runbook

1. Document the required read or write service, recovery objectives, topology, edition, scope, security and cost.
2. Verify both account identities and organization-level enablement. Review collisions, grants and dependencies.
3. Create the primary group with the exact approved database and target. Create the target group and validate its first refresh.
4. Add a controlled source batch. Confirm the target changes only after refresh. Reconcile exact data, permissions and snapshot age.
5. For a persistent deployment, approve scheduling, alerts, capacity and recovery drills. Record a separate path for writable recovery.

**Lab teardown.** Retain evidence, stop any lab schedule and confirm no active refresh or dependent workload. Restrict access before removal. Dropping a secondary replication group leaves its databases in place and makes them writable. Under cleanup approval, remove only the dedicated secondary group first. Verify and retire the resulting lab copy separately. The primary group can be dropped only after all linked secondary groups are gone. Remove the lab source database separately after checking ownership and holds. Preserve CH66_OPS, shared warehouses and account-wide enablement.

## 66.81 Refresh failure runbook

1. Capture the failed job and last successful source snapshot. Assess the remaining recovery margin immediately.
2. Notify on-call and escalate now if recovery is at risk. Do not wait for a retry to breach the objective.
3. Check eligibility, dependencies, active refreshes and source integrity. For suspected corruption follow §66.83.
4. Once safe, correct the fault and run a controlled target refresh.
5. Verify the completed job, source snapshot, business batch and next cycles. Document the incident and prevention action.

## 66.82 RPO Breach Runbook

1.  Declare RPO risk/breach.
2.  Identify affected service.
3.  Determine last recoverable point.
4.  Calculate data-loss exposure.
5.  Notify incident management.
6.  Notify application/business owners.
7.  Restore replication.
8.  Validate secondary.
9.  Update recovery assessment.
10. Continue monitoring.
11. Complete RCA.

## 66.83 Logical corruption runbook

1. Stop the bad writer and contain scheduled and external refresh paths as in §66.53.
2. Preserve query IDs, timestamps, refresh phases and the affected key manifest.
3. Determine whether the secondary contains the same fault. Protect usable history before any further synchronization.
4. Recover the primary, reconcile valid subsequent changes and obtain owner acceptance.
5. Restore the previous approved schedule or manual process. Verify a clean target refresh and monitor new writes.

## 66.84 Regional reporting scenario

A reporting service runs in AWS us-east-1 and has a read-only contingency in AWS us-west-2. The business accepts at most 30 minutes of potential data loss and requires reports to work within two hours of interruption. Transaction processing is outside this reporting objective.

## 66.85 Prepare the read path

Replicate the reporting database to a second account in the same organization. Preconfigure a target warehouse, read-only roles, network access and a tested reporting endpoint. Validate that the application does not require writes such as session tracking in the read-only database.

## 66.86 Measure the outcome

| Event | UTC |
| --- | --- |
| Latest validated primary snapshot | 09:35 |
| Refresh completed | 09:48 |
| Service interruption | 10:00 |
| Target reports accepted | 11:20 |

The snapshot was 25 minutes old at interruption. Its completion was only 12 minutes earlier. Recovery took 80 minutes, inside the two-hour RTO. The snapshot age is within the 30-minute target, subject to confirming the expected business batches. This evidence covers only reporting.

## 66.87 Monitoring requirement

At 10:05 UTC the snapshot reaches 30 minutes of age. Distinguish ongoing freshness degradation from the data-loss exposure at the original outage. Report the last confirmed source commit, missing batches and the next verification time.

## 66.88 Large Batch Scenario

For a nightly batch modifying 1.5 TB, monitor replication duration, lag,
transfer volume, cost, and RPO compliance.

## 66.89 Accidental Delete Scenario

If an accidental DELETE is discovered shortly after execution, stop the
bad process, check last successful replication, determine whether the
secondary received the deletion, preserve recovery options, and use Time
Travel/reconciliation as appropriate before forcing another refresh.



## 66.90 Common Mistakes

Avoid calling replication a backup, undefined RPO/RTO, schedules
misaligned with RPO, missing lag monitoring/alerts, missing object
inventory, assuming every object replicates, ignoring external
dependencies/residency/cost, no DR tests, assuming secondary existence
proves recoverability, blindly refreshing after corruption, promotion
without data-loss assessment, missing failback plans, and missing
owners/runbooks.

## 66.91 Production Standards

Every replicated database should have documented RPO/RTO, architecture
aligned with business requirements, documented topology, validated
supported objects/dependencies, production-equivalent security,
residency review, lag monitoring and RPO alerts, visible failures,
replication impact review for large changes, safe logical-corruption
procedures, preserved secondary state during investigations, regular DR
tests, measured actual RPO/RTO, authorized promotion, data-loss
assessment, documented failback, cost monitoring, and assigned
operational ownership.

## 66.92 SRE/DBRE Database Replication Checklist

Validate business requirement, RPO/RTO, primary/secondary accounts and
regions, cloud topology, edition/capability, database inventory,
supported objects, external dependencies, security/residency/compliance,
cost, replication configuration, secondary creation, initial refresh,
schemas/objects/counts/freshness, automation, lag monitoring, alerts,
RPO compliance, failure/RPO/corruption runbooks, promotion/failback, DR
testing, measured RPO/RTO, and operational owners.

## 66.93 Operational Quick Reference

Business requirement → RPO/RTO → target region/account → capability
validation → inventory → replication configuration → secondary → initial
refresh → data validation → automated refresh → lag monitoring → RPO
alerts → DR test → measure actual RPO/RTO.

## 66.94 Key Takeaways

1.  Database replication maintains a secondary copy of a Snowflake
    database.
2.  Replication and Secure Data Sharing solve different problems.
3.  Replication is not a backup.
4.  Logical corruption can propagate.
5.  Define RPO before choosing frequency.
6.  Define RTO before designing DR.
7.  Compare measured data-loss exposure with the approved RPO.
8.  Inventory objects before replication.
9.  Validate supported objects against current capabilities.
10. Inventory external dependencies.
11. Verify source/target accounts.
12. Verify source/target regions/clouds.
13. Review data residency.
14. Initial replication may be larger than incremental refreshes.
15. Automate refresh according to RPO.
16. Monitor last successful replication.
17. Monitor duration.
18. Monitor lag.
19. Alert before RPO breach.
20. Validate counts and freshness.
21. Apply production-equivalent security to DR data.
22. Monitor cost.
23. Large ingestion can increase lag.
24. Do not blindly refresh during logical corruption.
25. Preserve secondary state when it has recovery value.
26. Prefer Time Travel/reconciliation for logical recovery where
    applicable.
27. Database replication alone is not complete account-level DR.
28. Promotion requires an approved runbook.
29. Compare observed loss and recovery duration with the objectives.
30. An untested secondary is not sufficient evidence of recoverability.

## 66.95 Chapter completion checklist

- [ ] Choose a replication or failover group based on write requirements.
- [ ] Confirm organization enablement, account identities, privileges and scope.
- [ ] Reconcile a second batch before and after manual refresh.
- [ ] Measure snapshot age and detect missing or failed refreshes.
- [ ] Protect clean recovery points during logical corruption.
- [ ] Explain target write exposure during cleanup and the requirements for failback.

### Snowflake documentation

- [Replication and edition matrix](https://docs.snowflake.com/en/user-guide/account-replication-intro)
- [CREATE REPLICATION GROUP](https://docs.snowflake.com/en/sql-reference/sql/create-replication-group)
- [ALTER REPLICATION GROUP](https://docs.snowflake.com/en/sql-reference/sql/alter-replication-group)
- [SHOW REPLICATION GROUPS](https://docs.snowflake.com/en/sql-reference/sql/show-replication-groups)
- [Refresh history](https://docs.snowflake.com/en/sql-reference/functions/replication_group_refresh_history)
- [Refresh progress](https://docs.snowflake.com/en/sql-reference/functions/replication_group_refresh_progress)
- [ALTER DATABASE](https://docs.snowflake.com/en/sql-reference/sql/alter-database)
- [Configure account replication](https://docs.snowflake.com/en/user-guide/account-replication-config)
- [Monitor replication](https://docs.snowflake.com/en/user-guide/account-replication-monitor)
- [SHOW REPLICATION ACCOUNTS](https://docs.snowflake.com/en/sql-reference/sql/show-replication-accounts)
- [Database failover](https://docs.snowflake.com/en/user-guide/database-failover-config)
- [DROP REPLICATION GROUP](https://docs.snowflake.com/en/sql-reference/sql/drop-replication-group)

Next chapter — [Snowflake Account Replication](67-snowflake-account-replication.md)
