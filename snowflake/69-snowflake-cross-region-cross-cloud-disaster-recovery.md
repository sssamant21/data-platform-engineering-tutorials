# Chapter 69 — Snowflake Cross-Region / Cross-Cloud Disaster Recovery

## 69.1 Overview

A regional outage can leave Snowflake data available in a second account while the application still points to the failed endpoint. This chapter follows a recovery from account A to account B and checks the complete path from client login to the next committed event.

| Task | Sections |
| --- | --- |
| Choose a failure domain and inventory dependencies | §§69.7–26 |
| Verify network, identity, storage and routing | §§69.27–53 |
| Decide whether to activate recovery | §§69.70–81 |
| Return to the original region | §§69.85–89 |
| Rehearse recovery with synthetic events | §§69.110–117 |

For a tabletop review use the read-only checks and synthetic query only. The promotion statements in §§69.76 and 69.80 change service authority and routing. Reserve them for an authorized transition. Replace angle-bracket identifiers with verified local names and run each step separately.

## 69.2 What Cross-Region DR Protects Against

Cross-region DR can help address regional Snowflake service disruption,
cloud-region outage, regional networking disruption, major
infrastructure failure, extended regional service degradation, and
business-continuity requirements.

## 69.3 What Cross-Cloud DR Adds

Cross-cloud DR can reduce dependence on a single cloud provider.
However, it introduces additional IAM, networking, storage,
private-connectivity, secrets, application-infrastructure, and
operational complexity.

## 69.4 DR Is a Service Capability

Do not design DR only around whether a database exists in another
region. The goal is for the business service to operate from another
region/cloud.

## 69.5 Recovery point objective (RPO)

A 30-minute RPO allows at most 30 minutes of data-loss exposure. Measure from the last verified complete business checkpoint to the interruption. Track earlier gaps and recoverable replay data separately.

## 69.6 Recovery time objective (RTO)

A two-hour RTO allows two hours from business interruption to accepted service. The clock includes detection, escalation, promotion, routing, backlog handling and validation.

## 69.7 Define Failure Scenarios

Document whether DR must cover Snowflake account issues, Snowflake
regional issues, AWS/Azure/GCP regional outages, network isolation,
cloud-provider outages, or application-region outages.



## 69.8 Same cloud, different regions

For example, place account A in AWS us-east-1 and account B in AWS us-west-2. Verify that application compute, identity access, network paths and ingestion can all operate without us-east-1.

## 69.9 Different clouds

For an AWS-to-Azure recovery, map every required operation to the infrastructure available in Azure. If the recovery application still retrieves its only credentials from AWS, a broader AWS disruption can prevent recovery despite a healthy Snowflake replica.

## 69.10 Multi-Region Multi-Cloud

Large enterprises may maintain a primary plus regional and cloud-level
DR targets. This increases complexity and should be justified by
business requirements.

## 69.11 Avoid DR for DR's Sake

Additional targets increase cost, security scope, monitoring, testing,
operational complexity, failover decisions, and data-governance
requirements.



## 69.12 Understand Failure Domains

Possible failure domains include database, Snowflake account, Snowflake
region, cloud region, cloud provider, corporate network, identity
provider, and application region.

## 69.13 Match the design to the outage

| Failure | First check | Decision |
| --- | --- | --- |
| One application region fails | Can the recovery application still use the healthy Snowflake primary? | Move application traffic if the remaining path is supported |
| Snowflake primary region is unavailable | Can B authenticate clients and serve an acceptable snapshot? | Assess group promotion and client routing |
| Shared identity provider fails | Can either site authenticate the required service identity? | Restore identity access or use a tested recovery method |
| Bad data reaches both regions | Which clean point predates the change? | Use logical recovery under §69.109 |
| Primary cloud is unavailable | Can B operate without any critical service in that cloud? | Validate each dependency before claiming cloud independence |

## 69.14 Cloud-Provider Failure

If the requirement is to survive a broader AWS dependency failure,
another cloud may be considered.

## 69.15 Independent Dependencies

True cross-cloud DR may require independent cloud IAM, networking,
secrets, storage, application compute, monitoring, DNS, and security
controls.



## 69.16 Secondary Region Selection

Evaluate Snowflake support, distance, latency, data residency,
compliance, cloud services, application infrastructure, network
connectivity, cost, and operational skill.

## 69.17 Data Residency

Validate legal, regulatory, contractual, and organizational requirements
before replicating data between regions or countries.

## 69.18 Healthcare Data

PHI replicated to DR remains PHI. Apply required security and compliance controls, including approved geography, encryption, identity boundaries, audit retention, access reviews, and business-associate/processor agreements where applicable. Cross-cloud replication does not automatically replicate cloud IAM policies, external secrets, network endpoints, or external storage permissions.

## 69.19 Verify both Snowflake locations

In separate sessions run the identity query on A and B. Record the outputs and compare them with the approved inventory. The client connection test in §69.48 must ultimately reach the intended target.

```sql
SELECT CURRENT_ORGANIZATION_NAME(), CURRENT_ACCOUNT_NAME(),
       CURRENT_ACCOUNT(), CURRENT_REGION(), CURRENT_ROLE(), CURRENT_WAREHOUSE();
```

Both accounts must belong to the same Snowflake organization. Verify different regions for regional protection and different cloud providers for a cross-cloud exercise. A Snowflake region group is a separate boundary. Contact Snowflake Support to enable replication between region groups, such as commercial and government environments.

In a replication-enabled account, use ACCOUNTADMIN for the first inventory command. Check both accounts and their regions. Verify actual group relationships with the other commands.

```sql
SHOW REPLICATION ACCOUNTS;
SHOW REPLICATION GROUPS;
SHOW FAILOVER GROUPS;
```

Stop on missing authorization, unexpected primary status or an unresolved region mismatch.

## 69.20 Database replication

A database-only replication group provides a read-only secondary across supported editions. It cannot be promoted. This can meet a reporting contingency while leaving write services unavailable. See [Chapter 66](66-snowflake-database-replication.md).

## 69.21 Account replication

Inventory each selected account object type. USERS, ROLES and WAREHOUSES can include entire account-wide categories. ALLOWED_DATABASES does not narrow those categories. Review target-only objects and first-refresh behavior in [Chapter 67](67-snowflake-account-replication.md).

## 69.22 Failover groups

A failover group supports controlled transfer of write authority and requires Business Critical Edition or higher. Preconfigure the secondary, refresh it and verify the operator’s FAILOVER authority in each direction. [Chapter 68](68-snowflake-failover-groups.md) covers setup, planned write suspension and promotion.

## 69.23 Choose a recovery scope

List each business operation that must survive. For every operation record its data group, grants, compute, client endpoint, upstream source and external dependencies. If multiple groups support one transaction, reconcile their business cutoffs before releasing writes. A recent snapshot in one group cannot establish consistency across the others.

## 69.24 Inventory Service Dependencies

Inventory databases, roles, users, warehouses, integrations,
authentication, network, ingestion, applications, external storage,
secrets, and monitoring.

## 69.25 Classify Dependencies

Classify each dependency as Snowflake replicated, Snowflake manually
recreated, external DR dependency, or not required during DR.

## 69.26 Dependency matrix

| Component | Recovery owner | Evidence required before traffic |
| --- | --- | --- |
| Snowflake data | DBRE | Verified primary for each group and contiguous batch manifest |
| Service identity | Identity team | New authenticated session in B using the normal application method |
| Warehouse | Data platform | Expected role, capacity, quota and representative query latency |
| Connection URL | Network and application teams | Fresh pooled connection reports B’s account and region |
| Cloud storage | Cloud operations | Read the expected synthetic object using target trust and key access |
| Kafka and batch jobs | Data Engineering | Single writer, partition checkpoints and controlled replay |
| Application | Application Engineering | Synthetic user workflow reaches B and returns the expected result |
| Observability | SRE | Recovery-side alerts reach the on-call team during isolation |

Replace the illustrative owner labels with named responders and escalation contacts. Record the latest successful test, UTC timestamp and unresolved risks for each row.

## 69.27 Network DR

Validate DNS, firewall, private connectivity, allow lists, network
policies, corporate routing, VPN, and proxy access to the secondary.

## 69.28 Private connectivity

Target accounts do not inherit private connectivity or Tri-Secret Secure by default. Provision required endpoints and security controls ahead of time. From the recovery runtime verify private DNS, certificate validation, network policy and a fresh application login. Validate the intended route without relying on fallback to a public endpoint.

## 69.29 Cross-Cloud Networking

AWS and Azure DR paths may require completely separate connectivity.
Both must be tested.



## 69.30 Identity Is a DR Dependency

Users must be able to authenticate during the incident.

## 69.31 Test human access

Test sign-in to B with a named operator. Confirm identity-provider routing, account assignment and network access. Users enrolled in Snowflake MFA on A must separately enroll in each target account. Complete the recovery enrollment exercise before an incident.

## 69.32 Identity Provider Failure

If both Snowflake accounts rely exclusively on the same unavailable IdP,
Snowflake DR may still be inaccessible.

## 69.33 Service Accounts

Test authentication, key pair/OAuth, role, warehouse, network access,
and account identifier.

## 69.34 Secrets

Different clouds may use different secret stores. Define secure
provisioning for DR credentials.



## 69.35 Cloud IAM Does Not Replicate Automatically

Snowflake replication does not automatically reproduce external cloud
IAM.

## 69.36 AWS trust check

Inspect the target storage integration and verify its generated principal and external ID against the approved AWS role trust policy. Verify read permission on the recovery prefix and decryption permission where required. Test with a non-sensitive control file.

## 69.37 Azure trust check

Confirm the Snowflake storage integration’s service principal, tenant consent and container access in the recovery environment. Validate firewall or private endpoint rules separately. Read a known synthetic object through the approved access path.

## 69.38 Cross-Cloud Mapping

Do not assume AWS IAM roles and Azure managed identities are
interchangeable. Map equivalent permissions explicitly.



## 69.39 External stages and pipes

An external stage normally references a particular cloud storage location. Replicating its definition does not make the underlying files available in another region. Establish trust for secondary storage integrations before failover. When switching storage locations, verify the stage mapping and redirect auto-ingest events to the matching queue. Check whether secondary directory-table refresh needs separate configuration.

## 69.40 Same-Region Storage Risk

A Snowflake DR account in us-west may still fail ingestion if its only
source S3 bucket is unavailable in us-east.

## 69.41 Prove storage recovery

Compare file names, versions, sizes and completion markers with the last committed load manifest. Test a read from the intended recovery location. A successful list operation does not prove the service can decrypt a file or receive a new event. Preserve evidence for files delivered during the transition.

## 69.42 Ingestion authority

During normal operation only A accepts pipeline writes. Keep target writers paused until B is confirmed primary. Before enabling the recovery connector, record its target account, topic, partition, last contiguous loaded position and next replay position. A read-only secondary cannot accept application ingestion.

## 69.43 Kafka

Plan connector target, credentials, Snowflake account, role, warehouse,
database, and network path.

## 69.44 Batch Pipelines

Validate Airflow, Databricks, Glue, ADF, Kubernetes CronJobs, Lambda,
and custom ETL.

## 69.45 Reconcile before replay

Use a stable source event key and compare committed target events with independent producer evidence. The largest observed sequence can hide a gap. Determine the next position per partition from the verified checkpoint and the connector’s offset semantics. Reconcile duplicates before restarting general ingestion. See §69.117 for a synthetic gap test.

## 69.46 Snowflake DR Without Application DR Is Incomplete

A healthy Snowflake secondary does not restore the business service if
the application region remains unavailable.

## 69.47 Application Secondary

Critical applications may require secondary compute, container platform,
load balancer, secrets, configuration, networking, and monitoring.

## 69.48 Verify the route from the application

From the recovery application runtime, open a new session against the direct target endpoint for readiness testing. After the approved routing change, open another session through the application’s normal connection settings.

```sql
SELECT CURRENT_ACCOUNT_NAME() AS connected_account,
       CURRENT_REGION() AS connected_region,
       CURRENT_ROLE() AS active_role,
       CURRENT_WAREHOUSE() AS active_warehouse;
```

Check the exact account, region, role and warehouse. Repeat from each application pool after recycling stale connections. A successful administrator worksheet in B proves only that session’s route.

## 69.49 Snowflake Client Redirect

Client Redirect requires Business Critical Edition or higher, supported clients and a connection object configured in advance. The application must use its connection URL. A hard-coded account URL bypasses that mechanism. Inspect the configured connections in each account.

```sql
SHOW CONNECTIONS;
```

Check the local connection name, primary status, account and region. Confirm the target operator has FAILOVER on the connection independently of the failover group. With private connectivity, preplan the connection URL and OCSP DNS record changes. If Client Redirect is absent, maintain a tested configuration and connection-pool rollover procedure.

## 69.50 Inspect replication from B

Use an authorized monitoring role, an existing local operations database and a warehouse. Replace the database and local secondary group placeholders. This query runs on B before promotion and on A with its local group name after the direction changes.

```sql
SELECT job_uuid, phase_name, start_time, end_time,
       primary_snapshot_timestamp, error
FROM TABLE(<OPS_DB>.INFORMATION_SCHEMA.REPLICATION_GROUP_REFRESH_HISTORY(
    '<LOCAL_SECONDARY_GROUP>'
))
ORDER BY start_time DESC;
```

Correlate phases by JOB_UUID. Use the source snapshot of a completed job for age calculations. Failed or running attempts must not advance the recovery point. The default history window is 12 hours. Missing evidence means unknown readiness. Record source, destination, latest successful snapshot, last attempt and failure details per group.

## 69.51 Service Readiness Dashboard

Also track authentication, warehouses, integrations, network, ingestion,
application DR, external storage, and monitoring.

## 69.52 Replication lag alert

For a 30-minute objective, a warning at 20 minutes leaves ten minutes to investigate and recover. Move the warning earlier if the measured retry time is longer. Escalate a suspected breach at 30 minutes. Alert separately on failures and missing telemetry.

## 69.53 DR Readiness Is More Than Green Replication

Replication can be healthy while SSO, Kafka, warehouses, private
connectivity, or application connectivity is broken. Use synthetic
readiness checks.



## 69.54 DR Capacity

Decide whether DR is hot, warm, or cold.

## 69.55 Hot DR

Fast RTO but higher steady-state cost.

## 69.56 Warm DR

Core infrastructure exists but some scaling/activation is required.

## 69.57 Cold DR

Infrastructure is created or substantially configured during the
incident, reducing steady-state cost but increasing RTO and operational
risk.

## 69.58 Warehouse Capacity

A DR X-Small warehouse may not sustain a production workload normally
running on a Large multi-cluster warehouse.

## 69.59 Run a representative capacity test

In an approved exercise, replay a sanitized read workload at expected peak concurrency. Measure cold-start delay, p95 and p99 response times, queue time, errors and credits. Include ingestion catch-up when testing a writable recovery environment. Require the service’s agreed latency and backlog thresholds before opening full traffic.

## 69.60 Cross-Region Cost

Consider secondary storage, replication transfer, DR compute, testing,
network services, and external-storage replication.

## 69.61 Cross-Cloud Cost

Also consider cloud egress, cross-cloud networking, duplicate
infrastructure, separate monitoring, and security services.

## 69.62 Cost vs. RTO

Lower RTO generally requires more pre-provisioned capability and higher
steady-state cost.

## 69.63 FinOps Review

Periodically review DR cost without weakening required recovery
objectives.



## 69.64 DR Security Baseline

Apply least privilege, MFA, RBAC, network restrictions, encryption,
audit logging, secret management, and data classification.

## 69.65 Secondary Is Not a Test Environment

Do not weaken controls because the secondary is normally passive.

## 69.66 Access Review

Review who can administer DR, promote failover, change replication,
access DR data, and modify routing.



## 69.67 Regional DR Does Not Solve Logical Corruption

Bad data can replicate from primary to secondary.

## 69.68 Preserve the last trustworthy state

Stop the faulty writer and prevent further automatic or manual refreshes while the incident lead assesses the situation. Check for in-flight work and capture the business cutoff. Canceling during metadata or data download can leave the secondary inconsistent. Do not discard useful evidence by refreshing blindly.

## 69.69 Recover logical damage

Use [Chapter 59](59-snowflake-backup-recovery-strategies.md) to identify historical recovery sources and [Chapter 60](60-snowflake-accidental-delete-drop-recovery-runbook.md) to reconcile deleted records. Validate the repaired source and legitimate later changes before re-enabling replication.

## 69.70 Incident Classification

Determine whether failure is Snowflake-specific, regional,
cloud-specific, network-specific, application-specific, or
identity-specific.

## 69.71 Do Not Fail Over Unnecessarily

Failover has risks including data loss, routing errors, split brain,
pipeline duplication, unexpected performance, and failback complexity.

## 69.72 Calculate the decision deadline

Subtract the tested activation duration and contingency margin from the business recovery deadline. For a 10:30 UTC interruption, two-hour RTO, 45-minute activation and 15-minute margin, begin the approved transition by 11:30 UTC. Reassess the primary recovery estimate before that point. If the target is unsafe, escalate the trade-off without opening a second write path.

## 69.73 Determine data-loss exposure

Compare each required source stream with the last verified contiguous target checkpoint. Record acknowledged but missing events and the oldest gap. Report unknown periods separately if the source cannot be reached. A recently completed refresh does not establish that the upstream pipeline had processed every event.

## 69.74 Choose the transition path

For a planned drill, stop new writes, reconcile running transactions and complete a final refresh from the trusted primary. During an outage the source may be unreachable. Use the latest consistent target snapshot and obtain explicit authorization for the assessed exposure. In either case, keep producers paused until every required group and route is verified.

## 69.75 Enforce single write authority

Block old application routes, connector retries, schedulers and external producers. An unreachable primary can still be accessible to some clients. Use independent controls at the routing, identity and pipeline layers. If write isolation remains uncertain, keep target writers paused and escalate. Record the last confirmed transaction and partition positions.

## 69.76 Promote an eligible failover group

**Authorized transition only.** In B verify the local group is secondary, confirm FAILOVER authority and record the approved recovery point. Suspend future scheduled refreshes where configured. Wait for active refreshes to complete. Snowflake blocks SQL promotion during an active refresh. Follow §68.68 for phase checks.

```sql
SHOW FAILOVER GROUPS;
```

After verification, use the local secondary name. Do not issue this command for a replication group or repeat a promotion already completed by a coordinated bulk operation.

```sql
ALTER FAILOVER GROUP <LOCAL_SECONDARY_GROUP> PRIMARY;
SHOW FAILOVER GROUPS;
```

Require IS_PRIMARY = TRUE and IS_PRIMARY_READ_ONLY = FALSE for the promoted group. Verify every related group. If the response is lost, inspect state before retrying. Stop on conflicting results. Promotion suspends scheduled refreshes on affected secondaries. Restore them individually after assessing divergent writes.

## 69.77 Activate compute

A replicated warehouse starts suspended. Check size, monitor assignment, available quota, auto-resume and the service role’s usage grant. Run a bounded query from the actual recovery application. Record the time to the first acceptable result.

## 69.78 Activate Integrations

Validate external integrations before workload activation.

## 69.79 Redirect ingestion

With B verified writable, open only a controlled test path. Submit a synthetic event with a stable business key and verify that it appears once in B and that the old producer path remains blocked. Check offsets and file manifests before expanding ingestion. Stop if duplicates appear or the former primary still receives writes.

## 69.80 Redirect client connections

For preconfigured Client Redirect, inspect SHOW CONNECTIONS in B. If the connection was already promoted in a bulk operation, skip the promotion statement. Otherwise, after authorization and verified data-group promotion, the operator with FAILOVER on the local secondary connection can run the following in B.

```sql
ALTER CONNECTION <LOCAL_SECONDARY_CONNECTION> PRIMARY;
SHOW CONNECTIONS;
```

Verify the intended connection is primary. For private connectivity, have the network owner update the connection and OCSP DNS records to the approved destination. For clients using account-specific endpoints, deploy the separate endpoint change instead. Recycle stale pools and repeat §69.48 through the normal application path before releasing traffic.

## 69.81 Accept the service

Verify a fresh login, an authorized read, an expected access denial, a controlled write, ingestion progress and a representative application workflow. Increase traffic gradually while monitoring errors and latency. Record the business owner’s acceptance time. A successful connection by itself is insufficient.

## 69.82 Cross-Cloud Adds Additional Steps

Cross-cloud recovery may require cloud IAM, private connectivity,
storage, secrets, monitoring, and application-infrastructure changes.

## 69.83 Cloud-Native Dependencies

Identify every dependency tied to the original cloud.

## 69.84 Test cloud independence

During an isolated drill, simulate loss of primary-cloud dependencies for the test workload. Verify that recovery operators can retrieve credentials, deploy the application, read the control file, process a new event and receive an alert entirely through approved recovery paths. Record any surviving primary-cloud dependency as a limitation of the tested scenario.

## 69.85 Failback Planning

Design failback before the incident.

## 69.86 Recovered Primary Is Stale

After running in DR, the recovered original environment must receive new
changes before authority returns.

## 69.87 Restore replication in the new direction

Keep B authoritative. Before refreshing recovered A, preserve and reconcile any divergent transactions that could be overwritten. Check that A is secondary and points to B. After approval, refresh A and compare all affected groups and application checkpoints.

For each previously scheduled secondary, run the following in its own account after confirming its current role and approved schedule. Skip manual-only groups.

```sql
ALTER FAILOVER GROUP <LOCAL_SECONDARY_GROUP> RESUME;
SHOW FAILOVER GROUPS;
```

Check SECONDARY_STATE, NEXT_SCHEDULED_REFRESH and the next completed snapshot. Restore protection even when the team plans to stay in B for an extended period.

## 69.88 Validate Before Failback

Validate data, lag, RBAC, authentication, network, warehouses,
integrations, ingestion, and applications.

## 69.89 Controlled failback

Obtain a new change window. Pause B’s writers and verify transaction outcomes. Perform the final refresh in A, reconcile events written during recovery and confirm that no refresh is active. Promote A only when its data and dependencies pass validation.

Return the connection role or application endpoint to A, update private DNS where required and reopen pools. Test the business service before restoring general traffic. Verify B is secondary and restore previously scheduled refreshes there. See §68.89 for the step-by-step return procedure.

## 69.90 Cross-Region DR Test

Test the full service, not only Snowflake replication.

## 69.91 Test Scope

Include replication, failover, authentication, network, warehouses,
integrations, external storage, ingestion, application, monitoring, and
failback.

## 69.92 Cross-Cloud DR Test

Also test cloud IAM differences, secret provisioning, cross-cloud
networking, cloud-specific storage, and cloud-specific application
deployment.

## 69.93 Measure recovery-point exposure

Use the last complete target checkpoint for each required feed at interruption. Reconcile earlier gaps, duplicates and pending acknowledgments. Record initial exposure and the final unrecoverable events after replay separately. Do not treat the newest single record as proof of completeness.

## 69.94 Measure elapsed recovery time

Measure from service interruption to business acceptance. Track declaration-to-acceptance separately to identify detection delays. A 10:30 interruption, 10:45 declaration and 12:35 acceptance means 125 minutes elapsed, missing a two-hour RTO by five minutes. Starting at declaration would incorrectly report 110 minutes.

## 69.95 Test Under Production-Like Load

A DR environment that supports one query may fail under real
concurrency.

## 69.96 Record Test Results

Capture expected/actual RPO/RTO,
replication/network/authentication/capacity/application issues, manual
steps, cost, and remediation.



## 69.97 Replication Not Reaching Secondary

Check replication configuration, account authorization, region/cloud
support, privileges, object support, primary health, and Snowflake
errors.

## 69.98 Replication Lag Increasing

Investigate high DML, large loads/rebuilds, replication failures,
region/cloud issues, schedule changes, and platform incidents.

## 69.99 DR Authentication Failure

Check SSO, IdP, account identifier, MFA, key pair, OAuth, and network
policy.

## 69.100 Recovery network failure

Compare a new session using the direct target URL with one using the approved application connection URL from the same runtime. If only the latter fails, inspect connection status, private DNS, OCSP resolution and cached routes. If both fail, investigate private endpoints, network policies, proxy rules and authentication before changing data authority.

## 69.101 Storage Integration Failure

Check Snowflake integration, cloud identity, trust policy, storage
permission, region, and network.

## 69.102 Ingestion Failure

Check connector target, credentials, role, warehouse, database,
integration, network, and external source.

## 69.103 Application Failure

Check account endpoint, secret, authentication, role, warehouse,
network, and application configuration.

## 69.104 DR Performance Problem

Check warehouse size, multi-cluster configuration, queueing,
concurrency, cache warm-up, query profile, and external latency.



## 69.105 Cross-region setup runbook

1. Define the failure scenario, service owner, RPO, RTO and minimum usable service.
2. Confirm both accounts, regions, editions, data residency and replication eligibility.
3. Inventory included and excluded objects. Evaluate target-only objects before first refresh.
4. Configure the chosen group type. Verify the first snapshot and independent business checkpoints.
5. Provision identity, private connectivity, client routing, cloud trust, compute and external storage.
6. Test access from the recovery runtime and establish alert delivery outside the primary region.
7. Rehearse isolation, controlled activation and return. Record observed results, costs and unresolved recovery gaps.

## 69.106 Cross-cloud setup runbook

Complete §69.105 and verify each cloud-specific replacement. Map cloud identities and permissions, secrets, private endpoints, storage locations, encryption keys, notification queues and application deployment. Demonstrate that the alternate environment can operate when the original cloud is unavailable. Do not claim cloud independence when only the Snowflake database moved.

## 69.107 Emergency failover runbook

1. Record interruption time, appoint incident command, classify the outage and calculate the latest decision time.
2. Verify the target network, identity path, storage, compute and application capacity. Determine the last complete business cutoff for every required feed.
3. Exclude logical corruption. Record loss exposure, obtain activation authority and isolate old writers.
4. Resolve active refreshes and promote only eligible secondary groups. Verify authority independently for every group and connection.
5. Validate target grants and integrations, then test one ingestion event. Reconcile the checkpoint and verify a single write path.
6. Redirect clients, update private DNS where needed, reconnect and verify the actual account and region from the application.
7. Release traffic gradually. Record acceptance, communicate remaining gaps, reconcile divergent writes and resume authorized secondary schedules.

## 69.108 Failback runbook

1. Keep B authoritative while recovering A. Preserve divergent writes before refreshing A.
2. Verify reverse replication, application access, storage and the integrity of transactions created in B.
3. Approve the return window. Stop B’s writers and reconcile in-flight work.
4. Complete the final refresh in A. Verify no active refresh or unresolved data gap remains.
5. Promote A and verify a single primary. Restore application and ingestion routes, including the connection object and private DNS where applicable.
6. Validate service, reopen traffic, restore secondary schedules and verify the first successful refresh in B. Record the return time and unresolved issues.

## 69.109 Logical Corruption Runbook

1.  Stop destructive activity.
2.  Record timestamp.
3.  Capture query/job/change.
4.  Determine affected data.
5.  Determine replication point.
6.  Check secondary state.
7.  Preserve clean secondary state.
8.  Do not blindly refresh.
9.  Evaluate Time Travel.
10. Evaluate clone.
11. Evaluate UNDROP.
12. Evaluate source replay.
13. Recover/reconcile.
14. Validate.
15. Resume replication.
16. Monitor.
17. Complete RCA.



## 69.110 Patient360 scenario

Patient360 runs in AWS us-east-1 with a recovery deployment in AWS us-west-2. The business requires reads and ingestion with a 30-minute RPO and two-hour RTO. This scenario tests a regional failure. It does not demonstrate independence from AWS.

## 69.111 Snowflake Components

`PROD_DB`, P360 roles, P360 service identity, P360 warehouses, storage
integration, and failover group.

## 69.112 External Components

Kafka, AWS IAM, S3, Secrets Manager, Kubernetes, application
configuration, and monitoring.

## 69.113 Normal routing

The eastern application and active connector use account A. Account B receives replicated data. The western application has tested access to B, but its production writers are disabled. Monitoring records the last accepted event by partition.

## 69.114 Complete DR Architecture

Application and Snowflake recovery are both required. Patient360 should
have a recovery path in the secondary application region as well as the
Snowflake secondary.

## 69.115 Regional interruption at 10:30 UTC

The target shows a completed refresh at 10:25 and a primary snapshot at 10:18. If all feeds are complete through 10:18, potential exposure is 12 minutes. If a missing event leaves one required feed complete only through 09:55, exposure is 35 minutes. The latter breaches the 30-minute objective and requires an explicit recovery decision. Check the evidence before choosing between these conclusions.

## 69.116 Recovery decision

The service deadline is 12:30 UTC. Apply the 11:30 decision point in §69.72, verify western routing and target authority, and reconcile outstanding ingestion. If replay is needed, use durable source evidence and stable event keys. Require the synthetic workflow to pass before accepting service.

## 69.117 Synthetic reconciliation exercise

This read-only query compares an independent expected manifest with example target rows. It uses no patient data or live connectors. Each pair of partition and event position should occur exactly once. In production, derive the manifest from actual acknowledged events. Kafka offsets can have legitimate gaps, so never generate expected events by filling every integer between two offsets.

```sql
WITH expected AS (
    SELECT 0 AS partition_id, 101 AS event_pos
    UNION ALL SELECT 0, 102
    UNION ALL SELECT 0, 103
    UNION ALL SELECT 1, 101
    UNION ALL SELECT 1, 102
), observed AS (
    SELECT 0 AS partition_id, 101 AS event_pos
    UNION ALL SELECT 0, 103
    UNION ALL SELECT 1, 101
    UNION ALL SELECT 1, 102
    UNION ALL SELECT 1, 102
), copies AS (
    SELECT partition_id, event_pos, COUNT(*) AS copies_found
    FROM observed
    GROUP BY partition_id, event_pos
)
SELECT COALESCE(e.partition_id, c.partition_id) AS partition_id,
       COALESCE(e.event_pos, c.event_pos) AS event_pos,
       COALESCE(c.copies_found, 0) AS copies_found,
       CASE WHEN e.event_pos IS NULL THEN 'UNEXPECTED'
            WHEN c.event_pos IS NULL THEN 'MISSING'
            ELSE 'DUPLICATE' END AS finding
FROM expected AS e
FULL OUTER JOIN copies AS c
    ON e.partition_id = c.partition_id AND e.event_pos = c.event_pos
WHERE e.event_pos IS NULL OR c.event_pos IS NULL OR c.copies_found <> 1
ORDER BY 1, 2;
```

| Partition | Event position | Copies | Finding |
| --- | ---: | ---: | --- |
| 0 | 102 | 0 | MISSING |
| 1 | 102 | 2 | DUPLICATE |

Both inputs contain five rows and have matching maximum positions per partition. Those checks would miss both errors. In the observed input, replace the final repeated (1, 102) with (0, 102) and rerun. Expect zero exceptions. Confirm payload integrity separately. The query detects key discrepancies and cannot prove live delivery or measure time exposure without timestamps.

## 69.118 Common Mistakes

Avoid replicating Snowflake but not the application; undefined failure
scenarios/RPO/RTO; secondary in same failure domain; assuming universal
region/cloud feature support; missing
residency/dependency/network/authentication/IAM/storage/ingestion/application
plans; hard-coded primary endpoints; undersized DR warehouses; missing
split-brain protection/data-loss assessment/failback/full testing/load
testing/ownership.

## 69.119 Production Standards

DR should be designed around the business service; failure scenarios
documented; RPO/RTO approved; secondary outside targeted failure domain;
current Snowflake region/cloud capabilities validated;
residency/security reviewed; every dependency has a recovery method;
authentication/network/IAM/external storage/integrations tested;
ingestion/application routing documented; primary-only hard coding
minimized; DR capacity tested; replication lag monitored; RPO alerts
configured; failover authorized; potential data loss communicated;
single write authority maintained; failback documented; full service
tests performed with representative workloads; actual RPO/RTO measured;
remediation tracked.

## 69.120 SRE/DBRE Cross-Region / Cross-Cloud DR Checklist

Validate business service/owner/failure scenarios/RPO/RTO;
primary/secondary account/region/cloud and failure-domain separation;
Snowflake capability/region-cloud support; residency/security;
Snowflake/external dependency inventories and matrix; replication and
initial sync; data/RBAC/authentication/service
accounts/warehouses/capacity/network/private connectivity/cloud
IAM/external storage/integrations; ingestion/application DR;
monitoring/lag/RPO alerts; split-brain prevention/failover
authority/runbooks; full DR and production-like load tests; actual
RPO/RTO; remediation.

## 69.121 Operational Quick Reference

Define Business Service → Define Failure Scenarios → Define RPO/RTO →
Select DR Region/Cloud → Validate Snowflake Support → Map Dependencies →
Configure Replication → Build Network/IAM/Application DR → Validate →
Monitor RPO → Full DR Test → Incident → Assess/Authorize → Fence Primary
→ Promote → Route Ingestion/Application → Validate Business Service →
Failback.

## 69.122 Key Takeaways

1.  Cross-region DR protects against regional failure.
2.  Cross-cloud DR can provide broader cloud-provider fault isolation.
3.  Cross-cloud DR introduces significantly more complexity.
4.  DR should be designed around the business service.
5.  Define failure scenarios before choosing architecture.
6.  Define RPO.
7.  Define RTO.
8.  RTO includes the entire application recovery process.
9.  Match DR topology to the required failure domain.
10. Validate current Snowflake region/cloud support.
11. Review data residency.
12. PHI/PII classification remains unchanged in DR.
13. Inventory all Snowflake dependencies.
14. Inventory all external dependencies.
15. Classify every dependency by recovery method.
16. Network connectivity must exist independently in DR.
17. Authentication must work during a primary-region outage.
18. Cloud IAM must be configured separately where required.
19. External storage may require its own DR strategy.
20. Ingestion must be explicitly redirected.
21. Application infrastructure also requires DR.
22. Avoid hard-coded primary-only endpoints.
23. Monitor actual replication lag.
24. Test DR warehouse capacity.
25. Maintain single write authority.
26. Calculate data-loss exposure before failover.
27. Regional DR does not protect against replicated logical corruption.
28. Failback requires synchronization.
29. Full DR tests must include Snowflake, network, ingestion, and
    application layers.
30. Compare data-loss exposure and elapsed recovery with service objectives.

## 69.123 Chapter completion checklist

- [ ] Document the regional or cloud failure the design must survive.
- [ ] Confirm account eligibility, replication direction and routing authority.
- [ ] Verify fresh application connections, identity, cloud storage and monitoring independently.
- [ ] Detect missing, duplicate and unexpected events against a known manifest.
- [ ] Measure the transaction gap and interruption-to-acceptance time.
- [ ] Reconcile writes before failback and confirm secondary refreshes resume.

### Snowflake documentation

- [Replication scope and edition requirements](https://docs.snowflake.com/en/user-guide/account-replication-intro)
- [Configure account replication](https://docs.snowflake.com/en/user-guide/account-replication-config)
- [Failover and secondary refresh schedules](https://docs.snowflake.com/en/user-guide/account-replication-failover-failback)
- [Client Redirect and private connectivity](https://docs.snowflake.com/en/user-guide/client-redirect)
- [SHOW CONNECTIONS](https://docs.snowflake.com/en/sql-reference/sql/show-connections)
- [ALTER CONNECTION](https://docs.snowflake.com/en/sql-reference/sql/alter-connection)
- [SHOW FAILOVER GROUPS](https://docs.snowflake.com/en/sql-reference/sql/show-failover-groups)
- [Refresh history](https://docs.snowflake.com/en/sql-reference/functions/replication_group_refresh_history)
- [Stage, pipe and load history replication](https://docs.snowflake.com/en/user-guide/account-replication-stages-pipes-load-history)
- [Planned write suspension](https://docs.snowflake.com/en/user-guide/account-replication-quiesce-primary)
- [SHOW REPLICATION ACCOUNTS](https://docs.snowflake.com/en/sql-reference/sql/show-replication-accounts)
- [ALTER FAILOVER GROUP](https://docs.snowflake.com/en/sql-reference/sql/alter-failover-group)

Next chapter — [Snowflake Disaster Recovery Runbook & Testing](70-snowflake-disaster-recovery-runbook-testing.md)
