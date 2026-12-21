# Chapter 70 — Snowflake Disaster Recovery Runbook & Testing

## 70.1 Choose the right recovery procedure

This runbook assumes account A normally accepts writes and account B is its recovery target. The examples use an existing Snowflake failover group. Run only the steps that match the incident or exercise.

| Situation | Start here | Stop condition |
| --- | --- | --- |
| Suspected outage | §§70.28–43 and emergency checklist §70.149 | Failure domain or recoverable state is unknown |
| Bad data or configuration | §§70.109–114 | A refresh may overwrite clean evidence |
| Non-disruptive rehearsal | §§70.115–139 and synthetic query §70.163 | No authority changes, production writes or routing changes |
| Authorized transition | §§70.55–89 | Writers are uncontrolled, refresh is active or target integrity is uncertain |
| Return to A | §§70.95–108 and §70.150 | Unreconciled writes or incomplete synchronization |

Replace angle-bracket placeholders with approved local identifiers. Keep separate account sessions. Confirm the role, account and region before each operational change. **Do not execute this chapter as a script.**

## 70.2 Define business recovery

For Patient360, recovery requires authenticated application access, an accurate patient summary, functioning ingestion, acceptable latency and business-owner acceptance. If only reporting is available, record degraded service until the agreed recovery criteria are met.

## 70.3 DR Must Be Executable

The recovery process must be documented, owned, tested, monitored,
repeatable, and measurable.

## 70.4 DR Must Be Tested Before an Incident

The first failover should never occur during the first real disaster.

## 70.5 Record objectives and observations separately

RPO and RTO are approved targets. Record observed recovery-point age, confirmed missing transactions, service interruption duration, technical promotion time and failback duration separately. Mark measurements unavailable when evidence is missing.

## 70.6 Business RPO

The exercise allows 30 minutes of potential data loss. Use the last contiguous, verified business checkpoint at the recovery site. A later event does not prove earlier events arrived.

## 70.7 Business RTO

The exercise allows 120 minutes from the start of service interruption to business acceptance. Incident declaration is a separate milestone.

## 70.8 Technical margin

An internal target of 20 minutes for snapshot age leaves ten minutes before the 30-minute business threshold. Check whether refresh retries and incident response can fit that margin.

## 70.9 Warning threshold

At 20 minutes, check active refreshes, failed jobs and source backlog. Assign an owner and record the next check.

## 70.10 Critical threshold

At 30 minutes, page the recovery owner and assess transaction-level exposure. Escalate unknown status independently. An operational alert at the boundary can be appropriate even when the acceptance criterion allows exactly 30 minutes.

## 70.11 Allocate the recovery window

| Activity | Budget | Cumulative minutes |
| --- | ---: | ---: |
| Detection | 10 | 10 |
| Assessment and decision | 15 | 25 |
| Snowflake promotion | 15 | 40 |
| Integration activation | 20 | 60 |
| Application routing | 20 | 80 |
| Validation | 20 | 100 |
| Contingency | 20 | 120 |

This illustrative sequential budget reserves 75 minutes for promotion through validation and 20 minutes of contingency. For an interruption at 10:00 UTC, decide by 10:25 to preserve both. Measure actual elapsed time from timestamps so parallel work is counted once.

## 70.12 Required Owners

Define Business Owner, Incident Commander, Snowflake Owner, Application
Owner, Network Owner, Security Owner, Data Pipeline Owner, and Cloud
Owner.

## 70.13 Failover authority

Record who authorizes the business risk and who executes the technical change. Confirm the operator holds FAILOVER on every secondary group being promoted. Connection promotion requires its own authority. Keep a named alternate and escalation contact.

## 70.14 Failback Authority

Failback also requires explicit authorization.

## 70.15 Escalation Path

Document primary/secondary on-call, engineering lead, incident
management, Snowflake Support, cloud-provider support, and business
leadership as applicable.

## 70.16 Snowflake Inventory

Maintain accounts, regions, clouds, databases, replication/failover
groups, roles, users, warehouses, integrations, network policies,
resource monitors, and shares.

## 70.17 External Inventory

Maintain applications, Kafka, Airflow, Databricks, Kubernetes, cloud
IAM, external storage, secrets, DNS, private connectivity, and
monitoring.

## 70.18 Dependency matrix

| Component | Owner | Evidence from recovery environment |
| --- | --- | --- |
| Databases and groups | DBRE | Local group identity, latest successful source snapshot and matching control rows |
| Identity and roles | Security | Correct user and role, successful login and denied restricted query |
| Warehouse | Data platform | Representative query meets latency and queue limits |
| Ingestion | Data Engineering | Checkpoints reconciled, one copy of the test event |
| Application | Application Engineering | New connection reaches B and completes the business workflow |
| Storage and secrets | Cloud operations | Approved control file read and credential retrieval |
| DNS and private endpoints | Network team | Application route and certificate checks from the recovery runtime |
| Monitoring | SRE | Test signal received by the designated on-call channel |

Assign actual responders before the drill. Keep raw security and transaction evidence in a restricted location.

## 70.19 Daily Readiness

Automatically monitor replication status, lag, refresh failures,
secondary availability, and critical object presence.

## 70.20 Weekly Readiness

Review RPO compliance, replication failure trends, DR capacity,
configuration drift, and open defects.

## 70.21 Monthly Readiness

Validate authentication, service-account access, critical queries,
warehouses, and integrations where practical and approved.

## 70.22 Quarterly/Scheduled DR Exercise

Perform controlled DR testing according to criticality and
organizational requirements.

## 70.23 DR Dashboard

Track primary/secondary account and region, replication/failover group,
last successful refresh, lag, refresh duration, failure count, RPO
target/status, and last DR/failover/failback tests.

## 70.24 Alert on exposure and missing evidence

For the illustrative objective, warn at 1,200 seconds of snapshot age and escalate at 1,800 seconds. Alert on failed refreshes and absent telemetry separately. Snapshot age is a monitoring signal. Business completeness requires §70.39.

## 70.25 Replication Failure Alert

Investigate failures immediately when they threaten DR readiness.

## 70.26 Configuration Drift

Monitor changes to groups, databases, roles, warehouses, integrations,
authentication, and network policies.

## 70.27 Production DR Readiness Checklist

-   [ ] RPO approved
-   [ ] RTO approved
-   [ ] Failure scenarios documented
-   [ ] Primary account documented
-   [ ] Secondary account documented
-   [ ] Replication healthy
-   [ ] Replication lag monitored
-   [ ] RPO alerts configured
-   [ ] Secondary data validated
-   [ ] RBAC validated
-   [ ] Authentication validated
-   [ ] Service accounts validated
-   [ ] Warehouses validated
-   [ ] Warehouse capacity tested
-   [ ] Integrations validated
-   [ ] Network validated
-   [ ] External storage validated
-   [ ] Ingestion DR documented
-   [ ] Application DR documented
-   [ ] Split-brain prevention documented
-   [ ] Failover authority documented
-   [ ] Failback authority documented
-   [ ] Runbook current
-   [ ] DR test current
-   [ ] Remediation items tracked

## 70.28 Possible DR Trigger

Examples include Snowflake regional outage, cloud-region outage,
extended account outage, regional network isolation, major
infrastructure failure, and application-region outage.

## 70.29 DR Is Not Always the Correct Response

Do not automatically fail over for a bad query, warehouse sizing issue,
user permission issue, application bug, logical corruption, or single
pipeline failure.

## 70.30 Classify the Incident

Determine what failed, what still works, failure domain, duration,
estimated recovery, whether data is still changing, and whether
replication is working.

## 70.31 Establish Incident Commander

One person coordinates decision making, communication, owners, timeline,
risk, and failover authorization.

## 70.32 Assign Technical Leads

Assign Snowflake, Application, Pipeline, Network, and Security leads as
required.

## 70.33 Create an incident timeline

Use UTC with the full date, including for incidents that cross midnight. Record the earliest confirmed service impact, detection, incident assignment, DR authorization, last completed snapshot, promotion, first validated application transaction, business acceptance and return to normal protection. Keep estimated times clearly marked.

## 70.34 Identify A if reachable

```sql
SELECT CURRENT_ORGANIZATION_NAME(), CURRENT_ACCOUNT_NAME(),
       CURRENT_REGION(), CURRENT_ROLE(), CURRENT_WAREHOUSE(),
       CURRENT_TIMESTAMP() AS observed_at;
```

Record the time zone or normalize timestamps to UTC. If A is unreachable, preserve the connection error and use independent acknowledgments. Do not record an unavailable query as zero missing data.

## 70.35 Determine primary availability

Compare the application path with a fresh administrative connection. Check a read-only control query, recent write acknowledgments, warehouse health and external dependencies. Avoid introducing a test write on a primary that might already have lost authority.

## 70.36 Determine Recovery Estimate

Obtain the best estimate from Snowflake, cloud provider, network team,
and internal platform team.

## 70.37 Compare the options against the deadline

Calculate the deadline from the start of service impact. Subtract the tested remaining activation time and contingency from that deadline to determine the latest decision time. If safe recovery cannot fit, escalate immediately and document the degraded-service option.

## 70.38 Inspect refresh history in B

Verify B using §70.44 first. Use a monitoring role with a privilege on the secondary group, approved compute and access to the named operations database. Replace the database identifier and the group name inside the quoted literal.

```sql
SELECT job_uuid, phase_name, start_time, end_time,
       primary_snapshot_timestamp, error
FROM TABLE(<OPS_DB>.INFORMATION_SCHEMA.REPLICATION_GROUP_REFRESH_HISTORY(
    '<LOCAL_SECONDARY_GROUP>'
))
ORDER BY start_time DESC;
```

Match phases by JOB_UUID. Use the primary snapshot timestamp of a job with a COMPLETED outcome. Record failed, canceled and active attempts separately. The default window covers 12 hours and retention is 14 days. If no usable history appears, check privileges and range. Treat the recovery point as unknown until confirmed.

## 70.39 Establish the target business boundary

Compare a frozen source manifest with the target by feed, partition and business key. Identify the last verified contiguous checkpoint in each required stream. Capture the oldest unresolved gap, duplicate keys and rejected batches. The weakest required stream can limit the service recovery point.

A maximum application timestamp can advance despite missing events. Use the reconciliation exercise in [Chapter 69](69-snowflake-cross-region-cross-cloud-disaster-recovery.md) and the control-row check in §70.48.

## 70.40 Determine the last source acknowledgment

If A is reachable, capture its last committed batch at the same cutoff. Otherwise use durable upstream acknowledgments, broker checkpoints or application logs. Distinguish acknowledged events from queued work. State the interval for which no independent evidence exists.

## 70.41 Estimate potential loss

At a 10:30 UTC interruption, a verified checkpoint through 10:17 is 13 minutes old. If the last source acknowledgment was 10:29, the observed difference between those two business checkpoints is 12 minutes. Neither value counts lost rows. Reconcile the missing keys and identify replayable events.

## 70.42 Compare against the approved objective

Use the interruption-to-checkpoint interval for this exercise. Thirteen minutes is within the 30-minute target only if all required feeds are validated through 10:17. Missing evidence makes the assessment unverified. Track residual loss after replay separately.

## 70.43 Communicate Data-Loss Exposure

Incident leadership should understand expected recovery point before
failover.

## 70.44 Verify B before using target results

```sql
SELECT CURRENT_ORGANIZATION_NAME(), CURRENT_ACCOUNT_NAME(),
       CURRENT_REGION(), CURRENT_ROLE(), CURRENT_WAREHOUSE(),
       CURRENT_TIMESTAMP() AS observed_at;
```

Match the approved organization, account, region, role and warehouse. Never infer target identity from a shared database name.

## 70.45 Verify the secondary group and database

```sql
SHOW FAILOVER GROUPS;
SHOW DATABASES LIKE '<DATABASE_NAME>';
```

Match exact object names. Underscores in LIKE act as wildcards. Confirm the expected primary relationship and IS_PRIMARY = FALSE on B before any promotion. A replication group without failover capability cannot be promoted.

## 70.46 Verify the approved control schema

```sql
SHOW SCHEMAS IN DATABASE <DATABASE_NAME>;
```

Use a pre-existing, replicated control schema with non-sensitive test data. For an isolated drill the synthetic ledger in [Chapter 68](68-snowflake-failover-groups.md) provides a concrete example.

## 70.47 Inspect the control table

```sql
DESCRIBE TABLE <DATABASE_NAME>.<CONTROL_SCHEMA>.<CONTROL_TABLE>;
```

The following ledger check expects EVENT_ID, ORIGIN and AMOUNT_CENTS. Adapt it to an approved business manifest before an incident. Skip it if that contract is unavailable and record the missing evidence.

## 70.48 Reconcile control rows

For the Chapter 68 fixture, run on B and compare to the frozen expected records. For a real exercise use the identifiers and cutoff captured in the test plan.

```sql
SELECT event_id, origin, amount_cents, COUNT(*) AS copies
FROM <DATABASE_NAME>.<CONTROL_SCHEMA>.<CONTROL_TABLE>
WHERE event_id IN (101, 102, 103)
GROUP BY event_id, origin, amount_cents
ORDER BY event_id;
```

Before the isolated exercise, expect exactly (101, A, 1250, 1) and (102, A, 750, 1). No result for 103 is expected until the authorized write. Missing or extra records, incorrect values and duplicate keys block acceptance. These three keys do not establish full production completeness.

## 70.49 Verify role privileges

```sql
SHOW GRANTS TO ROLE <APP_ROLE>;
```

Check database and schema USAGE, approved object privileges, warehouse access and inherited permissions. Compare with the reviewed access inventory.

## 70.50 Verify the intended identity

```sql
SHOW GRANTS TO USER <APP_USER>;
```

Run as an authorized operator. Test the actual application session separately. Record only the required evidence and keep grants out of public incident channels.

## 70.51 Verify compute readiness

```sql
SHOW WAREHOUSES LIKE '<WAREHOUSE_NAME>';
```

Verify the exact warehouse, available quota, auto-resume and owner. A replicated warehouse can arrive suspended. Confirm capacity by executing the approved read under the service identity.

## 70.52 Validate Authentication

Test administrator, application service account, and ETL service account
through approved procedures.

## 70.53 Validate Integrations

Test required storage, API, notification, and external-access
integrations.

## 70.54 Validate Network

Confirm application and operator connectivity.

## 70.55 Decision Inputs

Evaluate business impact, primary recovery estimate, remaining RTO,
secondary readiness, replication point, potential data loss, security
readiness, and application readiness.

## 70.56 Record the decision

Record UTC time, approver, estimated recovery on A, remaining budget, verified recovery point, potential loss and decision. If evidence is missing or exposure exceeds the agreed tolerance, hold promotion and escalate to the designated risk owner. Set a time for reassessment.

## 70.57 Do Not Promote Without Knowing Replication State

Promotion without understanding recovery point can cause unexpected data
loss.

## 70.58 Why Fencing Matters

Avoid simultaneous old-primary and new-primary writes.

## 70.59 Fencing Methods

Depending on architecture, stop ingestion, disable application writes,
remove credentials, change routing, disable jobs, or restrict network
access using safe approved mechanisms.

## 70.60 Require evidence of fencing

Record each writer, owner, stop time, last acknowledged offset and independent confirmation. NO or UNKNOWN blocks promotion and write release in this runbook. An unreachable region alone does not prove that workers stopped.

## 70.61 Prepare the transition

Use a preconfigured failover group on Business Critical Edition or higher. Verify FAILOVER privileges for promotion and REPLICATE for manual refresh. Coordinate every dependent group.

**Planned drill only, on A.** After draining writers, the authorized owner or FAILOVER role can quiesce the primary. In-flight writes can fail at commit. Check outstanding transactions and preserve retry evidence.

```sql
ALTER FAILOVER GROUP <LOCAL_PRIMARY_GROUP> SET READ_ONLY = TRUE;
```

**On B.** For a scheduled group, record its previous state and suspend scheduled refreshes under the authorized role. Check progress even for manual groups.

```sql
ALTER FAILOVER GROUP <LOCAL_SECONDARY_GROUP> SUSPEND;
```
```sql
SELECT phase_name, start_time, end_time
FROM TABLE(<OPS_DB>.INFORMATION_SCHEMA.REPLICATION_GROUP_REFRESH_PROGRESS('<LOCAL_SECONDARY_GROUP>'));
```

Wait for active work to finish and check refresh history. Avoid cancellation during metadata or data downloads. Resolve any inconsistent state before proceeding.

**Planned drill only, on B.** With a healthy, trusted and quiesced A, perform the final refresh and verify success and the frozen manifest. For an inaccessible A, skip source commands and the final refresh. Assess the last verified snapshot.

```sql
ALTER FAILOVER GROUP <LOCAL_SECONDARY_GROUP> REFRESH;
```

If a planned drill stops before promotion, confirm A is still the sole primary before clearing READ_ONLY on A and restoring prior schedules and writers. If authority is uncertain, keep both sides fenced.

## 70.62 Promote on B only

After approval, confirmed fencing, completed refresh checks and recovery-point assessment, issue once per approved target group.

```sql
ALTER FAILOVER GROUP <LOCAL_SECONDARY_GROUP> PRIMARY;
```

On a timeout or partial promotion, stop. Inspect group roles and query history before any retry. Keep traffic closed until every dependency has the intended authority.

## 70.63 Record Promotion

Record start/end, operator, result, request/query identifier, and
errors.

## 70.64 Verify authority and restore protection

Run on B and inspect all affected groups.

```sql
SHOW FAILOVER GROUPS;
```

Require IS_PRIMARY = TRUE and IS_PRIMARY_READ_ONLY = FALSE on B. Confirm A is secondary when accessible. Promotion suspends scheduled refreshes on secondary groups. For each secondary, follow §§70.97–98 before resuming its schedule. Track any unavailable replica as degraded protection.

## 70.65 Validate Database

```sql
SHOW DATABASES;
```

## 70.66 Validate the recoverable boundary

Repeat §70.48 and compare every critical feed with its independent manifest before replay. Save this baseline separately. A recent update timestamp can hide missing batches.

## 70.67 Validate Representative Records

Select known records from critical datasets.

## 70.68 Validate Read

Run a safe representative query.

## 70.69 Prove the new write path in an isolated drill

Only in the authorized Chapter 68 lab, with B verified writable, a single test writer and event 103 confirmed absent, use a fresh autocommit session.

```sql
INSERT INTO <DATABASE_NAME>.<CONTROL_SCHEMA>.<CONTROL_TABLE> (event_id, origin, amount_cents)
VALUES (103, 'B', 500);
```

Repeat §70.48 from a second session. Expect the original two rows plus (103, B, 500, 1). After an uncertain response, verify the outcome before considering a retry. In production use the approved service canary and never insert these sample rows.

## 70.70 Validate RBAC

Test actual production roles.

## 70.71 Validate Warehouse

Confirm required warehouses execute queries.

## 70.72 Scale Warehouses

Scale reduced passive capacity to production requirement.

## 70.73 Validate Multi-Cluster Settings

Confirm concurrency settings where applicable.

## 70.74 Validate Resource Controls

Confirm required cost/resource controls.

## 70.75 Storage Integration

Validate Snowflake → cloud identity → storage.

## 70.76 API Integration

Validate API connectivity and authentication.

## 70.77 Notification Integration

Validate notification destinations.

## 70.78 External Access

Validate required outbound connectivity.

## 70.79 Kafka

Redirect approved connectors and validate account, authentication, role,
warehouse, database, and network.

## 70.80 Restart batch pipelines

Start one approved job from its reconciled checkpoint. Verify file manifests, duplicate handling and downstream counts before releasing the remaining jobs.

## 70.81 Prevent Duplicate Pipelines

Verify old pipelines are fenced before DR pipelines write.

## 70.82 Validate New Data

Confirm new source data reaches DR Snowflake.

## 70.83 Route applications to B

For Client Redirect, the connection owner must separately verify and promote the intended connection as described in Chapter 69. For private connectivity verify private DNS and OCSP routing. For direct endpoints update the approved account configuration. Recycle connection pools and run §70.44 through a fresh application connection before admitting traffic.

## 70.84 Validate Secret

Confirm approved DR credential.

## 70.85 Validate Connection

Application-to-Snowflake authentication must succeed.

## 70.86 Validate Application Workflow

Test critical business workflows.

## 70.87 Minimum Smoke Test

Validate login, critical query, read, write, warehouse, ingestion,
application, and monitoring.

## 70.88 Business Validation

Technical success does not equal business recovery. Obtain
service/business-owner confirmation.

## 70.89 Recovery Time

Record incident start, DR declaration, Snowflake promotion, application
recovery, and business validation.

## 70.90 Measure elapsed recovery time

In §70.139 the interruption starts at 10:00 UTC and business acceptance occurs at 11:00. Compare 60 minutes with the 120-minute objective. Track the separate 52-minute interval from declaration for incident review.

## 70.91 Measure recovery-point age

Compare the interruption with the oldest verified common recovery boundary across required feeds. For Patient360, 10:00 minus 09:54 gives six minutes. The gap to the 09:59 acknowledgment is five minutes. Report missing records and replay outcomes separately.

## 70.92 DR Is Now Production

After failover, the DR environment is production.

## 70.93 Monitor Closely

Watch warehouse load, query latency, queueing, ingestion, errors,
application latency, and integration failures.

## 70.94 Preserve Incident Evidence

Keep logs, query IDs, replication status, timeline, screenshots, error
messages, and change records according to policy.

## 70.95 Do Not Rush Failback

Fail back only after the original environment is stable.

## 70.96 Restore Original Environment

Validate Snowflake, cloud, network, identity, storage, and application
infrastructure.

## 70.97 Protect divergent changes before refreshing A

Keep A fenced. Confirm B is primary and A secondary. Before any refresh, preserve evidence of A-only commits, reconcile missing events with the source owner and approve replay or disposition. A refresh can overwrite the only remaining copy. Stop if any divergence is unresolved.

## 70.98 Restore protection from B

After reconciliation, on each verified secondary refresh from B, verify successful history and compare manifests. In the drill, require exactly one matching event 103 on A.

```sql
ALTER FAILOVER GROUP <LOCAL_SECONDARY_GROUP> REFRESH;
```

For previously active scheduled secondaries only, restore the schedule locally and observe a successful scheduled cycle. Keep intentionally manual groups manual.

```sql
ALTER FAILOVER GROUP <LOCAL_SECONDARY_GROUP> RESUME;
```

## 70.99 Validate Recovered Environment

Repeat pre-failover validation.

## 70.100 Failback Decision

Evaluate stability, synchronization, business timing, change freeze,
application readiness, and risk.

## 70.101 Schedule Failback

Prefer a controlled maintenance/change window where practical.

## 70.102 Drain B

After authorization, stop writers on B, capture offsets and quiesce B using the primary step in §70.61. Keep A closed to clients.

## 70.103 Synchronize A

Apply the secondary steps in §70.61 on A. Pause schedules, wait for current work, refresh from B and verify the last committed manifest including event 103 in the drill. A mismatch stops failback.

## 70.104 Promote A

Apply §§70.62–64 with A as the target. Confirm A writable and B secondary. If the outcome is uncertain, freeze routing and investigate. After promotion any reversal requires another controlled transition.

## 70.105 Redirect ingestion

Resume a single producer against A from the verified checkpoint. Reconcile counts before scaling up.

## 70.106 Redirect applications

Repeat §70.83 toward A and verify fresh sessions, then increase traffic gradually.

## 70.107 Validate Service

Repeat authentication, read, write, ingestion, application, and
monitoring checks.

## 70.108 Restore DR posture

Repeat §§70.97–98 with A as primary and B as secondary. Restore previously active schedules across affected accounts. Verify a new checkpoint on B and test lag alerts before closing the change.

## 70.109 DR Runbook Is Different for Logical Corruption

Do not automatically use regional failover for DELETE, DROP, bad UPDATE,
bad deployment, or incorrect RBAC.

## 70.110 Stop the Cause

Disable the destructive process first.

## 70.111 Determine Corruption Time

Record timestamp, query ID, user, job, and deployment.

## 70.112 Check Secondary State

Determine whether corruption already replicated.

## 70.113 Preserve clean evidence

Pause scheduled refreshes on affected secondaries with authorization, check for active refreshes and preserve an approved clean copy before further synchronization. A schedule pause alone cannot establish that a snapshot is clean.

## 70.114 Evaluate Recovery Options

Consider Time Travel, historical clone, UNDROP, selective restore,
source replay, and preserved secondary.

## 70.115 Testing Levels

1.  Documentation Review
2.  Component Validation
3.  Replication Validation
4.  Technical Failover
5.  Application Failover
6.  Full Business DR Exercise

## 70.116 Level 1 — Documentation Review

Verify owners, contacts, commands, account identifiers, regions,
dependencies, runbooks, and escalations.

## 70.117 Level 2 — Component Validation

Test authentication, warehouses, network, integrations, and service
accounts.

## 70.118 Level 3 — Replication Validation

Validate refresh, lag, data, objects, and alerts.

## 70.119 Level 4 — Technical Failover

Promote secondary under controlled testing and validate Snowflake.

## 70.120 Level 5 — Application Failover

Redirect ingestion and applications.

## 70.121 Level 6 — Full Business Exercise

Test complete service with business validation and controlled failback.

## 70.122 Test Change Record

Create an approved change/test record.

## 70.123 Test Objectives

Define RPO/RTO targets, components, expected outcome, success criteria,
and rollback criteria.

## 70.124 Test Participants

Include DBRE/SRE, Application, Data Engineering, Cloud, Network,
Security, Incident Management, and Business Owner as required.

## 70.125 Test Timeline

Define start, failover, validation, business test, failback, and end.

## 70.126 Test Communication

Notify affected stakeholders before the exercise.

## 70.127 Capture Baseline

Record primary/secondary data points, lag, warehouse state, and
application state.

## 70.128 Simulate failure

For a tabletop, give participants the timeline in §70.139 one event at a time. Use synthetic inputs and leave live schedules, routing and writers unchanged. A planned switch with final synchronization cannot demonstrate recovery from an unavailable primary.

## 70.129 Execute Runbook Exactly

Follow documented procedure. Required improvisation identifies a runbook
gap.

## 70.130 Record Every Step

Capture step, start/end time, owner, result, and issue.

## 70.131 Measure Failover Time

Measure Snowflake failover separately from full service recovery.

## 70.132 Measure Application Recovery

Track when the application becomes operational.

## 70.133 Measure Actual RPO

Compare source and recovered business-data points.

## 70.134 Measure Actual RTO

Measure end-to-end recovery.

## 70.135 Test the return path

For an approved full exercise, use §70.150. For a tabletop, describe the decision and mark the actual transition NOT EXERCISED.

## 70.136 Score each required control

Record PASS for confirmed evidence within target, FAIL for an observed breach, UNVERIFIED for insufficient evidence and NOT EXERCISED for omitted steps. A required control without a pass prevents full sign-off.

| Control | Required evidence |
| --- | --- |
| Data recovery | All feeds reconciled, checkpoint age at most 1,800 seconds |
| Service recovery | Business workflow accepted within 7,200 seconds of interruption |
| Single writer | Fencing log and verified group state before traffic release |
| Service access | Actual identities, permissions, compute and integrations tested |
| Processing | Ingestion offsets, duplicate checks, application results and monitoring |
| Return path | Failback verified and expected refresh cycles observed |

## 70.137 Failed Test

A failed DR test is valuable if defects are identified and remediated.
Do not hide failed acceptance criteria.

## 70.138 Test Summary

Document test date, scenario, participants, primary/secondary,
target/actual RPO, target/actual RTO, and overall result.

## 70.139 Patient360 exercise timeline

| UTC | Evidence or decision |
| --- | --- |
| 09:54 | Common verified checkpoint on B |
| 09:59 | Last confirmed acknowledgment on A |
| 10:00 | Service interrupted |
| 10:03 | Monitoring alert |
| 10:08 | DR declared |
| 10:15 | Failover authorized |
| 10:20 | B promoted after fencing |
| 10:30 | Technical checks complete |
| 10:42 | Ingestion verified |
| 10:52 | Application connected |
| 11:00 | Business workflow accepted |

This example ends at service recovery. Failback remains NOT EXERCISED.

## 70.140 Findings

Classify Critical, High, Medium, Low, or Improvement.

## 70.141 Remediation

Every issue should have owner, priority, due date, and status.

## 70.142 Secondary Not Ready

Check replication state, lag, objects, Snowflake service status, and
account access.

## 70.143 Authentication Failure

Check account identifier, SSO, MFA, OAuth, key pair, network policy, and
IdP.

## 70.144 Warehouse Failure

Check warehouse existence, privileges, state, resource monitor, and
capacity.

## 70.145 Integration Failure

Check Snowflake configuration and external cloud/network dependencies.

## 70.146 Ingestion Failure

Check target account, credentials, role, warehouse, database, connector,
and network.

## 70.147 Application Failure

Check endpoint, secret, authentication, role, warehouse, network, and
configuration.

## 70.148 Performance Degradation

Check warehouse size, concurrency, queueing, cache warm-up, query
profile, and external latency.

## 70.149 Emergency failover checklist

1. Assign command, record interruption time and classify the incident. For suspected corruption use §§70.109–114.
2. Compare A’s recovery estimate with the remaining budget. Check B’s identity, access, capacity, refresh state and reconciled checkpoint.
3. Record authorization and verify every writer is fenced. Stop on unknown authority or integrity.
4. Follow §§70.61–64 for the applicable scenario. Confirm all groups before opening traffic.
5. Verify data, integrations and canary operations. Restart ingestion from verified offsets, then redirect applications and obtain business acceptance.
6. Record both recovery measures, monitor B and restore secondary protection under §§70.97–98 as soon as safe.

## 70.150 Controlled failback checklist

1. Confirm A is stable, preserve divergent data and verify synchronization from B.
2. Obtain approval, drain B and refresh A to the frozen checkpoint. Stop on mismatch.
3. Promote A under §§70.102–104. Verify sole authority before moving ingestion and application traffic.
4. Reconcile processing, obtain business acceptance and restore protection on all secondaries. Record findings and remediation owners.

## 70.151 Patient360 tabletop scenario

Assume a regional interruption in AWS US East with an existing recovery account in AWS US West. The business approves a 30-minute RPO and a two-hour RTO. All times are UTC on the same day.

## 70.152 Incident

At 10:00 the primary region becomes unavailable.

## 70.153 Detection

Monitoring alerts at 10:03.

## 70.154 Incident declaration

At 10:08 the incident commander declares DR and opens the decision log.

## 70.155 Replication assessment

B contains all required batches through 09:54. Independent source evidence confirms acknowledgments through 09:59. Identify the affected keys and replay options before restart.

## 70.156 Recovery estimate

The regional recovery estimate exceeds three hours. At 10:15 the authorized decision maker approves failover within the §70.11 budget. Operators verify fencing, snapshot integrity and target readiness before promotion.

## 70.157 Failover

At 10:20 the secondary is promoted.

## 70.158 Snowflake Validation

Complete by 10:30.

## 70.159 Ingestion Recovery

Kafka/ETL switched by 10:42.

## 70.160 Application Recovery

Patient360 switched to DR by 10:52.

## 70.161 Business Validation

Completed at 11:00.

## 70.162 Compare restoration with the RTO

The 60-minute interruption uses half of the 120-minute budget. Starting at declaration would omit eight minutes of customer impact.

## 70.163 Check the RPO and RTO with synthetic inputs

This read-only example uses UTC values without timezone offsets at whole-second precision. The two flags represent independent evidence for the checkpoint and business acceptance. Set the relevant flag to FALSE when evidence is missing.

```sql
WITH inputs AS (
  SELECT TO_TIMESTAMP_NTZ('2026-01-15 09:54:00') AS checkpoint_at,
         TO_TIMESTAMP_NTZ('2026-01-15 09:59:00') AS acknowledged_at,
         TO_TIMESTAMP_NTZ('2026-01-15 10:00:00') AS outage_at,
         TO_TIMESTAMP_NTZ('2026-01-15 10:08:00') AS declared_at,
         TO_TIMESTAMP_NTZ('2026-01-15 11:00:00') AS restored_at,
         TRUE AS checkpoint_verified, TRUE AS business_verified
), elapsed AS (
  SELECT DATEDIFF('second', checkpoint_at, acknowledged_at) AS gap_s,
         DATEDIFF('second', checkpoint_at, outage_at) AS age_s,
         DATEDIFF('second', outage_at, restored_at) AS recovery_s,
         DATEDIFF('second', declared_at, restored_at) AS response_s,
         checkpoint_verified, business_verified
  FROM inputs
)
SELECT gap_s, age_s, recovery_s, response_s,
       CASE WHEN NOT COALESCE(checkpoint_verified, FALSE)
                  OR gap_s IS NULL OR age_s IS NULL OR gap_s < 0 OR gap_s > age_s
            THEN 'UNVERIFIED'
            WHEN age_s <= 1800 THEN 'PASS' ELSE 'FAIL' END AS rpo_result,
       CASE WHEN NOT COALESCE(business_verified, FALSE)
                  OR recovery_s IS NULL OR response_s IS NULL
                  OR response_s < 0 OR response_s > recovery_s
            THEN 'UNVERIFIED'
            WHEN recovery_s <= 7200 THEN 'PASS' ELSE 'FAIL' END AS rto_result
FROM elapsed;
```

Expect 300 seconds between checkpoints, 360 seconds of recovery-point age, 3,600 seconds of interruption and 3,120 seconds from declaration. Both timing checks pass for these inputs. The full exercise still requires §70.136 evidence.

## 70.164 Common mistakes

A successful refresh can contain incomplete inputs. A working administrator login can conceal an application access failure. A successful promotion can leave clients connected to the old account. Test each boundary independently.

## 70.165 Production standards

Maintain an owned, versioned runbook with business-approved targets, tested recovery roles, failure scenarios, escalation contacts and an inventory of external dependencies. Review changes after every incident or exercise.

## 70.166 SRE/DBRE DR Checklist

-   [ ] Business service identified
-   [ ] Business owner assigned
-   [ ] DR owner assigned
-   [ ] RPO approved
-   [ ] RTO approved
-   [ ] Failure scenarios documented
-   [ ] Primary documented
-   [ ] Secondary documented
-   [ ] Dependency matrix current
-   [ ] Replication configured
-   [ ] Replication monitored
-   [ ] Lag monitored
-   [ ] RPO alerts configured
-   [ ] Secondary data validated
-   [ ] RBAC validated
-   [ ] Authentication validated
-   [ ] Service accounts validated
-   [ ] Warehouses validated
-   [ ] DR capacity tested
-   [ ] Integrations validated
-   [ ] Network validated
-   [ ] External storage validated
-   [ ] Ingestion DR documented
-   [ ] Application DR documented
-   [ ] Split-brain controls documented
-   [ ] Failover authority documented
-   [ ] Failback authority documented
-   [ ] Emergency failover runbook complete
-   [ ] Emergency failback runbook complete
-   [ ] Logical corruption runbook complete
-   [ ] DR test plan complete
-   [ ] DR test executed
-   [ ] Failback tested
-   [ ] Actual RPO measured
-   [ ] Actual RTO measured
-   [ ] Test report completed
-   [ ] Remediation tracked
-   [ ] Runbook updated

## 70.167 Operational quick reference

Use §70.149 for a regional outage, §70.113 for a potentially clean secondary, §70.150 for failback and §70.136 for sign-off.

## 70.168 Key takeaways

Establish one writer, prove the recoverable data boundary and measure restoration through the business workflow. Verify the return path and replication schedules before declaring the exercise complete.

## 70.169 Chapter completion checklist

- [ ] Explain why the five-minute transaction gap differs from the six-minute checkpoint age.
- [ ] Identify the evidence needed to authorize promotion and reopen traffic.
- [ ] Explain how to preserve A-only commits before reverse synchronization.
- [ ] Score the tabletop separately from a live failover and failback.

### Snowflake documentation

- [Failover and restoring schedules](https://docs.snowflake.com/en/user-guide/account-replication-failover-failback)
- [Client Redirect and private DNS](https://docs.snowflake.com/en/user-guide/client-redirect)
- [SHOW FAILOVER GROUPS](https://docs.snowflake.com/en/sql-reference/sql/show-failover-groups)
- [Refresh history](https://docs.snowflake.com/en/sql-reference/functions/replication_group_refresh_history)
- [Quiesce a primary failover group](https://docs.snowflake.com/en/user-guide/account-replication-quiesce-primary)
- [ALTER FAILOVER GROUP](https://docs.snowflake.com/en/sql-reference/sql/alter-failover-group)
- [Refresh progress](https://docs.snowflake.com/en/sql-reference/functions/replication_group_refresh_progress)
- [DATEDIFF](https://docs.snowflake.com/en/sql-reference/functions/datediff)

### Related chapters

[Database replication](66-snowflake-database-replication.md) · [Account replication](67-snowflake-account-replication.md) · [Failover groups](68-snowflake-failover-groups.md) · [Cross-region and cross-cloud DR](69-snowflake-cross-region-cross-cloud-disaster-recovery.md)

Next chapter — [SnowSQL and Snowflake CLI](71-snowsql-snowflake-cli.md)
