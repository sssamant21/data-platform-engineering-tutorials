# Chapter 67 — Snowflake Account Replication

## 67.1 Overview

[Chapter 66](66-snowflake-database-replication.md) replicated one database. Here the service also needs a warehouse, an application identity, a role and external connectivity. A refresh can complete while the application is unable to read a single row.

**Scope warning.** A database allowlist limits database membership. Adding WAREHOUSES, USERS or ROLES selects the entire corresponding source category. A refresh can remove target-only objects. Inventory both accounts before creating a group, especially one with an automatic schedule.

The optional exercise uses a dedicated source with one lab warehouse and a disposable target with no warehouses. It replicates a synthetic database and warehouse definitions, leaving users and roles outside the group. Use §§67.10–45 for the exercise. With shared accounts, complete the inventory and design review only. The failover runbooks describe a separate, promotion-capable design.

## 67.2 Why Account Replication Matters

Database replication protects database-level data and metadata.
Production applications often also depend on roles, users, warehouses,
security objects, integrations, and account configuration. Recovering
only the database may therefore leave the application unusable.

## 67.3 Choose the recovery mechanism

| Requirement | Design | Test |
| --- | --- | --- |
| Read a secondary database | Database-only replication group | Query the last committed batch |
| Read data with replicated warehouse definitions | Replication group with DATABASES and WAREHOUSES | Verify target compute, effective permissions and a known result |
| Resume writes in another account | Failover group and coordinated application recovery | Demonstrate single write authority, promotion, ingestion and failback |

Database and share replication are available across editions. Replicating warehouses, roles or users and using failover groups require Business Critical Edition or higher. A secondary replication group cannot be promoted.

## 67.4 Account Replication Is Part of DR

Complete DR may also require application routing, DNS, secrets, cloud
IAM, external storage, network connectivity, Kafka, ETL systems,
Kubernetes, CI/CD, monitoring, and operational procedures.

## 67.5 Preserve independent recovery options

Destructive DML, unwanted role changes and configuration errors can propagate. Preserve separate data recovery points and versioned grants and configuration. Use [Chapter 59](59-snowflake-backup-recovery-strategies.md) for historical data recovery planning.

## 67.6 Set the service recovery point objective

For the illustrative Patient360 service, the business accepts a maximum 30-minute gap in recoverable transactions. Identify the authoritative transaction log or ingestion manifest used to measure that gap.

## 67.7 Set the service recovery time objective

The example allows two hours from service interruption to accepted business service. Record the first failed business operation and the first successful end-to-end validation in UTC.

## 67.8 Component Recovery Objectives

Different components may have different recovery requirements, including
production databases, RBAC, warehouses, integrations, and applications.

## 67.9 Measure elapsed recovery time

Include detection, declaration, authorization, routing, configuration and testing. Use elapsed wall-clock time because parallel recovery activities can overlap. Record declaration-to-recovery separately so delayed incident detection stays visible.

## 67.10 Inventory both accounts before choosing scope

Run §§67.11–15 separately under authorized inventory roles with sufficient visibility. Compare source and target names, owners, dependencies and intended disposition. A limited role may hide objects. Keep user, grant and integration inventories in restricted evidence storage.

Classify every target object as matched, target-only or unresolved. Stop if an object in a selected category must survive and its synchronization behavior is unknown.

## 67.11 Database and group inventory

```sql
SHOW DATABASES;
SHOW REPLICATION GROUPS;
SHOW FAILOVER GROUPS;
```

Identify databases already in a group, standalone replicas and imported databases. A database can belong to only one replication or failover group. Do not detach a live database to run an exercise.

## 67.12 Warehouse and cost controls

```sql
SHOW WAREHOUSES;
SHOW RESOURCE MONITORS;
```

Record every warehouse, size, auto-resume, auto-suspend, monitor assignment and dependent workload. For this exercise require a source containing only the approved CH67_WH warehouse and a target with no warehouses. A default warehouse in the target also counts. Stop on a mismatch. Do not delete existing objects to satisfy these conditions.

## 67.13 Role Inventory

```sql
SHOW ROLES;
```

Identify application, operational, security, read-only, ETL, and
administrative roles.

## 67.14 User Inventory

```sql
SHOW USERS;
```

Classify human users, service accounts, automation identities, legacy
users, and disabled users.

## 67.15 Integration and network inventory

```sql
SHOW INTEGRATIONS;
SHOW NETWORK POLICIES;
```

Record the integration type, owner, service dependency and external trust configuration. Do not include credentials or private keys. Validate the applicable replication support for each subtype.

## 67.16 Dependency map

| Dependency | Recovery evidence |
| --- | --- |
| Application identity | Can authenticate to the intended target URL |
| Role | Can read the application interface and cannot read restricted data |
| Warehouse | Correct size, budget controls and ability to execute a query |
| Database | Reconciled batch and expected field values |
| External integration | Approved test operation succeeds at the cloud endpoint |
| Application | Business transaction completes through the intended route |

## 67.17 Understand selection boundaries

| Group setting | What it selects | Consequence |
| --- | --- | --- |
| DATABASES with ALLOWED_DATABASES | Named databases | Inventory cross-database dependencies |
| WAREHOUSES | All source warehouses | No individual warehouse allowlist |
| USERS and ROLES | All users and all roles respectively | A service prefix does not narrow identity scope |
| INTEGRATIONS with ALLOWED_INTEGRATION_TYPES | Supported selected types | Review every integration of those types |
| ALLOWED_ACCOUNTS | Permitted destination accounts | Does not filter objects by service |

Check the current Snowflake support matrix before adding any class. Outbound and inbound shares have different support. A share received from another provider cannot be replicated as an outbound share.

## 67.18 First refresh can remove target objects

Snowflake uses global identifiers to match account objects. Existing target objects created outside replication can lack those identifiers. For included categories, refresh can drop unmatched objects. Initial user or role synchronization can also fail on same-name conflicts. An empty intersection of names is not protection against deletion.

For a separately approved migration, evaluate SYSTEM$LINK_ACCOUNT_OBJECTS_BY_NAME for supported users, roles, warehouses and resource monitors. First establish that each matching name represents the same identity and authority. Linking cannot preserve unrelated target-only objects. Do not force a refresh to bypass a conflict. Preserve tested administrative recovery access and review the resulting target inventory before proceeding.

## 67.19 External Systems

AWS/Azure/GCP IAM, cloud-storage permissions, DNS, private endpoints,
firewalls, Kubernetes secrets, Kafka ACLs, and application secrets are
outside Snowflake replication.



## 67.20 Secondary Account

Document organization, account, region, cloud, edition, environment,
owner, and DR role.

## 67.21 Verify the source session

```sql
SELECT CURRENT_ORGANIZATION_NAME(), CURRENT_ACCOUNT_NAME(),
       CURRENT_REGION(), CURRENT_ROLE(), CURRENT_WAREHOUSE();
```

Record the organization and source account names. Confirm the intended source warehouse and validate separate administrative and application roles.

## 67.22 Verify the target session

Repeat §67.21 in a separate session. Require the same organization, a different account and an approved region. A regional recovery test requires a separate failure domain. Confirm administrator connectivity independently. Verify that the reserved CH67_LAB database and both group names are unused.

## 67.23 Failure-Domain Separation

Choose a secondary location that meaningfully reduces exposure to the
targeted failure.

## 67.24 Cross-Cloud DR

Evaluate Snowflake support, transfer, latency, cloud dependencies,
security, cost, residency, and application architecture.



## 67.25 Group membership and consistency

A group refresh synchronizes the selected objects as a unit. When dependencies span several groups, each group has its own refresh history. Validate compatible versions of data, identities and grants across groups. A recent data snapshot does not compensate for a missing role.

## 67.26 Why Group Objects

Grouping defines DR scope intentionally rather than treating the entire
account as an uncontrolled unit.

## 67.27 Design around service dependencies

For Patient360, identify its databases by name and inventory every account-level dependency. If a shared source has unrelated warehouses or identities, review the full category with its owners. Where that scope is unacceptable, keep the category outside replication and maintain the required target resources through a separately tested provisioning process.

## 67.28 Choose one configuration owner

Record whether Snowflake replication, local administration or infrastructure as code owns each category. Avoid competing automation that attempts to change replicated secondary objects. Review resource monitors and regional security controls explicitly.

## 67.29 Preflight for the isolated exercise

Use two dedicated nonproduction accounts with Business Critical or higher. An organization administrator must enable replication for both. Verify SHOW REPLICATION ACCOUNTS as ACCOUNTADMIN in a replication-enabled account. See §66.21 for the enablement procedure.

- Confirm the warehouse inventory in §67.12 again immediately before creation and refresh. Abort if the target contains any warehouse.
- Require CREATE REPLICATION GROUP in both accounts, source MONITOR on the database and target REPLICATE on the secondary group for the refresh operator. Verify group-owner access separately. REPLICATE is not itself replicated.
- Confirm the source operator can create a database, schema and table. Arrange a target administrator with authority to grant local access and existing restricted test identities.
- Approve target security, residency, transfer and query costs. Use separate sessions, substitute reviewed identifiers and stop on any error.
- Leave schedules unset. With a configured schedule, creation of a secondary can initiate the initial refresh immediately.

## 67.30 Source — create the fixture and primary group

Use the approved source warehouse. Run the statements individually with autocommit enabled in a fresh session.

```sql
USE WAREHOUSE CH67_WH;
CREATE DATABASE CH67_LAB;
CREATE SCHEMA CH67_LAB.SERVICE;
CREATE TABLE CH67_LAB.SERVICE.BATCH_CONTROL (
    batch_id NUMBER, event_count NUMBER, control_total NUMBER
);
INSERT INTO CH67_LAB.SERVICE.BATCH_CONTROL
    (batch_id, event_count, control_total)
VALUES (101, 3, 1200), (102, 2, 800);
```

Verify that all source warehouses are approved for replication. The one-warehouse result comes from isolating the source account. The SQL below selects every warehouse.

```sql
CREATE REPLICATION GROUP CH67_SOURCE_RG
    OBJECT_TYPES = DATABASES, WAREHOUSES
    ALLOWED_DATABASES = CH67_LAB
    ALLOWED_ACCOUNTS = <ORG>.<TARGET_ACCOUNT>;
SHOW REPLICATION GROUPS;
```

Confirm the exact target, object classes, primary flag and absence of a schedule. USERS, ROLES and INTEGRATIONS are intentionally excluded.

## 67.31 Target — create the secondary group

Recheck the target identity and inventory. Use the organization-qualified source group identifier.

```sql
CREATE REPLICATION GROUP CH67_TARGET_RG
    AS REPLICA OF <ORG>.<SOURCE_ACCOUNT>.CH67_SOURCE_RG;
SHOW REPLICATION GROUPS;
```

Verify that CH67_TARGET_RG points to the expected primary and has no schedule. Do not create CH67_LAB or CH67_WH in the target.

## 67.32 Target — perform the first refresh

Confirm the source is healthy, the approved inventory has not changed and no refresh is running. In the target account run once.

```sql
ALTER REPLICATION GROUP CH67_TARGET_RG REFRESH;
```

Record the query ID, UTC start and outcome. Stop on failure. Do not force the operation or rerun it before identifying any target changes.

## 67.33 Check the result before using compute

```sql
SHOW REPLICATION GROUPS;
SHOW DATABASES LIKE 'CH67_LAB';
SHOW WAREHOUSES LIKE 'CH67_WH';
```

Match exact identifiers because underscores in LIKE are wildcards. Expect the secondary database and a suspended CH67_WH before first use. Check warehouse settings and target cost controls before running a query that may resume compute.

## 67.34 Prepare local reader access

The exercise excludes ROLES. Do not assume source object permissions followed the data. Have the target grants administrator inspect ownership and provision these minimum permissions for an existing dedicated CH67_READER role where absent. Never issue blanket grants to make the test pass.

```sql
GRANT USAGE ON WAREHOUSE CH67_WH TO ROLE CH67_READER;
GRANT USAGE ON DATABASE CH67_LAB TO ROLE CH67_READER;
GRANT USAGE ON SCHEMA CH67_LAB.SERVICE TO ROLE CH67_READER;
GRANT SELECT ON TABLE CH67_LAB.SERVICE.BATCH_CONTROL TO ROLE CH67_READER;
SHOW GRANTS TO ROLE CH67_READER;
```

Use an approved test user already assigned this role. If ownership, role replication or grant restrictions differ from the exercise, stop and reconcile the access design with the target administrator.

## 67.35 Refresh frequency

Keep the exercise manual. For an approved continuous deployment set the schedule on the primary group and verify subsequent target refreshes. Include peak refresh duration and retry time in the RPO budget. Automated refreshes depend on the group owner’s permissions.

## 67.36 Monitor the last usable snapshot

In the target, use an authorized monitoring role with a privilege on the secondary group, database access and approved compute. The default history window is 12 hours. Verify warehouse readiness in §67.44 before selecting CH67_WH in the monitoring session. Review each job’s outcome separately from its snapshot time.

```sql
SELECT job_uuid, phase_name, start_time, end_time,
       primary_snapshot_timestamp, error
FROM TABLE(CH67_LAB.INFORMATION_SCHEMA.REPLICATION_GROUP_REFRESH_HISTORY(
    'CH67_TARGET_RG'
))
ORDER BY start_time DESC;
```

Use the primary snapshot timestamp of a completed job. A failed, canceled or running job cannot advance the successful recovery point. Treat missing history as unknown. See §66.32 for the age calculation. Check a source batch marker independently.

## 67.37 Large Change Events

Large loads, role/user redesigns, warehouse changes, database rebuilds,
and massive DML can affect refresh duration or readiness.



## 67.38 Verify database scope

```sql
SHOW DATABASES LIKE 'CH67_LAB';
```

Compare both accounts. Confirm that no unrelated database entered the group. Do not infer the write authority from the database name.

## 67.39 Verify the schema

```sql
SHOW SCHEMAS IN DATABASE CH67_LAB;
```

## 67.40 Verify table metadata

```sql
DESCRIBE TABLE CH67_LAB.SERVICE.BATCH_CONTROL;
```

Compare all three numeric fields and confirm the object is visible to the intended application role.

## 67.41 Reconcile the two source batches

Run the following in the source and target with authorized compute after checking §67.44. Keep the source fixture unchanged during the exercise.

```sql
SELECT batch_id, COUNT(*) AS manifest_rows,
       SUM(event_count) AS events_found, SUM(control_total) AS amount_found
FROM CH67_LAB.SERVICE.BATCH_CONTROL
GROUP BY batch_id ORDER BY batch_id;
```

| Batch | Manifest rows | Events | Control total |
| --- | ---: | ---: | ---: |
| 101 | 1 | 3 | 1200 |
| 102 | 1 | 2 | 800 |

Expect exactly two groups. Reconcile every batch against an independent source manifest in production. A matching grand total can hide an incorrect batch assignment.

## 67.42 Validate role grants

```sql
SHOW GRANTS TO ROLE CH67_READER;
SHOW GRANTS OF ROLE CH67_READER;
```

Check membership, inherited access, PUBLIC and direct grants. When ROLES are replicated, supported object grants can synchronize with their objects. User-to-role assignments require the relevant users and roles. Check the two sides independently.

## 67.43 Validate the named user

```sql
SHOW GRANTS TO USER <TEST_USER>;
```

Run in the target as an authorized administrator. The lab test user is locally managed. For a design replicating USERS and ROLES, manage those read-only secondary identities at the source. Verify disabled identities and revoked access in addition to successful logins.

## 67.44 Validate warehouse readiness

```sql
SHOW GRANTS ON WAREHOUSE CH67_WH;
```

Verify authorization, sizing, auto-resume, monitoring and quota. A replicated warehouse starts suspended even if the source warehouse was running. If auto-resume is disabled, arrange an approved resume before the data tests.

## 67.45 Integration Validation

Validate integrations individually and end to end. Object existence does
not prove external connectivity.



## 67.46 Test sign-in before the outage

Verify the actual target URL, authentication policy, allowed network path and intended sign-in method. Users enrolled in Snowflake MFA at the source must enroll separately in each target account. Test this before a disaster. For federated users validate the identity provider and target configuration independently.

## 67.47 External Identity Provider

An external identity provider becomes a DR dependency.

## 67.48 Service identities

Test the application’s normal authentication method from its recovery environment. For key-pair authentication, verify access to the correct private key through the approved secret store. For programmatic access tokens, Snowflake replication requires both USERS and ROLES. Test the effective target permissions and expiration instead of relying on token presence.

## 67.49 Do Not Copy Secrets Into Documentation

Never place passwords, private keys, OAuth secrets, or client secrets in
DR documents, Git, tickets, or chat. Store only references to approved
secret-management locations.



## 67.50 Positive and negative authorization tests

In the target, use a separate test session authorized for CH67_READER. Confirm warehouse readiness first.

```sql
USE ROLE CH67_READER;
USE SECONDARY ROLES NONE;
USE WAREHOUSE CH67_WH;
SELECT CURRENT_ACCOUNT_NAME(), CURRENT_ROLE(), CURRENT_WAREHOUSE();
SELECT batch_id, event_count, control_total
FROM CH67_LAB.SERVICE.BATCH_CONTROL ORDER BY batch_id;
```

Expect (101, 3, 1200) and (102, 2, 800). Repeat the final SELECT using an independent test role with working compute and no access to the fixture. Expect a permission or object-visibility error. A failed login or unavailable warehouse is inconclusive. Inspect inherited and PUBLIC privileges if the query succeeds.

If ROLES are replicated in another design, audit grants of database roles in the system SNOWFLAKE database separately. Those grants replicate additively. A source revocation can leave the corresponding target grant in place.

## 67.51 Administrative Access

Ensure authorized emergency administrators can access the DR account
during primary-region failure.

## 67.52 Break-Glass Access

Where policy permits, maintain controlled emergency access with strong
authentication, restricted ownership, auditing, periodic testing,
rotation, and documented activation.



## 67.53 Warehouse recovery strategy

Choose between replicating the entire warehouse category and provisioning selected warehouses at the target. For replicated warehouses, verify that monitor assignments, quotas and alert recipients work at the destination. For local provisioning, time creation, role grants and a representative query as part of the recovery drill.

## 67.54 DR Warehouse Sizing

Passive DR does not necessarily need full production capacity, but
required capacity must be available before activation.

## 67.55 Cost vs. Recovery Time

Warm DR improves RTO but may increase steady-state cost. Cold/minimal DR
can lower steady-state cost but increase RTO.



## 67.56 Storage integration

Confirm the supported integration subtype, external trust, allowed storage locations and encryption-key permissions. From the recovery account, perform an authorized read of a non-sensitive control file. Record the object version and expected result. A successful DESCRIBE alone does not establish cloud access.

## 67.57 Notification Integration

Validate external notifications and event destinations.

## 67.58 API Integration

Validate API gateway, cloud IAM, allowed endpoints, network
connectivity, and authentication.

## 67.59 External Access

External network access may depend on infrastructure outside Snowflake;
test end to end.



## 67.60 Data Ingestion DR

Replication alone does not redirect Kafka or other ingestion from the
primary account to the secondary. Explicit routing is required.

## 67.61 ETL/ELT

Validate Airflow, dbt, Databricks, Kubernetes jobs, Lambda, ADF, Glue,
and custom applications for DR endpoint/account configuration.

## 67.62 Snowpipe

Inventory stages, pipes, notification routing and cloud permissions. Record the last accepted file manifest. Before activating ingestion in a promotion-capable environment, reconcile files already loaded and verify one synthetic file is processed once. Never use the read-only lab as a write target.

## 67.63 Scheduled Tasks

Ensure required scheduled processing is available and intentionally
activated during failover. Avoid accidental double processing.



## 67.64 Avoid Dual Writers

Avoid independent writes to primary and secondary without a supported
active-active design.

## 67.65 Verify a single write authority

| State | Permitted writes |
| --- | --- |
| Read-only replication exercise | Source only, including during a source outage when the target remains read-only |
| Promotion in progress | Pause or fence all application writers |
| Approved failover completed | Newly verified primary only |
| Failback in progress | Pause or fence writers until final synchronization and authority checks pass |

An unreachable source may still be receiving writes from another client. Verify writer state using independent routing and ingestion controls.

## 67.66 Application Routing

Application configuration must enforce current write authority.



## 67.67 Account Replication Can Propagate Errors

Accidental DELETE/DROP, incorrect RBAC changes, bad schema deployments,
and wrong configuration can replicate.

## 67.68 Preserve clean secondary state

Stop the faulty source process, restrict further manual refreshes and check scheduled and in-flight operations. Identify the last trustworthy data and configuration versions. Cancellation during a refresh can leave inconsistent state. Follow [Chapter 66](66-snowflake-database-replication.md) for phase-aware containment. Preserve target evidence before correcting the source.

## 67.69 Recovery Mechanisms

Use Time Travel, Zero-Copy Clone, UNDROP, source replay,
configuration/IaC restoration, or preserved secondary state as
appropriate.



## 67.70 Account Replication Dashboard

Track replication group, primary/secondary account and region, last
refresh, duration, lag, status, RPO target/compliance, and failure
count.

## 67.71 Object Validation Dashboard

Track database, RBAC, users, warehouses, integrations, authentication,
ingestion, and application readiness.

## 67.72 RPO Alert

For a 30-minute RPO, a possible model is warning at 20 minutes and
critical at 30 minutes, tuned to operational requirements.

## 67.73 Replication failure alerts

Alert on the first failed refresh or missing telemetry. Escalate immediately when detection time plus expected repair time consumes the remaining RPO margin. Record all required groups, including identity groups whose stale state could preserve revoked access.

## 67.74 Account Replication Cost

Potential costs include secondary storage,
replication/cross-region/cross-cloud transfer, DR account usage,
warehouses, testing, and monitoring.

## 67.75 Avoid Replicating Unnecessary Objects

Unnecessary DR scope increases storage, transfer, operational
complexity, and testing scope.

## 67.76 DR Cost Ownership

Assign ownership for DR cost.



## 67.77 Failover Readiness Checklist

Validate healthy replication, RPO compliance, databases, roles, users,
warehouses, authentication, integrations, ingestion/application routing,
monitoring, security approval, and tested runbooks.

## 67.78 Failover decision

Confirm that the affected service has a tested failover group and a designated operator with FAILOVER authority. Replication groups such as CH67_TARGET_RG cannot be promoted. For the lab architecture offer only verified read access or follow a separately approved recovery plan. Do not drop the group to obtain a writable copy.

## 67.79 Pre-Failover Data Assessment

Record last primary data point, last successful replication, current
lag, estimated missing data, and known errors.



## 67.80 Scope of failover

The following guidance applies only to a separately configured failover group. Promotion changes the primary for that group. It does not switch an entire Snowflake account, change every application connection or promote unrelated groups. See [Chapter 68](68-snowflake-failover-groups.md) for the promotion workflow.

## 67.81 Fence the old primary

Pause or redirect producers, block stale application endpoints and inspect scheduled writers. Confirm single write authority before enabling target writes. If clients can still reach both sides, keep ingestion paused and escalate the unresolved risk.

## 67.82 Activate in dependency order

Verify authentication and administrative control first. Confirm the group’s new primary, role grants, compute and cloud connectivity. Run controlled smoke tests before enabling ingestion. Reconcile source offsets, route clients gradually and watch for writes at obsolete endpoints.

## 67.83 Validate Before Traffic

Run smoke tests before directing production traffic.



## 67.84 Account DR Test

Validate login, RBAC, queries, warehouses, data freshness, ingestion,
integrations, applications, monitoring, and incident procedures.

## 67.85 Measure recovery duration

Start at service interruption and stop when the agreed business checks pass. If interruption begins at 09:00 UTC, declaration occurs at 09:25 and acceptance occurs at 11:10, elapsed recovery is 130 minutes. A two-hour RTO was missed by ten minutes. Measuring only from declaration would incorrectly report 105 minutes.

## 67.86 Measure the recovery point

Use the latest complete business transaction present at the recovery site. For an interruption at 09:00 UTC and a verified source watermark through 08:38, potential exposure is 22 minutes. That is within a 30-minute objective if no earlier gaps exist. Use independent acknowledgments to identify actual lost or replayable transactions.

## 67.87 Record Test Results

Document expected/actual RPO and RTO, failures, manual steps, missing
dependencies, security issues, cost, and remediation owners.



## 67.88 Failback Is Part of DR

Design both Primary → DR and DR → Recovered Primary.

## 67.89 Failback Risks

Risks include data divergence, lost transactions, wrong replication
direction, routing errors, dual writers, and stale integrations.

## 67.90 Failback Process

Stabilize DR → restore original region → establish replication →
synchronize → validate → schedule failback → fence current primary →
switch authority → route applications → validate.



## 67.91 Replication Group Creation Fails

Check edition, privileges, account identifiers, region/cloud support,
object eligibility, existing relationships, and allowed accounts.

## 67.92 Refresh Fails

Check primary/secondary state, privileges, replication configuration,
unsupported object changes, platform errors, and recent changes.

## 67.93 Replication lag is increasing

Separate snapshot age from refresh duration and business backlog. Check peak change volume, identity changes, missed schedules, suspended groups, permission failures and incompatible dependencies. The RPO is the agreed target. Lag is the observed measurement.

## 67.94 User Cannot Login to DR

Check user replication, authentication method, SSO, identity provider,
network policy, MFA, key pair, and account identifier.

## 67.95 User Logs In but Cannot Query

Check role/grants, database access, warehouse access/state, and
imported/shared dependencies.

## 67.96 Warehouse missing or unavailable

Check whether WAREHOUSES was included in the group, whether a matching warehouse exists in the source and whether the inspecting role has visibility. A suspended warehouse is expected after initial replication. Check USAGE, auto-resume and the monitor before recreating anything.

## 67.97 Integration Fails

Check both Snowflake and external cloud configuration. All layers must
work.

## 67.98 Application Cannot Connect

Check account identifier, connection string, DNS/configuration,
authentication, network policy, secrets, role, and warehouse.

## 67.99 Ingestion Still Going to Old Account

Evaluate split-brain/data-divergence risk immediately. Check pipeline
configuration, secrets, account URL, Kafka connector, ETL configuration,
and scheduled jobs.



## 67.100 Account replication setup and lab cleanup

1. Define service recovery objectives, scope, dependencies and ownership.
2. Compare both inventories with administrative visibility. Assess every selected account category and target-only object.
3. Verify edition, region, privileges, organization enablement, emergency access and external trust.
4. Rehearse in isolation without a schedule. Refresh once and validate affected objects, identities, grants, sign-in, cost controls and data.
5. For a persistent deployment, enable approved automation only after review. Test alerting and failure handling. Rehearse promotion and failback only in an appropriate failover design.

**Lab cleanup.** Save preflight and post-refresh evidence. Confirm no schedule, active refresh, linked workload or dependency remains. Restrict local access before retiring the secondary group. Dropping it leaves its database in place and removes read-only protection. Inspect the resulting database and warehouse inventory, then retire only verified lab assets with cleanup approval. Remove the primary group only after all linked secondary groups are gone. Preserve pre-existing users, roles, source warehouse and account settings. Removing a database from a primary group before a refresh can drop its target copy.

## 67.101 Refresh failure runbook

1. Record the group, role, job ID, failed phase, error and latest trustworthy snapshot.
2. Calculate recovery exposure and escalate immediately if time or identity integrity is at risk.
3. Inspect recent changes, target-only objects, name conflicts and grant differences. Stop on possible destructive synchronization or source corruption.
4. Correct the verified cause. For a scheduled job check the group owner’s privileges separately from the manual operator’s privileges.
5. Retry once under controlled conditions. Verify target state, positive and negative access checks, data and subsequent refreshes. Document remaining risks.

## 67.102 Failover-group activation runbook

1. Record interruption time, establish incident command and identify the affected services and groups.
2. Confirm promotion eligibility, dependencies, target access, data-loss estimate and authorization. Stop if only a replication group exists.
3. Fence writers and confirm the old route cannot accept application writes. Record the last acknowledged batch and offsets.
4. Execute the approved failover-group procedure and verify the actual primary for every required group.
5. Validate authentication, effective permissions, network paths, compute, integrations and control data before general traffic.
6. Route a controlled ingestion test, verify exactly-once results at the business key level and increase traffic gradually.
7. Obtain business acceptance, record recovery duration and transaction exposure, monitor both regions and prepare controlled failback.

## 67.103 Failback Runbook

1.  Stabilize DR environment.
2.  Recover original region/account.
3.  Establish supported replication toward recovered target.
4.  Synchronize data.
5.  Validate lag.
6.  Validate account objects.
7.  Schedule controlled failback.
8.  Notify stakeholders.
9.  Stop/fence active writes.
10. Complete final synchronization.
11. Validate data.
12. Switch write authority.
13. Redirect ingestion.
14. Redirect applications.
15. Validate authentication.
16. Validate workloads.
17. Monitor.
18. Re-establish normal replication.
19. Complete post-DR review.

## 67.104 Logical Corruption Runbook

1.  Stop destructive process.
2.  Capture timestamp/query/change.
3.  Determine affected objects.
4.  Check replication state.
5.  Determine whether corruption replicated.
6.  Preserve useful secondary state.
7.  Do not blindly refresh.
8.  Evaluate Time Travel.
9.  Evaluate clone/UNDROP/source replay.
10. Evaluate IaC/configuration restore for account objects.
11. Recover.
12. Validate.
13. Resume replication safely.
14. Monitor.
15. Complete RCA.



## 67.105 Patient360 scenario

Patient360 runs in AWS us-east-1 with a planned recovery environment in AWS us-west-2. The business requires a 30-minute RPO and a two-hour RTO. Users need both reporting and new data ingestion. A read-only replica can support the reporting contingency but cannot satisfy the complete requirement.

## 67.106 Required Components

`PROD_DB`, P360 application roles, P360 service account, P360
warehouses, storage integration, ingestion configuration,
authentication, and monitoring.

## 67.107 Dependency Architecture

Patient360 → Service Account → P360_ROLE → P360_WH → PROD_DB → External
Integrations.

Every layer must be validated in DR.

## 67.108 Design the recovery scope

Use a promotion-capable design for the write service. On a shared source, assess the full set of warehouses, roles and users before selecting those types. If unrelated account resources cannot move, maintain the selected application resources separately on the recovery side. Verify compatibility across the data, identity and integration recovery points.

## 67.109 Reconcile application batches

Use the synthetic batch manifest in §67.41 for the rehearsal. For a production comparison, use an approved, non-sensitive ingestion control table at a fixed business cutoff. Compare batch identifiers, event counts, control totals and the latest acknowledged offset. Avoid patient-level exports during validation.

## 67.110 Authentication test

Connect from the recovery application environment using its service identity. Confirm the target account, intended P360_ROLE and approved P360_WH. Read a known control record and verify that unrelated data remains inaccessible. Record the query ID and UTC timestamp without logging secrets.

## 67.111 Ingestion acceptance test

Only after approved promotion and fencing, submit a synthetic event with a unique business key. Confirm one target record, an advanced source checkpoint and no event at the old endpoint. Verify a controlled retry does not duplicate the record. The read-only lab cannot establish this result.

## 67.112 Common Mistakes

Avoid calling account replication a backup; missing service-level
RPO/RTO; replicating only data while ignoring account dependencies;
assuming every object replicates; missing inventories/dependency
maps/authentication/service-account/integration testing; missing
ingestion/application routing; missing split-brain
prevention/failback/RPO monitoring/DR tests/security/residency review;
and missing ownership/runbooks.

## 67.113 Production Standards

Every critical Snowflake service should have defined RPO/RTO;
service-based DR scope; maintained account inventory; documented
supported/non-replicated dependencies; appropriate failure-domain
separation; DR security controls; tested authentication/service
identities/RBAC/warehouses/integrations; documented
ingestion/application routing; single write authority; lag monitoring
and RPO alerts; authorized failover; data-loss assessment; DR tests
measuring actual RPO/RTO; tested failback; and assigned ownership.

## 67.114 SRE/DBRE Account Replication Checklist

Validate service/owner/RPO/RTO; accounts/regions/clouds;
account/database/role/user/warehouse/integration inventories; external
dependencies; supported/non-replicated objects; security/residency;
replication scope/group/secondary/initial refresh;
databases/freshness/roles/users/warehouses/authentication/service
accounts/integrations; ingestion/application routing; split-brain
prevention; monitoring/RPO alerts; failover/failback/logical-corruption
runbooks; DR test; actual RPO/RTO; and remediation tracking.

## 67.115 Operational Quick Reference

Service Requirements → Define RPO/RTO → Inventory Account → Map
Dependencies → Define DR Scope → Select Secondary → Configure
Replication → Initial Refresh → Validate Data/RBAC/Auth/Compute →
Validate Integrations → Automate Refresh → Monitor RPO → DR Test →
Measure RPO/RTO → Failover/Failback Runbook.

## 67.116 Key Takeaways

1.  Account replication extends DR beyond individual databases.
2.  Production services depend on account-level and external components.
3.  Account replication is not a backup.
4.  Logical corruption can replicate.
5.  Define service-level RPO.
6.  Define service-level RTO.
7.  RTO includes application recovery, not just data promotion.
8.  Inventory the entire account.
9.  Inventory databases.
10. Inventory roles and users.
11. Inventory warehouses.
12. Inventory integrations.
13. Map external dependencies.
14. Do not assume every object replicates.
15. Validate current Snowflake capabilities.
16. Choose an appropriate secondary failure domain.
17. Cross-cloud DR requires additional planning.
18. Review the entire scope of each selected account object type.
19. Avoid unnecessary DR scope.
20. Monitor actual replication lag.
21. Authentication must be tested.
22. Service accounts must be tested.
23. RBAC must be validated.
24. External integrations require end-to-end testing.
25. Replication does not automatically redirect ingestion.
26. Prevent dual writers.
27. Preserve secondary state during logical corruption investigations.
28. Failover requires data-loss assessment.
29. Compare observed transaction exposure and elapsed recovery with the approved objectives.
30. Failback is part of the DR design.

## 67.117 Chapter completion checklist

- [ ] Explain which settings select named objects and which select entire account categories.
- [ ] Identify target-only objects and evaluate first-refresh risks.
- [ ] Verify local or replicated permissions, login, warehouse readiness and control totals.
- [ ] Distinguish read-only continuity from writable service recovery.
- [ ] Record snapshot age, transaction exposure and interruption-to-acceptance time.
- [ ] Verify writer isolation, controlled failback and cleanup requirements.

### Snowflake documentation

- [Supported objects, edition requirements and grant behavior](https://docs.snowflake.com/en/user-guide/account-replication-intro)
- [CREATE REPLICATION GROUP](https://docs.snowflake.com/en/sql-reference/sql/create-replication-group)
- [ALTER REPLICATION GROUP](https://docs.snowflake.com/en/sql-reference/sql/alter-replication-group)
- [SHOW REPLICATION GROUPS](https://docs.snowflake.com/en/sql-reference/sql/show-replication-groups)
- [Replication group refresh history](https://docs.snowflake.com/en/sql-reference/functions/replication_group_refresh_history)
- [Account configuration, global identifiers and first refresh](https://docs.snowflake.com/en/user-guide/account-replication-config)
- [Replication monitoring](https://docs.snowflake.com/en/user-guide/account-replication-monitor)
- [SHOW REPLICATION ACCOUNTS](https://docs.snowflake.com/en/sql-reference/sql/show-replication-accounts)
- [DROP REPLICATION GROUP](https://docs.snowflake.com/en/sql-reference/sql/drop-replication-group)

Next chapter — [Snowflake Failover Groups](68-snowflake-failover-groups.md)
