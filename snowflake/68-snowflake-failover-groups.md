# Chapter 68 — Snowflake Failover Groups

## 68.1 Overview

A failover group lets another account take write authority for a defined set of replicated objects. The critical operational question is whether the new primary can safely accept the next business transaction.

**Choose one path.** For a read-only rehearsal, complete §§68.14–37 with the synthetic database and stop before changing write authority. For a separately authorized two-account drill, continue through §§68.60–79 and return through §§68.85–89. During an outage, use §68.106. For suspected corruption, start with §68.108. Never run this chapter as a single script.

## 68.2 Why Failover Groups Matter

Replication answers how to maintain a secondary copy. Failover answers
how to make that secondary environment authoritative when the primary
fails.

## 68.3 Replication groups and failover groups

| Design | What the secondary supports | Edition |
| --- | --- | --- |
| Database-only replication group | Read access without promotion | All editions |
| Failover group | Read access and controlled promotion to primary | Business Critical or higher |

Use [Chapter 66](66-snowflake-database-replication.md) for the read-only design. A database can belong to only one replication or failover group. Do not detach an existing database for this exercise.

## 68.4 Failover Is Not Backup

Logical corruption such as accidental DELETE can replicate to the
secondary. Use Time Travel, clones, UNDROP, source replay, and recovery
procedures for logical recovery where appropriate.

## 68.5 Failover Groups Are Part of DR

Failover groups do not automatically solve DNS, application routing,
external secrets, cloud IAM, Kafka routing, ETL configuration, private
connectivity, external storage, identity-provider availability,
application state, or operational decision making.



## 68.6 Track the local group names

| Phase | Account A — CH68_A_FG | Account B — CH68_B_FG |
| --- | --- | --- |
| Normal operation | Primary, writable | Secondary, read-only |
| Planned final refresh | Primary, writes stopped | Secondary receiving the last committed batch |
| After promotion | Secondary | Primary, writable |
| After verified failback | Primary, writable | Secondary |

The group names remain local to each account. At every change, check the actual state before issuing a command. Client routing, job scheduling and external access must be verified separately.

## 68.7 Primary Failover Group

The primary group defines supported objects participating in replication
and failover.

## 68.8 Secondary Failover Group

The secondary group receives replicated state and normally represents
the passive DR side before promotion.

## 68.9 Promotion scope

Promotion changes which copy of the group is primary. It does not transfer every service in the account. Inventory related groups and client connections. For a coordinated transition, evaluate Snowflake’s bulk failover workflow and verify every selected group and connection afterward.

## 68.10 Recovery point objective (RPO)

The example permits up to 30 minutes of potential data loss. Identify an independent transaction log or producer checkpoint to measure the gap. An up-to-date replica of a delayed source pipeline can still be missing business records.

## 68.11 Recovery time objective (RTO)

The example allows two hours from service interruption until the business owner accepts service. Include detection, decision, promotion, authentication, compute, integrations, pipeline recovery, routing and testing.

## 68.12 Failover Groups Do Not Guarantee RPO

RPO depends on frequency, refresh duration, failures, lag, change
volume, and response. Monitor actual lag.

## 68.13 Failover Groups Do Not Guarantee RTO

Fast promotion does not mean the application has recovered. Measure
service-level RTO.



## 68.14 Two-account prerequisites

Use isolated, approved nonproduction accounts in the same Snowflake organization with Business Critical Edition or higher. Have an organization administrator enable replication for both. Verify both entries with SHOW REPLICATION ACCOUNTS as ACCOUNTADMIN in a replication-enabled account.

| Operation | Authority to verify |
| --- | --- |
| Create the group on each side | CREATE FAILOVER GROUP in that account |
| Include the source database | MONITOR on that database |
| Run manual refresh | REPLICATE on the local secondary group |
| Promote | FAILOVER on the local secondary group |
| Set primary read-only mode | OWNERSHIP or FAILOVER on the primary group |

Prearrange the operators for both directions. Verify local grants independently. Each account also needs approved compute, a test identity with appropriate object privileges and access to an existing local CH68_OPS database for monitoring. Confirm costs, residency and recovery contacts. Use separate sessions and replace all angle-bracket identifiers.

## 68.15 Limit the exercise to one database

The original application may depend on many roles and identities. DATABASES with ALLOWED_DATABASES limits database membership. Adding USERS, ROLES or WAREHOUSES selects entire account categories and can affect target-only objects. Review [Chapter 67](67-snowflake-account-replication.md) before expanding scope. This lab manages users, roles, grants and compute separately.

## 68.16 Inventory Required Objects

Identify databases, roles, users, warehouses, resource monitors,
integrations, network/security objects, and other supported objects
needed for recovery.

## 68.17 Identify Non-Replicated Dependencies

Document AWS IAM, Azure identities, S3, Kafka, Kubernetes, Secrets
Manager, DNS, PrivateLink, external APIs, and other separately recovered
dependencies.



## 68.18 Record the identity of account A

```sql
SELECT CURRENT_ORGANIZATION_NAME(), CURRENT_ACCOUNT_NAME(),
       CURRENT_REGION(), CURRENT_ROLE(), CURRENT_WAREHOUSE();
SHOW FAILOVER GROUPS;
SHOW REPLICATION GROUPS;
SHOW DATABASES LIKE 'CH68_LAB';
```

Verify the exact identifiers with an administrator who can see existing objects. An underscore in LIKE is a wildcard. Stop on name collisions, unexpected membership or incomplete access.

## 68.19 Record the identity of account B

Repeat §68.18 in a distinct session. Match the organization, verify a different account and record the target region. Reserve CH68_LAB in both accounts, CH68_A_FG in A and CH68_B_FG in B. Do not create the target database manually.

## 68.20 Validate Failure-Domain Separation

The secondary must be outside the targeted failure domain for the
required DR objective.



## 68.21 Account A — create the synthetic ledger

Use an approved warehouse and a fresh session with autocommit enabled. Run each statement separately. These are synthetic transaction markers, not customer records.

```sql
CREATE DATABASE CH68_LAB;
CREATE SCHEMA CH68_LAB.DR_TEST;
CREATE TABLE CH68_LAB.DR_TEST.LEDGER (
    event_id NUMBER NOT NULL, origin VARCHAR NOT NULL, amount_cents NUMBER NOT NULL
);
INSERT INTO CH68_LAB.DR_TEST.LEDGER (event_id, origin, amount_cents)
VALUES (101, 'A', 1250), (102, 'A', 750);
```

Record the committed query ID and UTC timestamp. Confirm two rows totaling 2,000 cents.

## 68.22 Account A — configure the primary

```sql
CREATE FAILOVER GROUP CH68_A_FG
    OBJECT_TYPES = DATABASES
    ALLOWED_DATABASES = CH68_LAB
    ALLOWED_ACCOUNTS = <ORG>.<ACCOUNT_B>;
SHOW FAILOVER GROUPS;
```

Verify the primary flag, authorized target and scope. Leave scheduling unset for this manual exercise. A configured schedule can initiate a refresh as soon as the secondary is created.

## 68.23 Validate membership

Verify that the group contains only CH68_LAB. Review the effective privileges on the group and independently confirm that the operator can perform the reverse transition. No other database should depend on this exercise.

## 68.24 Avoid Excessive Scope

Unnecessary scope increases replication volume, complexity, cost,
validation effort, testing scope, and blast radius.



## 68.25 Account B — create the linked secondary

```sql
CREATE FAILOVER GROUP CH68_B_FG
    AS REPLICA OF <ORG>.<ACCOUNT_A>.CH68_A_FG;
SHOW FAILOVER GROUPS;
```

Confirm CH68_B_FG is secondary, points to the expected primary and has no scheduled refresh. Stop if a different relationship appears.

## 68.26 Account B — perform the initial refresh

For the unscheduled lab, check the source is healthy and no refresh is active. Run once and record the query ID.

```sql
ALTER FAILOVER GROUP CH68_B_FG REFRESH;
```

Wait for completion. If using a scheduled deployment outside the lab, inspect existing activity before requesting another refresh.

## 68.27 Initial Refresh Planning

Consider database size, object count, change rate,
cross-region/cross-cloud transfer, service limits, and cost.

## 68.28 Verify target object and read access

```sql
SHOW DATABASES LIKE 'CH68_LAB';
SHOW TABLES IN SCHEMA CH68_LAB.DR_TEST;
```

Have the target grants administrator check local database and schema USAGE, table SELECT and warehouse USAGE for the reader. Grant only the approved lab writer the additional INSERT privilege needed after promotion. Verify the read results in §68.36. Skip writer privileges for a read-only rehearsal.

## 68.29 Optional schedule for an ongoing deployment

Skip this command in the manual drill. For a separately approved continuous deployment, the primary group owner in A can set an interval.

```sql
ALTER FAILOVER GROUP CH68_A_FG SET REPLICATION_SCHEDULE = '15 MINUTE';
```

Inspect SECONDARY_STATE and NEXT_SCHEDULED_REFRESH in SHOW FAILOVER GROUPS on B. Verify successful cycles and owner permissions. Record whether scheduling was enabled so it can be restored after a change of primary.

## 68.30 Example

For an RPO of 30 minutes, replication may need to run more frequently to
preserve operational margin.

## 68.31 Allow time for repair

For a 30-minute objective, a warning at 20 minutes leaves ten minutes to investigate and recover. Set the warning earlier if a typical retry takes longer. Treat unknown snapshot age as a separate alert.

## 68.32 Account B — inspect refresh outcomes

Run from the current secondary with an authorized monitoring role and warehouse. Change the local group name when the direction reverses.

```sql
SELECT job_uuid, phase_name, start_time, end_time,
       primary_snapshot_timestamp, error
FROM TABLE(CH68_OPS.INFORMATION_SCHEMA.REPLICATION_GROUP_REFRESH_HISTORY(
    'CH68_B_FG'
))
ORDER BY start_time DESC;
```

Match records by JOB_UUID. Use the primary snapshot timestamp from a job with a COMPLETED outcome. Failed, canceled or unfinished jobs cannot advance the recovery point. The default history window is 12 hours. If no usable result appears, check visibility and widen the range within the 14-day limit. See §66.32 for a grouped calculation.

## 68.33 Failover Group Monitoring

Track group, accounts/regions, last successful/attempted refresh,
duration, lag, status, failures, RPO target, and compliance.

## 68.34 Refresh Failure

Alert on failure and escalate repeated failures before RPO breach.

## 68.35 Lag Trend

Monitor stable, increasing, or recovering lag.

## 68.36 Reconcile a known batch in both accounts

```sql
SELECT event_id, origin, amount_cents, COUNT(*) AS copies
FROM CH68_LAB.DR_TEST.LEDGER
GROUP BY event_id, origin, amount_cents ORDER BY event_id;
```

Before promotion expect (101, A, 1250, 1) and (102, A, 750, 1). Check every field. The total alone cannot detect switched amounts. For live workloads compare against a frozen business cutoff and acknowledged producer offsets.

## 68.37 Object Validation

Periodically validate required account objects and configuration.



## 68.38 Security Must Survive Failover

Validate authentication, RBAC, network controls, MFA, SSO, service
accounts, key-pair authentication, integrations, and auditing.

## 68.39 DR Account Is Production

Treat passive DR as production infrastructure because it may contain
production data and identities.

## 68.40 Data Classification

Replication does not change classification. PHI remains PHI, PII remains
PII, and confidential data remains confidential.

## 68.41 Administrative Access

Ensure authorized administrators can access the secondary during
incidents.

## 68.42 Break-Glass Access

Where policy permits, emergency access should be restricted, audited,
rotated, tested, and documented.



## 68.43 SSO

Test SSO against the DR account.

## 68.44 Service Accounts

Validate account identifier, authentication, key pair/OAuth, role,
warehouse, and network access.

## 68.45 External Identity Provider

The identity provider itself must be part of service-level DR planning.



## 68.46 Warehouse Availability

```sql
SHOW WAREHOUSES;
```

Verify required warehouses.

## 68.47 Warehouse Capacity

DR warehouses must support expected failover workload.

## 68.48 Scaling During Failover

A passive-low-capacity model can reduce cost, but scaling time must fit
RTO.



## 68.49 Storage Integrations

Validate Snowflake → Storage Integration → Cloud IAM → External Storage
end to end.

## 68.50 Notification Integrations

Verify event destinations from the secondary.

## 68.51 API Integrations

Test API gateway, authentication, cloud permissions, and network path.

## 68.52 External Access

Validate required outbound connectivity; object replication does not
prove connectivity.



## 68.53 Ingestion Must Be Redirected

External ingestion such as Kafka requires controlled routing from
primary Snowflake to secondary Snowflake during DR.

## 68.54 ETL Systems

Validate Airflow, dbt, Databricks, Glue, ADF, Lambda, Kubernetes
CronJobs, and custom applications.

## 68.55 Avoid Double Ingestion

Prevent sources from writing simultaneously to old and new primaries
unless explicitly safe and controlled.



## 68.56 Connection Configuration

Applications may require new account identifiers, URLs, secrets,
regions, or authentication configuration.

## 68.57 Abstract Endpoints Where Possible

Reduce manual DR work through controlled configuration, service
discovery, or automation.

## 68.58 Validate Application Connectivity

Application → Authenticate → Role → Warehouse → Database must work end
to end before traffic.



## 68.59 Split Brain

Split brain occurs when both environments behave as independent
primaries and accept writes.

## 68.60 Stop writers for a planned transition

For the authorized drill, pause producers, drain pending jobs and reconcile open transactions in A. Confirm that A remains primary. The operator can then prevent new writes to objects in this group.

```sql
ALTER FAILOVER GROUP CH68_A_FG SET READ_ONLY = TRUE;
SHOW FAILOVER GROUPS;
```

Require IS_PRIMARY = TRUE and IS_PRIMARY_READ_ONLY = TRUE. New writes are rejected. Running statements are not proactively canceled and outstanding writes can fail at commit. Check their outcomes. Tasks, pipes and alerts in affected databases stop being scheduled. Check dynamic table refreshes separately because they may require manual resumption.

During an outage where A cannot be reached, skip this source command. Block old routes, retries and producers independently. Do not allow application writes in B until single write authority is established.

## 68.61 Choose the next step

| Situation | Action |
| --- | --- |
| Planned drill continuing | Keep writers paused and proceed to the final refresh in §68.68 |
| Drill aborted before promotion | Confirm A is still the sole primary, then restore its write mode with the command below |
| Promotion attempted but result unclear | Keep writers paused and verify both group states before any further action |
| B confirmed primary | Do not unset read-only mode on A. It is now a secondary |

The following command is **only for a confirmed pre-promotion abort**. Background work may resume immediately.

```sql
ALTER FAILOVER GROUP CH68_A_FG UNSET READ_ONLY;
SHOW FAILOVER GROUPS;
```

## 68.62 Confirm Incident

Determine whether the issue is transient, account, regional, cloud,
Snowflake-service, network, or application related. Do not trigger DR
for unrelated application failure.

## 68.63 Estimate Primary Recovery

Compare expected primary recovery time with business RTO.

## 68.64 Determine Replication Point

Capture last successful refresh, last known primary data point, current
lag, and failed refreshes.

## 68.65 Estimate exposure

If the latest acknowledged primary event was at 10:28 UTC and the target is verified complete through 10:17, the known gap is 11 minutes. Check for earlier missing batches and later acknowledgments. A refresh completion timestamp cannot establish transaction coverage.

## 68.66 Validate Secondary

Check replication, freshness, database health, RBAC, authentication,
warehouses, integrations, and monitoring.



## 68.67 Authorize the transition

Confirm the exact local secondary group, role with FAILOVER, incident or drill authority, last verified business point, acceptable exposure, application routing plan and blocked old writers. Keep application traffic paused. Stop on incomplete evidence or suspected logical corruption.

## 68.68 Account B — check active refreshes and final synchronization

If automated refreshes are configured, suspend future runs on the secondary before cutover. Skip this first block for the unscheduled exercise.

```sql
ALTER FAILOVER GROUP CH68_B_FG SUSPEND;
```

Inspect progress and correlate the job with §68.32.

```sql
SELECT phase_name, start_time, end_time
FROM TABLE(CH68_OPS.INFORMATION_SCHEMA.REPLICATION_GROUP_REFRESH_PROGRESS(
    'CH68_B_FG'
));
```

Wait for an active refresh to finish. Snowflake blocks SQL promotion during refresh. Canceling during SECONDARY_DOWNLOADING_METADATA or SECONDARY_DOWNLOADING_DATA can leave inconsistent state. SUSPEND alone does not cancel running work.

**Planned transition only.** Once A is confirmed read-only and all prior writes are accounted for, refresh B one last time.

```sql
ALTER FAILOVER GROUP CH68_B_FG REFRESH;
```

Verify completion, compare §68.36 with the final source manifest and confirm no refresh is active. During an outage with an unreachable source, assess the last completed consistent snapshot and obtain a decision on potential data loss. A final refresh may be impossible.

## 68.69 Account B — promote the verified secondary

Execute only during an approved transition after §§68.67–68.68 pass. Confirm B is the intended account. Issue the statement once.

```sql
ALTER FAILOVER GROUP CH68_B_FG PRIMARY;
```

If the command times out or the response is lost, inspect current state before considering another attempt. Do not reopen A based on a client error.

## 68.70 Record the direction change

Record the query ID, operator, UTC time and confirmed primary. Scheduled refreshes on all secondary groups linked to the promoted group are suspended after failover. Record a separate action to resume each previously scheduled secondary after reconciling any outstanding changes. Keep the manual drill unscheduled.

## 68.71 Verify the primary before releasing writes

```sql
SHOW FAILOVER GROUPS;
```

Require CH68_B_FG to show IS_PRIMARY = TRUE and IS_PRIMARY_READ_ONLY = FALSE. When A is reachable, verify CH68_A_FG is secondary. If results conflict, keep client writes paused and escalate. Confirm separately managed connection routes and related groups before routing users.

## 68.72 Verify the intended database

```sql
SELECT CURRENT_ACCOUNT_NAME(), CURRENT_REGION(), CURRENT_ROLE();
SHOW DATABASES LIKE 'CH68_LAB';
```

Require the B session and expected database. A matching database name alone does not prove promotion.

## 68.73 Verify the recovery point

Repeat §68.36 as the designated reader. For the synthetic drill, both baseline events must match before writing a marker. During an outage, reconcile the accepted recovery cutoff and isolate any missing batches for approved replay.

## 68.74 Check effective application privileges

```sql
SHOW GRANTS TO ROLE <LAB_APP_ROLE>;
```

Replace the placeholder with the verified local test role. Check warehouse, database and schema usage plus the required table privileges. Inspect inherited access as well.

## 68.75 Check the test identity

```sql
SHOW GRANTS TO USER <LAB_USER>;
```

Verify the intended role assignment. Then authenticate in a separate session as the actual test user and confirm its account context. Do not log credentials.

## 68.76 Validate Warehouses

```sql
SHOW WAREHOUSES;
```

## 68.77 Validate Application Identity

Use the actual service identity, not only an administrator.

## 68.78 Control ingestion

Before redirecting production ingestion, reconcile source offsets, pending retries and the target checkpoint. Test a single controlled event. Confirm it is accepted once in the new primary and no producer continues to write through the old route.

## 68.79 Account B — prove write authority with a synthetic event

Only for the isolated drill, use the approved writer role with autocommit enabled. Verify B is still primary. Check the event key first.

```sql
SELECT COUNT(*) AS existing_rows FROM CH68_LAB.DR_TEST.LEDGER WHERE event_id = 103;
```

Proceed only if the result is zero and the drill has one writer. Insert once.

```sql
INSERT INTO CH68_LAB.DR_TEST.LEDGER (event_id, origin, amount_cents)
VALUES (103, 'B', 500);
```

Verify the committed result from a separate session with §68.36. Expect three unique events totaling 2,500 cents including exactly one (103, B, 500). If the insert response was lost, inspect the key before retrying. Keep this event for reverse synchronization.

## 68.80 Restore service and replication protection

After the checks pass, route a small portion of traffic, confirm business acceptance and monitor errors, latency and duplicate ingestion. Before refreshing the former primary, preserve any evidence of divergent writes and reconcile acknowledged transactions missing from B.

For a previously scheduled deployment only, resume the authorized schedule in each verified secondary account after that review. For example, run this in A while B is primary.

```sql
ALTER FAILOVER GROUP CH68_A_FG RESUME;
SHOW FAILOVER GROUPS;
```

Verify a new successful refresh from B and the next scheduled time. Repeat for other affected secondaries using their local names. The manual lab proceeds to §68.87 without enabling schedules.

## 68.81 Do Not Fail Over Blindly

Accidental DELETE/DROP, bad deployment, or wrong data update may already
exist in the secondary.

## 68.82 Check Secondary First

Determine corruption time, last successful refresh, and whether
corruption reached secondary before refresh/promotion.

## 68.83 Preserve a clean secondary

Stop the faulty writer. Prevent new automated and manual refreshes during the investigation. Check active phases and avoid unsafe cancellation. Preserve the latest clean evidence and choose a recovery method with the incident lead. Promotion alone cannot correct a deletion already replicated.

## 68.84 Logical Recovery Tools

Evaluate Time Travel, historical clone, UNDROP, source replay, selective
restore, and preserved secondary state.



## 68.85 Failback Definition

Failback returns production authority to the recovered original
environment.

## 68.86 Failback Is Not Automatic

A recovered region may contain stale state. Do not simply redirect
applications.

## 68.87 Synchronize from B back to A

Confirm B remains authoritative and A is now secondary. Inventory any old-primary transactions missing from B before refreshing A. Preserve evidence and reconcile those changes first. Stop on unexplained divergence.

In A, when no other refresh is running, obtain a current copy from B.

```sql
ALTER FAILOVER GROUP CH68_A_FG REFRESH;
```

Check §68.32 using CH68_A_FG in place of CH68_B_FG. Repeat §68.36 on A. All three events must be present, especially the event written in B. A missing or duplicate event blocks failback.

## 68.88 Prepare the return window

Test A’s identity, warehouse, integrations and application path. Obtain approval for a second write interruption. For a scheduled environment suspend future refreshes on A and wait for active work to finish. Pause producers and drain outstanding writes on B. Keep traffic paused through the authority checks.

## 68.89 Return authority to A

**In B**, confirm it is primary and stop new writes for the planned return.

```sql
ALTER FAILOVER GROUP CH68_B_FG SET READ_ONLY = TRUE;
SHOW FAILOVER GROUPS;
```

Verify read-only mode and reconcile outstanding transactions. **In A**, issue the final refresh.

```sql
ALTER FAILOVER GROUP CH68_A_FG REFRESH;
```

Verify completion, the final business cutoff, the three expected ledger rows and no active refresh. If aborting before promotion, verify B is the sole primary before restoring its write mode using §68.61 with B’s local name.

**In A**, after the final checks and authorization, promote the local secondary.

```sql
ALTER FAILOVER GROUP CH68_A_FG PRIMARY;
SHOW FAILOVER GROUPS;
```

Confirm A is writable and B is secondary. Test the service before routing traffic. Verify a subsequent refresh in B from A. For previously scheduled deployments resume each secondary schedule, including CH68_B_FG in B, and verify the next successful cycle. For the manual lab use §68.26 without adding a schedule.

## 68.90 Failover Test

Production-ready failover groups should be tested.

## 68.91 Test Scope

Validate replication, promotion, authentication, RBAC, warehouses,
integrations, ingestion, application routing, monitoring, and failback.

## 68.92 Measure recovery-point exposure

Compare the latest confirmed producer acknowledgment against the contiguous target watermark. Record missing business keys and replay outcomes. Compare the time gap to the agreed RPO and identify any unbounded period when acknowledgments were unavailable.

## 68.93 Measure elapsed recovery time

Start at service interruption and stop at verified business recovery. Track declaration-to-recovery separately. An interruption at 10:00, declaration at 10:20 and service acceptance at 12:10 means 130 minutes elapsed. The two-hour objective was missed by ten minutes even though the incident team took only 110 minutes after declaration.

## 68.94 Test Failback

A DR test is incomplete if failback is never tested.

## 68.95 Capture Lessons

Document actual RPO/RTO, manual steps, failures, missing automation,
security/capacity issues, cost, and remediation.



## 68.96 Failover Group Creation Fails

Check Snowflake edition, privileges, object types, database eligibility,
account identifiers, allowed accounts, region/cloud support, and
existing replication relationships.

## 68.97 Secondary Creation Fails

Check source authorization, account identifiers, group name,
region/cloud support, privileges, and primary-group state.

## 68.98 Refresh Fails

Check primary availability, secondary state, privileges, unsupported
object changes, recent DDL, platform errors, and configuration.

## 68.99 Replication Lag Increasing

Investigate large loads, high DML, large rebuilds, repeated failures,
region/cloud issues, or schedule changes.

## 68.100 Promotion fails or returns an uncertain result

Keep producers paused. Verify the local account, IS_PRIMARY, READ_ONLY status, FAILOVER privilege and active refresh phase. A partial regional failure can leave replication running. Wait for a consistent state and follow §68.68. If a multi-group operation completed only partly, identify each remaining secondary and validate dependencies before proceeding.

## 68.101 Application Fails After Promotion

Check account URL, authentication, role, warehouse, database, network
policy, secret, integration, and DNS/configuration.

## 68.102 Ingestion Fails After Promotion

Check target account, connector configuration, authentication, role,
warehouse, integration, external storage, and network.

## 68.103 Performance Poor After Failover

Check warehouse sizing, concurrency, queueing, cache warm-up, workload
isolation, query profile, and external dependencies.



## 68.104 Setup and cleanup runbook

1. Confirm service owner, objectives, account identities, edition, region, scope, costs and operator authority in both directions.
2. Review dependencies, data residency and target-only objects. Prepare independent monitoring and emergency access.
3. Create the synthetic primary, authorize the exact target and create its linked secondary.
4. Refresh and compare transaction markers, permissions, authentication, compute and integrations.
5. For persistent deployments, establish schedules, failure alerts and ownership for resuming replication after a transition.
6. Record whether the exercise covered reads only, actual promotion, or the full return path. Do not mark untested stages complete.

**Lab cleanup.** Confirm the current direction, no active refresh, no dependencies and approval to retire lab resources. Preserve evidence and restrict local access first. Dropping a secondary failover group leaves its database in place and makes that copy writable. Retire only the verified secondary group and its lab database. Remove the primary group only after all linked secondary groups are gone. Retire its lab database separately. Preserve CH68_OPS, warehouses and pre-existing identities.

## 68.105 Refresh failure runbook

1. Capture account, group, job ID, failed phase, error and last successful snapshot.
2. Assess remaining recovery margin immediately and notify the responsible team.
3. Verify the current direction, role privileges, source health and recent dependency changes. For logical corruption follow §68.108.
4. Correct the verified issue. Retry only when the source is trusted and no conflicting refresh is active.
5. Confirm completion, business data, subsequent cycles and alert recovery. Record corrective actions.

## 68.106 Emergency failover runbook

1. Record interruption time, appoint the incident commander and assess remaining time against the RTO.
2. Identify each affected group and route. Verify target connectivity, privileges, recovery points and consistency. Stop if the fault is logical corruption.
3. Block old writer paths and retries independently. Record the transaction gap and obtain an explicit decision on loss exposure and activation.
4. Suspend future scheduled refreshes where configured. Check active work. Do not assume the source is reachable for a final refresh.
5. Promote the confirmed secondary only after refresh activity is resolved. Verify each new primary and connection. Keep writes paused on ambiguous results.
6. Check access, data, compute and integrations. Validate controlled ingestion and a business transaction before expanding traffic.
7. Record acceptance time, communicate remaining gaps and reconcile divergent writes. Restore eligible secondary schedules and verify protection before closing the incident.

## 68.107 Failback runbook

1. Keep B authoritative while recovering A. Assess and preserve divergent transactions before synchronizing.
2. Validate the reverse copy and application dependencies. Schedule the return window.
3. Pause writers on B, quiesce the group and verify outstanding transactions. Complete a final refresh in A and reconcile the cutoff.
4. Promote A only once. Verify A is writable, B is secondary and the service passes smoke tests.
5. Reopen traffic gradually, restore the original replication direction and resume every previously scheduled secondary. Confirm a completed refresh and review the incident.

## 68.108 Logical Corruption Runbook

1.  Stop destructive process.
2.  Record incident timestamp.
3.  Capture query/job/change.
4.  Determine affected objects.
5.  Determine last replication.
6.  Check secondary state.
7.  Do not refresh a clean secondary.
8.  Preserve recovery evidence.
9.  Evaluate Time Travel.
10. Evaluate clone.
11. Evaluate UNDROP.
12. Evaluate source replay.
13. Recover/reconcile.
14. Validate.
15. Resume replication safely.
16. Monitor.
17. Complete RCA.



## 68.109 Patient360 scenario

Patient360 uses AWS us-east-1 as the primary region and AWS us-west-2 for recovery. The service owner allows a 30-minute RPO and a two-hour RTO. The service requires both reads and ingestion.

## 68.110 Failover Scope

Required: `PROD_DB`, P360 roles, P360 service account, P360 warehouses,
required integrations, authentication configuration, and monitoring.

External: Kafka, AWS IAM, secrets, application configuration,
DNS/routing.

## 68.111 Normal state

The application writes only to the eastern account. The western account receives the selected groups. The team tracks each group’s last complete snapshot, the business ingestion watermark and the availability of the western application route.

## 68.112 Assess an outage

At 10:23 UTC service stops. A refresh finished at 10:15, but the last verified complete business event in the target is from 10:08. The latest acknowledged source transaction was at 10:23. The known exposure is 15 minutes, not eight. Check for earlier gaps and unrecorded acknowledgments before declaring RPO compliance.

## 68.113 Choose when to activate

The recovery deadline is 12:23 UTC. If switching regions and validating service takes 45 minutes, the latest start without a safety margin is 11:38. Compare that deadline with the primary recovery estimate while assessing target integrity. Do not wait for the RTO to expire before making a decision.

## 68.114 Promote and verify

Follow §68.106. Confirm writer isolation and the acceptable recovery point, then verify the promoted state of every required group. Keep general traffic paused until a controlled application and ingestion test succeeds.

## 68.115 Reconcile the service

Use the approved ingestion manifest and compare batch IDs, record counts, checkpoints and independently recorded control totals. Identify which transactions from the 10:08–10:23 interval need replay. Check for duplicates before restart. Avoid exporting patient-level data as drill evidence.

## 68.116 Service Validation

Test Patient360 → Service Identity → P360_ROLE → P360_WH → PROD_DB.



## 68.117 Common Mistakes

Avoid treating failover groups as backup; undefined RPO/RTO; no service
boundary; excessive scope; assuming all objects replicate; missing
dependency maps/lag monitoring/RPO alerts/authentication/integration
testing/ingestion routing/application routing/split-brain
protection/data-loss assessment/failback/DR testing/actual RPO-RTO
measurement/ownership; blind promotion; and blind refresh after logical
corruption.

## 68.118 Production Standards

Every failover group should map to a documented business service;
RPO/RTO should be defined first; accounts verified; secondary outside
required failure domain; supported objects validated; scope minimized;
external dependencies documented; DR security enforced; lag continuously
monitored; RPO alerts configured; refresh failures visible;
authentication/service accounts/warehouse capacity/integrations tested;
ingestion/application routing documented; single write authority
enforced; failover authorized; data-loss exposure communicated; logical
corruption handled safely; failback documented; failover/failback
tested; actual RPO/RTO measured; and ownership assigned.

## 68.119 SRE/DBRE Failover Group Checklist

Validate business service/owner/RPO/RTO;
accounts/regions/clouds/failure-domain separation; Snowflake
capability/object support; DR scope;
database/role/user/warehouse/integration inventories; external
dependencies; security/residency; primary/secondary groups; initial
refresh; database/data/roles/users/warehouses/authentication/service
accounts/integrations; schedule/lag monitoring/RPO alerts;
ingestion/application routing; split-brain prevention; failover
authority; failover/failback/logical-corruption runbooks; DR/failback
tests; actual RPO/RTO; and remediation tracking.

## 68.120 Operational Quick Reference

Define Service → Define RPO/RTO → Inventory Dependencies → Define
Failover Scope → Create Primary Group → Create Secondary → Initial
Refresh → Validate → Automate Replication → Monitor Lag → DR Test →
Incident → Assess/Authorize → Fence Primary → Promote → Route Workload →
Validate → Failback.

## 68.121 Key Takeaways

1.  Failover groups combine replication with controlled failover
    capabilities.
2.  Replication and failover are different operational actions.
3.  Failover groups are not backups.
4.  Logical corruption can propagate.
5.  Failover groups are only one layer of complete DR.
6.  Define service-level RPO before configuring replication.
7.  Define service-level RTO before designing failover.
8.  Measure actual replication lag.
9.  Do not equate schedule frequency with guaranteed RPO.
10. Define a clear service boundary.
11. Replicate only required objects.
12. Validate current supported object types.
13. Map external dependencies.
14. Place the secondary outside the required failure domain.
15. Treat the DR account as production.
16. Validate authentication.
17. Validate service accounts.
18. Validate warehouse capacity.
19. Test integrations end to end.
20. Explicitly redirect ingestion during DR.
21. Explicitly redirect applications during DR.
22. Prevent dual writers.
23. Establish a single write path before releasing application traffic.
24. Calculate data-loss exposure before promotion.
25. Promotion requires authorization.
26. Do not blindly fail over for logical corruption.
27. Preserve a clean secondary when useful for recovery.
28. Failback requires synchronization and controlled authority transfer.
29. DR tests must include both failover and failback.
30. Compare observed transaction exposure and elapsed recovery with the approved objectives.

## 68.122 Chapter completion checklist

- [ ] Distinguish a read-only rehearsal, planned switchover and emergency failover.
- [ ] Verify group identities, snapshot age, active refreshes and transaction completeness.
- [ ] Explain when a planned transition can be aborted safely.
- [ ] Verify a single primary and reconcile the new write before returning authority.
- [ ] Restore previously scheduled refreshes on every affected secondary.
- [ ] Record actual service recovery time, potential loss and outstanding remediation.

### Snowflake documentation

- [Failover procedure and scheduled refreshes](https://docs.snowflake.com/en/user-guide/account-replication-failover-failback)
- [Configure replication](https://docs.snowflake.com/en/user-guide/account-replication-config)
- [Supported objects and editions](https://docs.snowflake.com/en/user-guide/account-replication-intro)
- [ALTER FAILOVER GROUP](https://docs.snowflake.com/en/sql-reference/sql/alter-failover-group)
- [CREATE FAILOVER GROUP](https://docs.snowflake.com/en/sql-reference/sql/create-failover-group)
- [SHOW FAILOVER GROUPS](https://docs.snowflake.com/en/sql-reference/sql/show-failover-groups)
- [DROP FAILOVER GROUP](https://docs.snowflake.com/en/sql-reference/sql/drop-failover-group)
- [Refresh history](https://docs.snowflake.com/en/sql-reference/functions/replication_group_refresh_history)
- [Monitor replication](https://docs.snowflake.com/en/user-guide/account-replication-monitor)
- [Quiesce a primary failover group](https://docs.snowflake.com/en/user-guide/account-replication-quiesce-primary)

Next chapter — [Snowflake Cross-Region and Cross-Cloud Disaster Recovery](69-snowflake-cross-region-cross-cloud-disaster-recovery.md)
