# Chapter 80 — Snowflake Production Incident Investigation Runbook

## 80.1 Start with customer impact

Use §80.7 for the first five minutes and §80.69 to coordinate the investigation. Follow the symptom that best describes the affected workflow. Record separate hypotheses when several symptoms appear together.

| Report | First evidence | Procedure |
| --- | --- | --- |
| Requests time out | Application trace and query IDs | §80.70 |
| A delivery is missing | Source manifest and last complete target batch | §80.71 |
| Login or SQL access fails | Last successful operation and new session evidence | §80.72 |
| Credits spike | Service, metering interval and workload volume | §80.73 |
| Values are wrong | Affected keys, versions and last trusted checkpoint | §80.74 |
| Regional outage suspected | Service status, independent probes and business impact | [Chapter 70](70-snowflake-disaster-recovery-runbook-testing.md) |

**Safety boundary.** The SQL examples use illustrative objects. Verify the account, region and role in §80.8. Replace OPS_DB and angle-bracket placeholders with authorized values. Diagnostic compute can incur credits. Section 80.51 contains a separate cancellation action. Never run this chapter as a batch. Escalate suspected exposure or compromise to Security and Compliance immediately and protect the original evidence.

## 80.2 Primary Objectives

1.  Minimize customer impact and protect data integrity.
2.  Establish scope.
3.  Preserve evidence.
4.  Identify the failed layer.
5.  Apply the minimum safe mitigation.
6.  Validate recovery.
7.  Prevent recurrence.

## 80.3 Define a testable incident statement

Write down the affected user journey, first observed failure, normal behavior, observed behavior and scope. For example, “Patient search p95 increased from 3 to 40 seconds at 10:15 UTC. Login and unrelated dashboard requests are still succeeding.” Keep the suspected cause separate.

## 80.4 Assign severity by business impact

Use the local severity policy. Assess the number of affected customers, criticality of the workflow, duration, available workarounds and potential data harm. Escalate integrity and security risks even when the application continues to respond.

## 80.5 Assign responsibilities

| Owner | Decision or deliverable |
| --- | --- |
| Incident commander | Severity, priorities, authorized changes and next review |
| DBRE/SRE | Query, lock, warehouse and telemetry evidence |
| Application owner | Trace correlation, client behavior and customer validation |
| Data Engineering and data owner | Batch reconciliation, replay scope and correctness |
| Security and network owners | Identity, access, transport and containment |
| FinOps | Spend exposure and cost follow-up |
| Communications owner | Time-stamped updates and handoff |

Name one owner for each active investigation. Record all interventions in a shared timeline to avoid conflicting changes.

## 80.6 Start a UTC timeline

For each event capture event time, time first observed, source, owner, description and confidence. Mark estimated timestamps explicitly. Keep separate milestones for last known good, impact start, detection, declaration, first mitigation, customer recovery, validation and closure. Record the next update time.

## 80.7 First five minutes

1. Confirm the failing workflow and scope with the service owner. Start the incident record and assign command.
2. Verify context with §80.8 and check the affected region in §80.9. If login fails, continue from an authorized monitoring session.
3. Capture one failing request and one comparable successful request. Preserve timestamps, query or batch IDs and recent deployments.
4. Identify immediate data or security risks. Coordinate urgent containment without waiting for delayed reporting views.
5. Publish a sanitized internal update covering impact, confirmed evidence, current action and next update time.

## 80.8 Verify Environment

```sql
SELECT
    CURRENT_ORGANIZATION_NAME(),
    CURRENT_ACCOUNT_NAME(),
    CURRENT_REGION(),
    CURRENT_USER(),
    CURRENT_ROLE(),
    CURRENT_SECONDARY_ROLES(),
    CURRENT_WAREHOUSE(),
    CURRENT_DATABASE(),
    CURRENT_SCHEMA();
```

Confirm you are investigating the correct environment.

## 80.9 Snowflake Service Health

Determine whether there is a known Snowflake service event affecting the
account or region. Check [Snowflake service status](https://status.snowflake.com/) for the affected cloud/region and record the incident reference if present.

Do not assume every production problem is account-local. At the same
time, do not stop internal investigation simply because external service
status appears healthy. For suspected Snowflake platform issues or sustained material impact, open an authorized Snowflake Support case in parallel with mitigation. Provide account/region, UTC incident window, affected query IDs, symptoms, errors, scope, business impact and attempted mitigation; avoid attaching secrets or regulated data. Follow the support plan and organizational escalation criteria.

## 80.10 Probe a session

```sql
SELECT CURRENT_TIMESTAMP() AS observed_at;
```

A response proves this session can execute a trivial statement. Check a bounded, approved read through the application’s normal identity and network path to test warehouse access. Validate freshness separately.

## 80.11 Determine who is affected

Compare a failing request with a successful control in the same time window. Check whether they share the same identity, warehouse, region, network path, query family or batch. Identify at least one unaffected dependency when evidence permits.

## 80.12 Route by scope

| Scope | Compare first |
| --- | --- |
| One statement family | Execution profile, parameters and input distribution |
| One identity | Login method, session roles and policy changes |
| One application | Deployment, request volume, client pool and retries |
| One warehouse | Active queue, cluster state and shared workloads |
| One pipeline | Last complete manifest and downstream watermark |
| Multiple warehouses | Shared application dependencies, account health and region |
| Many failed logins | Identity provider, network route and policy scope |

## 80.13 Review changes

Compare the last successful and first failed operations against deployment records, role changes, credential rotation, warehouse configuration, task schedules, schema replacements, traffic patterns and cloud events. Preserve the exact version or change identifier.

## 80.14 Use correlation to prioritize checks

A deployment at 13:55 UTC followed by errors at 14:00, detection at 14:02 and declaration at 14:05 gives a five-minute investigation window between deployment and impact. Check whether the changed component is on the failing path and whether unaffected controls use the same version.

## 80.15 Inspect recent warehouse activity

Use Snowsight or Information Schema during an incident. This query omits END_TIME_RANGE_END so active statements are eligible.

```sql
SELECT query_id, warehouse_name, execution_status, start_time,
       total_elapsed_time, compilation_time, execution_time,
       queued_overload_time, queued_provisioning_time,
       queued_repair_time, transaction_blocked_time
FROM TABLE(OPS_DB.INFORMATION_SCHEMA.QUERY_HISTORY_BY_WAREHOUSE(
    WAREHOUSE_NAME => '<WAREHOUSE_NAME>',
    END_TIME_RANGE_START => DATEADD('hour', -2, CURRENT_TIMESTAMP()),
    RESULT_LIMIT => 10000
))
ORDER BY start_time DESC
LIMIT 100;
```

Durations are milliseconds. The function selects up to 10,000 visible records before outer filters. A busy warehouse can hide an older active statement. Narrow by user or session and corroborate with application telemetry. SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY can lag up to 45 minutes. Use it for historical comparisons after the interval is complete.

## 80.16 Separate failed and canceled queries

```sql
SELECT query_id, warehouse_name, start_time, error_code,
       CASE WHEN error_message ILIKE '%SQL execution canceled%' THEN 'CANCELED'
            WHEN LOWER(execution_status) = 'failed_with_incident' THEN 'INCIDENT'
            ELSE 'FAILED' END AS outcome
FROM TABLE(OPS_DB.INFORMATION_SCHEMA.QUERY_HISTORY(
    END_TIME_RANGE_START => DATEADD('hour', -1, CURRENT_TIMESTAMP()),
    END_TIME_RANGE_END => CURRENT_TIMESTAMP(),
    RESULT_LIMIT => 10000
))
WHERE LOWER(execution_status) IN ('failed_with_error', 'failed_with_incident')
   OR error_message ILIKE '%SQL execution canceled%'
ORDER BY start_time DESC
LIMIT 100;
```

Inspect sensitive error details only in restricted tooling. Account Usage uses the failure labels fail and incident. A canceled statement may reflect a timeout or operator action. Check the client and incident timeline.

## 80.17 Find work still in progress

```sql
SELECT query_id, warehouse_name, execution_status, start_time,
       DATEDIFF('second', start_time, CURRENT_TIMESTAMP()) AS age_seconds
FROM TABLE(OPS_DB.INFORMATION_SCHEMA.QUERY_HISTORY_BY_WAREHOUSE(
    WAREHOUSE_NAME => '<WAREHOUSE_NAME>',
    END_TIME_RANGE_START => DATEADD('hour', -2, CURRENT_TIMESTAMP()),
    RESULT_LIMIT => 10000
))
WHERE LOWER(execution_status) IN ('running', 'queued', 'blocked', 'resuming_warehouse')
ORDER BY age_seconds DESC
LIMIT 50;
```

Age includes waiting. Repeat the check before intervening because a statement may finish between observations. Investigate purpose and ownership before considering cancellation.

## 80.18 Identify the largest contributor

Compare compilation, overload, provisioning, repair, transaction blocking and execution against a matched baseline. Record the client journey separately. Parallel statements, result fetch and retries can overlap. Do not add their durations as if they were consecutive.

## 80.19 Overload example

A statement with 44 seconds of overload wait in 50 seconds elapsed spent 88% of its time waiting for capacity. Execution took five seconds. Check §80.25 for concurrent demand before attributing the delay to a particular workload.

## 80.20 Execution example

A statement with 47 seconds of execution in 50 seconds elapsed and zero overload waiting deserves a profile review. Inspect scans, join output, sort and aggregation volume and spill against a healthy execution.

## 80.21 Warehouse Investigation

```sql
SHOW WAREHOUSES;
```

Capture state, size, auto-suspend, auto-resume, min/max clusters,
scaling policy, and resource monitor where applicable.

## 80.22 Queueing

High `QUEUED_OVERLOAD_TIME` indicates warehouse contention/concurrency
should be investigated.

## 80.23 Provisioning

High `QUEUED_PROVISIONING_TIME` may indicate waiting for warehouse
provisioning, resume, or resize behavior.

## 80.24 Identify the waiting transaction and blocker

In a diagnostic session, begin with the following read-only commands.

```sql
SHOW LOCKS;
SHOW TRANSACTIONS;
```

By default these show the current user’s activity. Account-wide IN ACCOUNT visibility requires ACCOUNTADMIN. Coordinate with the authorized administrator instead of escalating the application role. An empty snapshot cannot exclude a different user’s blocker or a lock that has cleared.

```sql
SELECT query_id AS waiting_query_id, object_name,
       transaction_id AS waiting_transaction_id,
       requested_at, acquired_at, blocker_queries
FROM SNOWFLAKE.ACCOUNT_USAGE.LOCK_WAIT_HISTORY
WHERE query_id = '<verified-blocked-query-id>'
ORDER BY requested_at;
```

REQUESTED_AT refers to the waiter and ACQUIRED_AT to the holder. Do not subtract these timestamps to measure wait duration. Use TRANSACTION_BLOCKED_TIME from query history. Inspect earlier statements in the blocker transaction because the first reported query may have inherited an existing lock. A Snowflake background process may have no blocker query ID. Keep the array in restricted evidence.

Work with the transaction owner to assess commit or rollback. Canceling one statement can leave an explicit transaction open. See [Chapter 81](81-snowflake-locks-transactions-concurrency.md).

## 80.25 Check warehouse contention

```sql
SELECT start_time, end_time, avg_running, avg_queued_load,
       avg_queued_provisioning, avg_blocked
FROM TABLE(OPS_DB.INFORMATION_SCHEMA.WAREHOUSE_LOAD_HISTORY(
    DATE_RANGE_START => DATEADD('hour', -1, CURRENT_TIMESTAMP()),
    DATE_RANGE_END => DATEADD('minute', -1, CURRENT_TIMESTAMP()),
    WAREHOUSE_NAME => '<WAREHOUSE_NAME>'
))
ORDER BY start_time;
```

The selected range uses five-second buckets and excludes the newest minute for accuracy. Values represent aggregate time in a state divided by bucket length and can exceed one. Align the queue spike with actual workload overlap, cluster starts, retry volume and API traffic. A scheduled start alone cannot identify the competing query.

## 80.26 Attribute workloads

Use a non-sensitive tag such as `service=patient360-api,operation=search`. Check tags against deployment and scheduler logs. Stale tags on pooled connections can misattribute work. Exclude customer identifiers, raw parameters and credentials.

## 80.27 Trace a missing delivery

Follow one immutable batch through the producer manifest, storage receipt, stage, pipe or bulk COPY, target reconciliation, transformation and consumer read. Stop at the first boundary where evidence is missing. Keep replay paused until committed effects are known.

## 80.28 Check the expected stage prefix

```sql
LIST @DAP.L1.EMPI_STAGE/<verified-batch-prefix>/;
```

Compare exact path, version, size and producer checksum in restricted tooling. LIST establishes visibility for the current role only.

## 80.29 Read pipe status selectively

```sql
WITH health AS (
    SELECT PARSE_JSON(SYSTEM$PIPE_STATUS('DAP.L1.EMPI_PIPE')) AS info
)
SELECT info:executionState::STRING AS pipe_state,
       info:pendingFileCount::NUMBER AS pending_files,
       info:lastIngestedTimestamp::STRING AS last_ingested
FROM health;
```

A RUNNING pipe with no pending files cannot establish that the expected notification arrived. Check the actual load record.

## 80.30 Verify the pipe definition

```sql
SHOW PIPES IN SCHEMA DAP.L1;
DESC PIPE DAP.L1.EMPI_PIPE;
```

Match the target, stage path, file pattern and notification destination to the deployment record.

## 80.31 Check recent file load history

```sql
SELECT status, pipe_name, pipe_received_time, last_load_time,
       row_parsed, row_count, error_count
FROM TABLE(DAP.INFORMATION_SCHEMA.COPY_HISTORY(
    TABLE_NAME => 'DAP.L1.EMPI',
    START_TIME => DATEADD('hour', -2, CURRENT_TIMESTAMP())
))
WHERE file_name = '<verified-relative-path>'
ORDER BY last_load_time DESC;
```

This function covers 14 days. A failed or aborted bulk operation may require the original COPY result and query ID. Check visibility and object recreation before interpreting missing history. Use channel and offset evidence for streaming ingestion.

## 80.32 Check the next handoff

Reconcile keys, versions, totals and the batch cutoff in L1 before shifting focus to L2. If L1 is complete, check downstream task history, stream consumption and publication. Avoid replaying the landing file to fix a downstream delay.

## 80.33 Authentication Incident

- Login failure
- Key-pair failure
- OAuth rejection
- SSO failure
- Network-policy block

## 80.34 Check login evidence

```sql
SELECT event_id, event_timestamp, is_success, error_code,
       CASE WHEN user_name IS NULL THEN 'UNRESOLVED'
            ELSE 'IDENTIFIED' END AS identity_state
FROM TABLE(OPS_DB.INFORMATION_SCHEMA.LOGIN_HISTORY(
    TIME_RANGE_START => DATEADD('hour', -1, CURRENT_TIMESTAMP()),
    RESULT_LIMIT => 10000
))
ORDER BY event_timestamp DESC
LIMIT 100;
```

Correlate timestamps and event IDs with the affected client in restricted tooling. Some failed attempts have no resolved user. Account Usage LOGIN_HISTORY can lag two hours. Missing events can also reflect role visibility or a failure before Snowflake received a request.

## 80.35 Authentication Timeline

- Last successful login
- First failed login
- Credential rotation
- Application deployment
- Network change
- Policy change

## 80.36 Authorization Incident

Authentication works but the operation fails.

- Warehouse not authorized
- Database not authorized
- Schema not authorized
- Table not authorized
- Insufficient privileges
- Object does not exist or not authorized

## 80.37 Preserve the application context

Capture the first query using the original application session before switching roles.

```sql
SELECT CURRENT_USER(), CURRENT_ROLE(), CURRENT_SECONDARY_ROLES(), CURRENT_WAREHOUSE();
```

Run these separate checks as an authorized reviewer.

```sql
SHOW GRANTS TO USER SVC_PATIENT360;
SHOW GRANTS TO ROLE PATIENT360_APP_ROLE INCLUDE HIERARCHY;
SHOW GRANTS ON WAREHOUSE PATIENT360_APP_WH;
SHOW GRANTS ON DATABASE DAP;
SHOW GRANTS ON SCHEMA DAP.L2;
SHOW GRANTS ON TABLE DAP.L2.EMPI;
```

Trace inherited roles and grants to the actual session. Administrative success alone cannot establish service access.

## 80.38 Trace table read privileges

For a typical warehouse-backed read check warehouse, database and schema USAGE plus SELECT on the intended table or view. Verify the object type, exact spelling and deployment history. Test the approved application workflow before proposing broader access.

## 80.39 Application vs Snowflake

Application latency is not automatically Snowflake query latency.

- Application request duration
- Snowflake queue time
- Snowflake execution time
- Result fetch time
- Network time
- Application processing

## 80.40 Separate application and server latency

For a single 45-second request containing one three-second SQL statement, investigate the other 42 seconds using trace spans. Look at pool acquisition, authentication, network, fetch, serialization and downstream calls. Verify retry and parallel execution behavior before subtracting durations.

## 80.41 Check the application network path

If no attempt appears after accounting for visibility and lag, check DNS resolution, proxies, egress addresses, firewall policy, routing, private endpoints and TLS from the failing runtime. Keep certificate validation enabled.

## 80.42 External Components

Check the dependencies on the affected request path.

- S3
- Azure Blob
- GCS
- Identity provider
- OAuth provider
- Secret manager
- DNS
- Cloud event notification
- Kafka/connectors
- Applications

The failed layer may be outside Snowflake.

## 80.43 Cost Incident

- Credit spike
- Warehouse running unexpectedly
- Additional clusters
- Repeated query execution
- Retry storm
- Unexpected ingestion usage
- Task frequency increase

## 80.44 Cost Investigation

- Which warehouse/service?
- When did cost increase?
- Did warehouse size change?
- Did runtime increase?
- Did concurrency increase?
- Did cluster count increase?
- Did query volume increase?
- Did retries increase?
- Did schedule change?

## 80.45 Separate current availability from historical spend

```sql
SHOW RESOURCE MONITORS;
```

Check assignment, quota, trigger action and reset time before changing a limit. A warehouse monitor does not cover every serverless service. For retrospective comparison use a UTC reporting session. The example leaves 12 hours for delayed metering and compares two complete 24-hour intervals.

```sql
WITH cutoff AS (
    SELECT DATE_TRUNC('hour', DATEADD('hour', -12, CURRENT_TIMESTAMP())) AS until_hour
)
SELECT service_type,
       CASE WHEN start_time >= DATEADD('hour', -24, until_hour)
            THEN 'RECENT' ELSE 'PRIOR' END AS comparison_window,
       SUM(credits_used_compute) AS compute_credits,
       SUM(credits_used_cloud_services) AS cloud_services_credits
FROM SNOWFLAKE.ACCOUNT_USAGE.METERING_HISTORY
CROSS JOIN cutoff
WHERE start_time >= DATEADD('hour', -48, until_hour)
  AND start_time < until_hour
GROUP BY 1, 2
ORDER BY service_type, comparison_window;
```

Reporting can lag three hours for ordinary compute, six for cloud services and twelve for Snowpipe Streaming. Use current workload telemetry during an active incident. Compare traffic and successful business requests as well as credits. Reconcile adjusted billed credits with METERING_DAILY_HISTORY. Missing service rows require investigation.

## 80.46 Data Correctness Incident

- Duplicate records
- Missing records
- Wrong values
- Stale data
- Partial load
- Schema drift
- Incorrect transformation

Do not declare recovery merely because queries execute successfully.

## 80.47 Data Validation

- Row counts
- Distinct business keys
- Null rates
- Duplicates
- Date ranges
- Expected partitions
- Business totals
- Source-to-target counts

## 80.48 Preserve Evidence

Capture the available evidence before intervention.

- Query IDs
- Query timing
- Query Profile
- Warehouse state
- Warehouse configuration
- Pipe status
- Load history
- Login history
- Grants
- Errors
- Application metrics
- Deployment version
- Timeline

Production evidence can become difficult to reconstruct after remediation. Preserve relevant artifacts securely with timestamp, source, collector, scope and collection lag. Do not delay urgent containment merely to collect every artifact. Never expose raw query text, results, private keys or PHI to a broad incident channel.

## 80.49 Coordinate changes

Assign one operator to each approved intervention. Record the before-state, target, approver, expected effect, observation interval and reversal trigger. Change one major variable at a time when possible. If urgent containment requires parallel changes, timestamp each and document the limits on causal attribution.

## 80.50 Minimum Safe Mitigation

Prefer the smallest reversible action that restores service. Record the verified target, exact command, approver, expected effect, validation thresholds, rollback trigger, owner and expiry. Reversibility of DML/DDL, credential changes and data replay is not guaranteed; define a tested recovery path before destructive action.

- Pause noncritical batch
- Move ETL workload
- Temporarily resize warehouse
- Restore valid credential
- Restore missing privilege
- Correct notification path
- Cancel pathological query
- Rollback deployment

## 80.51 Cancel only a verified active statement

**Separate authorized action.** Confirm the active query ID, owning application, retries, transaction and task dependencies. Stop if identity or impact is uncertain. For another user’s warehouse query check applicable OPERATE or OWNERSHIP privileges. Task operations require appropriate task authority.

```sql
SELECT SYSTEM$CANCEL_QUERY('<verified-active-query-id>');
```

Verify terminal status, open transactions, committed results and downstream effects. A cancellation cannot undo a committed write. Do not use a warehouse-wide abort to resolve one slow query.

## 80.52 Rollback

If an incident begins immediately after a reversible deployment or
configuration change, rollback may be safer than debugging indefinitely
in production.

## 80.53 Emergency Scaling

If evidence shows compute capacity is the immediate bottleneck,
temporary scaling may restore service.

- Queue time
- Execution time
- Application latency
- Credits

Then determine whether to retain or revert. Standard warehouse resize affects new executions, not queries already running. Set an explicit cost budget and expiry; monitor new query latency and revert/reconcile IaC when the incident is stable.

## 80.54 Isolate work without losing it

If API, BI and ETL share compute, identify the precise workloads to reroute. Keep unaffected traffic on its existing path. Verify grants, budget, target capacity and checkpoints before moving a batch. Drain the original worker and confirm one writer. Compare API latency, batch freshness and total credits. Restore the previous route if validation fails and replay safety is established.

## 80.55 Retry Storm Mitigation

Coordinate retry controls with the application owner.

- Reduce retries
- Bound concurrency
- Add backoff
- Add jitter
- Adjust timeout carefully

Coordinate with the application team. A client timeout can leave a statement running or a write committed. Preserve request/query IDs, verify outcome and reconcile ambiguous writes before retries. Monitor error rate and affected customer workflows as well as reduced load.

## 80.56 Recovery Is Not Incident Closure

Service recovery means customer impact stopped.

Incident closure requires additional validation.

## 80.57 Validate recovery

| Check | Evidence required |
| --- | --- |
| Customer workflow | Successful application-context operation with expected output |
| Performance | Error rate and latency within the agreed objective at representative volume |
| Data integrity | Reconciled keys, totals and agreed freshness confirmed by the data owner |
| Access | Intended operation succeeds and no unapproved access remains |
| Dependencies | Paused or displaced jobs have an owner and a safe restart path |
| Cost | Temporary capacity has an expiry and delayed checks have a named owner |

Record missing evidence as unverified. Use §80.106 to practice the distinction between validation and closure.

## 80.58 Observation Window

After recovery, observe the system long enough to ensure the problem
does not immediately recur.

Use a duration appropriate to workload frequency and incident type, including the next relevant traffic peak or pipeline run. Agree on numeric SLO and data-completeness criteria, rollback triggers and monitoring owner before transition to recovered state.

## 80.59 Compare against a matched baseline

Compare application p50, p95 and p99 latency, error rate, query waits, execution time, ingestion lag and credit rate. Record sample counts, traffic volume, warehouse size, input data and time of day. Include failed requests separately so a timeout spike cannot make successful latency appear healthier.

## 80.60 Prepare the next update

Name the affected workflow, UTC impact window, confirmed evidence, action taken, current risk, validation owner and next update time. Keep technical hypotheses out of customer-facing messages until confirmed.

## 80.61 Example internal update

> Patient360 searches have been slower since 10:15 UTC. At 10:20 UTC, p95 response time reached 40 seconds compared with the usual 3 seconds. One affected statement spent 34 seconds waiting for warehouse capacity.
>
> Data Engineering has paused new submissions from a noncritical batch. We’re checking whether search latency improves and whether the batch can still meet its freshness target. We’ll update you by 10:35 UTC.

## 80.62 Avoid a premature diagnosis

State the measurement, identify the hypothesis and specify what evidence would change the conclusion. For example, “Overload increased during the ETL window. We are comparing queue time and retries after pausing new batch submissions.”

## 80.63 Root Cause Standard

Use these questions to guide the review.

- What failed?
- Why did it fail?
- Why did it affect customers?
- Why did controls not prevent it?
- Why did detection/mitigation take the observed time?

## 80.64 Separate cause from contributing factors

An overlapping ETL schedule can trigger contention. Retry amplification can worsen it. A missing alert can delay detection. Compare with matched traffic windows and deployment evidence before labeling any of these the root cause. Preserve unresolved alternatives for follow-up.

## 80.65 Five Whys

The Five Whys can help uncover systemic causes but should not be forced
into an artificial chain.

Focus on architecture, process, monitoring, automation, capacity, and
change management rather than individual blame.

## 80.66 Corrective Action Categories

Choose corrective actions relevant to the confirmed failure.

- Immediate correction
- Permanent remediation
- Monitoring
- Automation
- Testing
- Capacity
- Documentation
- Ownership
- Change management

## 80.67 Recognize an incomplete action item

“Monitor Snowflake” leaves the signal, threshold, notification owner and acceptance test undefined.

## 80.68 Make prevention measurable

Example action for Data Platform SRE, due within 14 days of review. Implement a service alert when p95 overload wait exceeds the agreed threshold for ten consecutive minutes at sufficient traffic volume. Test sustained load, a short burst and missing telemetry. Verify that the page reaches the assigned owner, links to the runbook and reports the warehouse and sample count. Use a recent telemetry source and measure detection delay separately from the alert window.

## 80.69 Master incident runbook

1. Assign severity, incident command and a communications owner. Record customer impact and the next update time.
2. Verify environment, scope, last success and first failure. Check the service status page and relevant changes.
3. Select the matching procedure in §§80.70–74. Start parallel work only where the evidence supports it.
4. Preserve restricted evidence and list each hypothesis with a test that could disprove it. Escalate security or data risk immediately.
5. Coordinate the smallest authorized intervention with an explicit validation and reversal plan. Record each change.
6. Validate service and data with the owners. Observe a representative peak or delivery cycle. Reopen investigation on regression.
7. Restore temporary settings or assign an approved disposition. Document unresolved risks, incident timeline and owner handoff.
8. Follow the local closure policy. Schedule the review and track prevention work to completion.

## 80.70 Slowness Runbook

For a reported slowdown, begin with the affected request.

1.  Capture affected query IDs.
2.  Establish normal runtime.
3.  Break down total elapsed time.
4.  Check queueing.
5.  Check execution.
6.  Check transaction blocking.
7.  Check Query Profile.
8.  Check spill/scans/joins.
9.  Check warehouse load.
10. Check concurrent workloads.
11. Check application latency.
12. Compare last-good/bad execution.
13. Mitigate based on evidence.
14. Validate performance and cost.

Use [Chapter 76 — Query Slowness](76-snowflake-query-slowness-troubleshooting.md) and [Chapter 77 — Warehouse Concurrency](77-snowflake-warehouse-concurrency-troubleshooting.md) for deeper investigation.

## 80.71 Missing Data Runbook

Use the expected batch as the unit of investigation.

1.  Identify expected data/file.
2.  Verify source.
3.  Verify storage.
4.  LIST stage.
5.  Check COPY/load history.
6.  Check Snowpipe.
7.  Check target table.
8.  Check transformation.
9.  Check downstream consumer.
10. Validate counts.
11. Determine safe replay.
12. Prevent duplicates.
13. Validate business completeness.

Use [Chapter 78 — Data Loading and Snowpipe](78-snowflake-data-loading-snowpipe-troubleshooting.md).

## 80.72 Access Runbook

Identify the first failed step.

1.  Determine authentication vs authorization.
2.  Capture exact error.
3.  Verify account.
4.  Check login history.
5.  Check identity state.
6.  Check source IP/network policy.
7.  Check credentials/SSO/OAuth.
8.  If login succeeds, verify role.
9.  Verify warehouse.
10. Verify database/schema/object grants.
11. Check recent RBAC changes.
12. Apply minimum approved remediation.
13. Retest with application context.

Use [Chapter 79 — Authentication and Permissions](79-snowflake-authentication-permission-troubleshooting.md).

## 80.73 Cost Spike Runbook

1.  Identify incident window.
2.  Identify cost domain.
3.  Identify warehouse/service.
4.  Check warehouse size.
5.  Check runtime.
6.  Check query volume.
7.  Check concurrency.
8.  Check cluster count.
9.  Check retries.
10. Check task frequency.
11. Check ingestion.
12. Check recent changes.
13. Compare baseline.
14. Assess dependencies, impact and recovery options before proposing suspension.
15. Stop only the approved workload and verify unaffected services.
16. Correct root cause.
17. Monitor credits.

## 80.74 Data Correctness Runbook

1.  Define incorrect business result.
2.  Identify source.
3.  Compare source-to-target.
4.  Identify first incorrect layer.
5.  Check load history.
6.  Check schema drift.
7.  Check transformation.
8.  Check MERGE logic.
9.  Check duplicate/replay activity.
10. Check recent deployment.
11. Isolate affected data.
12. Preserve current state, assess Time Travel retention/transaction status, isolate and reconcile historical/source data, then restore only the approved affected records. Never overwrite the live table without preserving legitimate subsequent writes.
13. Validate with business/data owner, including key-level reconciliation, completeness and downstream correctness.
14. Prevent recurrence.

## 80.75 Evidence Package

Retain the evidence needed to reproduce the investigation.

- Incident timeline
- Query IDs
- Relevant SQL metadata
- Query Profile evidence
- Warehouse metrics
- Login evidence
- Pipe/load evidence
- Application metrics
- Configuration changes
- Deployment IDs
- Screenshots where appropriate
- Mitigation commands
- Validation results

Never include secrets or unnecessary PHI/PII. Store sensitive artifacts in restricted incident evidence storage with retention consistent with policy; use redacted summaries for Slack and general RCA documents.

## 80.76 Protect access during response

Use approved incident identities and restricted evidence storage. Keep passwords, keys, tokens and regulated records out of tickets and general channels. Do not relax MFA, network policies or broad role restrictions as diagnostic shortcuts.

## 80.77 Break-Glass

If break-glass access is required, it should be approved, audited,
time-bounded, minimum required, revoked afterward, and reviewed.

## 80.78 Useful Automation

Start with read-only collection and restrict the output.

- Query history
- Failed queries
- Queueing
- Warehouse state
- Warehouse metering
- Pipe status
- Load history
- Login failures
- Task failures
- Cost anomalies

## 80.79 Automated Remediation Caution

Do not automatically resize warehouses, cancel queries, suspend
warehouses, replay files, refresh pipes, grant privileges, or rotate
credentials without strong guardrails and a well-defined failure model.

## 80.80 Incident Dashboard

Group these signals by service and environment.

- Query P50/P95/P99
- Failed queries
- Queued overload
- Provisioning delay
- Transaction blocking
- Warehouse state
- Warehouse credits
- Concurrency
- Spill
- Data ingestion latency
- Load failures
- Pipe health
- Task failures
- Login failures
- Cost trend

## 80.81 Know Normal

Record the expected range for each critical workload.

- Normal query latency
- Normal queueing
- Normal concurrency
- Normal ingestion latency
- Normal login failure rate
- Normal warehouse credits
- Normal data volume

Without baselines, incident diagnosis becomes guesswork.

## 80.82 Define an actionable alert

Include the affected service, observed value, target, duration, sample count, evidence freshness, escalation owner and runbook link. Alert separately when collection stops. Missing data must never silently clear a service alarm.

## 80.83 Preventive Review

Review prevention and response with the service owners.

- Could monitoring have detected this earlier?
- Could automation have prevented it?
- Was capacity sufficient?
- Was workload isolation sufficient?
- Was change validation sufficient?
- Was rollback available?
- Was ownership clear?
- Was the runbook sufficient?

## 80.84 Incident Readiness

Check readiness before onboarding a critical workload.

- Owner
- SLA
- Architecture
- Dependencies
- Dashboard
- Alerts
- Runbook
- Escalation
- Rollback
- Recovery procedure
- Data validation
- Capacity baseline
- Cost baseline

## 80.85 Patient360 exercise — query slowness

At 10:15 UTC customers report slow search. At 10:20 UTC p95 API latency is 40 seconds against a three-second baseline. These are synthetic observations for an incident rehearsal.

## 80.86 Examine one trace

A 40-second request includes one 39-second Snowflake statement. It spends 34 seconds in overload waiting and four in execution. ETL began at 10:14 UTC on the shared warehouse. The individual trace and the service percentile happen to have the same duration in this exercise.

## 80.87 Interpret the evidence

Overload accounts for 87.2% of the statement interval, calculated as 34 divided by 39. The trace confirms waiting. The ETL start time alone cannot identify which workload caused the queue. Check retries, concurrent BI activity and changes in available clusters.

## 80.88 Apply and validate the intervention

At 10:22 UTC the authorized batch owner pauses new noncritical submissions. At 10:28 UTC the application owner confirms normal workflow behavior and the data owner verifies the affected records. At 10:33 UTC a repeat check confirms the agreed latency and error thresholds. The next observation checkpoint is 10:45 UTC. Document remaining uncertainty about the cause.

## 80.89 Determine follow-up

For this exercise the alert fired at 10:17 UTC. Detection took two minutes from the 10:15 impact start. Customer recovery at 10:28 took 13 minutes from impact, or six minutes from mitigation. The 10:33 validation and 10:45 observation checkpoint are separate milestones. Confirm safe batch restart and freshness before closure. Test isolation against matched peaks before adopting it permanently.

## 80.90 Scenario — missing EMPI data

At 14:30 UTC the consumer reports stale records in DAP.L2.EMPI. The source batch has passed its expected publication deadline.

## 80.91 Evidence

- Source file exists
- Stage sees file
- Snowpipe loaded file
- DAP.L1.EMPI current
- DAP.L2.EMPI stale

## 80.92 Investigate the first failed handoff

If the L1 manifest reconciles but expected L2 records are missing, investigate task runs, stream consumption, transformation rules and the publication watermark. Hold the landing-file replay. The exact downstream cause remains open.

## 80.93 Scenario — authentication

At 16:00 UTC the service identity SVC_PATIENT360 begins failing on new connections. Existing sessions still respond.

## 80.94 Verify the rotation sequence

A fresh connection fails immediately after rotation. The deployment still references the previous secret version. Compare its approved fingerprint with both registered public-key slots. A new key in one slot alone cannot explain the failure.

## 80.95 Confirm the credential mismatch

If neither slot contains the old fingerprint and a canary using the replacement succeeds from the same runtime, verify whether early key retirement caused the outage. Follow §79.24 for the approved rotation process. Escalate suspected compromise to Security.

## 80.96 Scenario — Authorization

Application can query existing tables but not a newly deployed table.

- Authentication succeeds
- Role correct
- Warehouse correct
- Database/schema accessible
- New table missing intended role access

## 80.97 Verify the grant history

Confirm the object’s exact identity and intended access. Compare schema and database future grants, inherited reader privileges and deployment records. Establish whether new-table access was approved before treating the missing grant as a deployment defect.

## 80.98 Scenario — Cost Spike

Credits double overnight.

- Warehouse size unchanged
- Query volume triples
- Repeated attempts follow application timeouts
- Warehouse runs continuously

## 80.99 Test retry amplification

Compare attempts per unique request, successful transactions, warehouse runtime and credits in matched windows. Confirm repeated attempts against trace IDs and verify whether bounding retries restores throughput. Reconcile ambiguous writes before resubmission. Keep the cost finding provisional until metering arrives.

## 80.100 Incident review template

| Section | Record |
| --- | --- |
| Summary | Incident ID, severity, environment, service owner and affected workflow |
| Impact | UTC interval, affected customers, data exposure or integrity risk |
| Timeline | Last success, first failure, detection, declaration, mitigation, recovery, validation and closure |
| Evidence | Restricted references to traces, query IDs, grant history, manifests and changes |
| Diagnosis | Confirmed findings, confidence, contributing factors and open questions |
| Response | Intervention, approver, rollback path, decision criteria and outcome |
| Validation | Customer workflow, data reconciliation, performance, access and observation window |
| Follow-up | Detection gaps, prevention, owner, deadline and acceptance test |

## 80.101 Incident Handoff

- Current severity
- Customer impact
- Current state
- Timeline
- Evidence
- What has been ruled out
- Current hypothesis
- Mitigations applied
- Temporary changes
- Risks
- Next actions
- Owners

## 80.102 Temporary Change Tracking

Track changes that need follow-up after mitigation.

- Warehouse resized
- ETL paused
- Auto-suspend changed
- Multi-cluster changed
- Role granted
- Network rule modified
- Pipe refreshed
- Application retry reduced

Every temporary change requires an owner, before/after configuration, approval, expiry and disposition. Track dependencies and verify restoration or explicit adoption of the new configuration; remove only privileges introduced for the incident.

## 80.103 Post-Incident Cleanup

- Temporary warehouse size reverted if appropriate
- Temporary access removed
- Paused jobs restored
- Retry settings normalized
- Emergency network changes reverted
- IaC reconciled
- Monitoring updated
- Runbook updated

## 80.104 Common mistakes

Avoid attributing an outage to the most recent deployment without checking its scope. A working administrator session can mask missing application access. A successful load can conceal an incomplete batch. A falling error count can reflect lost traffic. Check the relevant control before declaring recovery.

## 80.105 SRE/DBRE Incident Checklist

-   [ ] Incident declared
-   [ ] Severity assigned
-   [ ] Incident owner assigned
-   [ ] Timeline started
-   [ ] Customer impact captured
-   [ ] Environment verified
-   [ ] Account/region verified
-   [ ] External service health checked
-   [ ] Blast radius established
-   [ ] Last known good identified
-   [ ] First known bad identified
-   [ ] Recent changes reviewed
-   [ ] Query IDs captured
-   [ ] Query history reviewed
-   [ ] Failed queries reviewed
-   [ ] Query timing broken down
-   [ ] Warehouse state reviewed
-   [ ] Queueing reviewed
-   [ ] Transaction blocking reviewed
-   [ ] Concurrent workload reviewed
-   [ ] Ingestion reviewed if applicable
-   [ ] Authentication reviewed if applicable
-   [ ] Authorization reviewed if applicable
-   [ ] Application/network reviewed
-   [ ] Cost reviewed if applicable
-   [ ] Data correctness reviewed
-   [ ] Evidence preserved
-   [ ] Hypothesis established
-   [ ] Minimum mitigation selected
-   [ ] Approval obtained where required
-   [ ] Change applied
-   [ ] Customer recovery validated
-   [ ] Snowflake metrics validated
-   [ ] Data correctness validated
-   [ ] Observation window completed
-   [ ] Temporary changes tracked
-   [ ] Root cause established
-   [ ] Contributing factors documented
-   [ ] Corrective actions assigned
-   [ ] Monitoring updated
-   [ ] Runbook updated
-   [ ] Incident closed

## 80.106 Rehearse the recovery decision

The following synthetic SQL runs without application tables. Each field is 1 for confirmed, 0 for failed or incomplete and NULL for unknown. Use these checks after initial mitigation. Security clearance here means the incident owner has confirmed that no unresolved security issue blocks recovery.

```sql
WITH samples AS (
    SELECT 1 AS case_id, 0 AS service_ok, 1 AS data_ok, 1 AS security_ok,
           0 AS observation_done, 0 AS cleanup_done
    UNION ALL SELECT 2, 1, 0, 1, 0, 0
    UNION ALL SELECT 3, 1, 1, 0, 0, 0
    UNION ALL SELECT 4, 1, NULL, 1, 0, 0
    UNION ALL SELECT 5, 1, 1, 1, 0, 0
    UNION ALL SELECT 6, 1, 1, 1, 1, 0
    UNION ALL SELECT 7, 1, 1, 1, 1, 1
)
SELECT case_id,
       CASE WHEN security_ok = 0 THEN 'SECURITY_ESCALATION'
            WHEN data_ok = 0 THEN 'RECONCILE_DATA'
            WHEN service_ok = 0 THEN 'CONTINUE_MITIGATION'
            WHEN security_ok IS NULL OR data_ok IS NULL OR service_ok IS NULL
                THEN 'VERIFY_EVIDENCE'
            WHEN COALESCE(observation_done, 0) = 0 THEN 'OBSERVE'
            WHEN COALESCE(cleanup_done, 0) = 0 THEN 'REVIEW_TEMPORARY_CHANGES'
            ELSE 'READY_FOR_REVIEW' END AS next_action
FROM samples
ORDER BY case_id;
```

| Case | Expected next action | Reason |
| --- | --- | --- |
| 1 | CONTINUE_MITIGATION | Customer impact continues |
| 2 | RECONCILE_DATA | The service responds but data is incorrect |
| 3 | SECURITY_ESCALATION | Security involvement is required |
| 4 | VERIFY_EVIDENCE | Data correctness is unknown |
| 5 | OBSERVE | The observation window remains open |
| 6 | REVIEW_TEMPORARY_CHANGES | Confirm cleanup or approved disposition |
| 7 | READY_FOR_REVIEW | The incident commander can review closure |

The exercise returns one priority per case. Coordinate simultaneous risks in parallel. Never let a computed label close a production incident or delay security containment.

## 80.107 Quick reference

Start with context in §80.8. Choose §§80.15–25 for SQL or warehouse symptoms, §§80.27–32 for missing data, §§80.33–38 for access failures or §80.45 for metering. Keep cancellation separate from evidence collection. Recheck recovery against §80.57.

## 80.108 Hand off unresolved work

Each open item needs an owner, decision deadline and evidence of completion. Include the next peak or scheduled batch, temporary access expiry, delayed metering review and unresolved hypotheses. Verify the receiving on-call engineer accepts the handoff.

## 80.109 Chapter completion checklist

- [ ] Distinguish impact, detection, mitigation, recovery and closure times.
- [ ] Identify current work separately from historical evidence.
- [ ] Distinguish a waiting query from a blocker and trace the transaction owner.
- [ ] Explain why application recovery can coexist with stale data.
- [ ] Reproduce the seven tabletop decisions and record live drill results separately.

## Official references

- [Snowflake service status](https://status.snowflake.com/)
- [Account Usage query history](https://docs.snowflake.com/en/sql-reference/account-usage/query_history) and [recent query history functions](https://docs.snowflake.com/en/sql-reference/functions/query_history)
- [Transactions and locks](https://docs.snowflake.com/en/sql-reference/transactions), [LOCK_WAIT_HISTORY](https://docs.snowflake.com/en/sql-reference/account-usage/lock_wait_history) and [SYSTEM$CANCEL_QUERY](https://docs.snowflake.com/en/sql-reference/functions/system_cancel_query)
- [COPY_HISTORY](https://docs.snowflake.com/en/sql-reference/functions/copy_history), [SYSTEM$PIPE_STATUS](https://docs.snowflake.com/en/sql-reference/functions/system_pipe_status), [login history](https://docs.snowflake.com/en/sql-reference/functions/login_history)
- [Metering history](https://docs.snowflake.com/en/sql-reference/account-usage/metering_history) and [compute cost](https://docs.snowflake.com/en/user-guide/cost-exploring-compute)
- [Current locks](https://docs.snowflake.com/en/sql-reference/sql/show-locks)
- [Current transactions](https://docs.snowflake.com/en/sql-reference/sql/show-transactions)
- [Grant visibility](https://docs.snowflake.com/en/sql-reference/sql/show-grants)
- [Account login history](https://docs.snowflake.com/en/sql-reference/account-usage/login_history)
- [Recent warehouse load](https://docs.snowflake.com/en/sql-reference/functions/warehouse_load_history)
- [Warehouse inventory](https://docs.snowflake.com/en/sql-reference/sql/show-warehouses)
- [Task history](https://docs.snowflake.com/en/sql-reference/functions/task_history)
- [Timestamp differences](https://docs.snowflake.com/en/sql-reference/functions/datediff)
- [Daily billed credits](https://docs.snowflake.com/en/sql-reference/account-usage/metering_daily_history)
- [Resource monitor inventory](https://docs.snowflake.com/en/sql-reference/sql/show-resource-monitors)

[Previous — Authentication and permissions](79-snowflake-authentication-permission-troubleshooting.md) · [Next — Locks and transactions](81-snowflake-locks-transactions-concurrency.md)
