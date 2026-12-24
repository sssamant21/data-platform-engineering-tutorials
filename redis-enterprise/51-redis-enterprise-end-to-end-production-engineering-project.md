# Chapter 51 — Redis Enterprise End-to-End Production Engineering Project

[← Previous · 50](50-redis-enterprise-sre-runbooks-day2-production-operations-handbook.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 52 →](52-redis-enterprise-data-migration-import-export-cutover-engineering.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 9 — Integrated Project\
**Level:** Advanced to Production Capstone\
**Audience:** SREs, DBREs, Platform Engineers, Redis Administrators, Developers, Application Owners

------------------------------------------------------------------------

# 1. Objective

Design and evaluate a fictional Profile API using synthetic records. PostgreSQL owns profile data and a durable change outbox. Redis Software serves a profile cache, short-lived session metadata, rate counters and a Redis Stream. An identity provider remains authoritative for session revocation.

Submit the design, measurements, incident record and decision described in sections 24–26. The worked numbers are illustrative assumptions. Replace them with observed values for a live assessment. Leave unexecuted checks pending.

# 2. Project Flow

| Phase | Work product | Decision |
|---|---|---|
| Design, sections 3–14 | Requirements, architecture, workload budgets and recovery paths | Can the design meet the stated objectives? |
| Qualification, sections 15–17 | Isolated lab records, load results and failure evidence | Which requirements passed and which remain open? |
| Rehearsal, sections 18–21 | Staged rollout, incident timeline and recurrence test | When should traffic stop and how will writes be reconciled? |
| Handoff, sections 22–27 | Runbooks, evidence, scorecard and cleanup record | Can another operator safely run the service? |

Use [Chapter 47](./47-redis-enterprise-database-lifecycle-provisioning-configuration-engineering.md) to provision disposable databases. Verify the actual Redis version, supported commands, deployment mode, authorization and target identity before executing examples. The project uses a single region and standard replicated databases. It grants no production change authorization.

# 3. Requirements

Record normal/peak requests, read/write ratio, dataset/growth, value sizes, connection scale, criticality, availability/latency objectives, RPO/RTO, data classification, and regional requirements.

**Sample brief.** Serve 500 requests/s normally and 2,000 requests/s at peak, with 90% reads. Assume one million 2 KiB serialized profiles, 10% monthly growth and synthetic identifiers. Keep data and backups in the approved region. The application owner decides freshness and degraded behavior. The DBRE owns placement and recovery, and the on-call lead owns alerts.

- For the approved workload, at least 99.9% of eligible logical requests must complete correctly within 100 ms over 30 days. Count retries inside the original request. Define expected quota denials separately before testing.
- For node loss, require service recovery within two minutes and full redundancy within 20 minutes. Measure both times from disruption.
- For event recovery, require no missing committed profile changes after outbox replay and verified catch-up within 30 minutes. PostgreSQL availability and outbox retention are explicit dependencies.
- For profile reads, allow up to 60 seconds of staleness. Route reads requiring immediate consistency to the authoritative source.

# 4. Architecture

Document API clients, Profile API, Redis Enterprise, PostgreSQL source of truth, DNS, network, secret store, monitoring, backup destination, owners, and failure behavior.

Keep disposable cache entries separate from data that must survive memory pressure. This example uses four logical services with distinct database endpoints and restricted identities. Verify shared node capacity even when databases are separate.

| Service | State and policy | Failure behavior |
|---|---|---|
| Profile cache | Rebuildable, allkeys-lru, 45–60 second TTL | Bound concurrent database reads and shed excess demand |
| Session metadata | noeviction, maximum 15 minutes or remaining token lifetime, whichever is shorter | Require reauthentication on missing state and check revocation before use |
| Rate limiter | noeviction, one counter per client and window | Reject protected operations if the decision is unavailable |
| Profile events | noeviction, retained stream plus durable outbox | Pause publication on failure, monitor backlog and replay by event ID |

Treat eviction and expiry separately. A noeviction database can reject writes under memory pressure. Explicit TTLs still expire. An endpoint split provides independent policies but does not guarantee infrastructure isolation.

# 5. Key Design

Record exact resource names in a per-run manifest. Use the synthetic run identifier `run01` below only in a new disposable environment. Replace it consistently for a subsequent run. Never embed credentials, tokens or personal data in key names.

```text
tutorial:chapter51:run01:profile:p7
tutorial:chapter51:run01:session:s7
tutorial:chapter51:run01:ratelimit:c7
tutorial:chapter51:run01:stream:profile-events
```

A prefix helps identify a run. Enforce authorization through the appropriate database identity, command permissions and key patterns.

# 6. Cache Engineering

1. Read the cache with a short deadline. Return a valid versioned hit if the request permits cached data.
2. On a miss, coalesce concurrent fills for the same profile. Recheck the cache after acquiring the fill slot. A process-local lock still permits one fill per process, so enforce a separate aggregate source budget.
3. Read the PostgreSQL primary within the remaining request budget. Populate with random expiry between 45 and 60 seconds, reduced by time spent since the source read began. Skip the fill if its freshness budget has expired.
4. Commit a profile update and its outbox row in one PostgreSQL transaction. Publish the event with a stable event ID and profile version. A consumer invalidates the cache after commit. Retry delivery from the outbox if publication fails.
5. Rehearse a delayed fill racing an invalidation. A reader can repopulate an old version after deletion. Retain the original freshness deadline, reject superseded fills where a version fence is available and route strict reads to PostgreSQL. Never extend stale data indefinitely on a cache hit.

For the lab, delay the read of version 7, commit version 8, invalidate, then release the delayed read. Verify immediate authoritative reads see version 8 and that no version 7 cache read succeeds past the original deadline.

# 7. Client Reliability

Record client/version, TLS, service identity, connect/command timeouts, pool size, connection budget, retry/backoff/jitter, reconnect behavior, and pipelining where justified.

For 20 application processes with four independent pools capped at ten connections each, budget 800 connections across the four endpoints. Five extra processes during rollout raise that to 1,000. Add stream workers, blocking reads, monitoring and administration separately. Validate the peak per endpoint and during reconnect.

Give pool acquisition, connect, TLS and command attempts one overall request deadline. Retry only operations whose outcome can safely be repeated. A timed-out increment or publication might already have succeeded.

# 8. Rate Limiting

**Policy.** Allow the first 100 requests in a 60-second interval starting with the first admitted request. Denied requests leave the counter and expiry unchanged. This fixed window permits bursts across a boundary. Choose a rolling algorithm if that would violate the contract.

Save the following as `limit51.lua`. Use a supported Redis client with verified TLS to call EVAL with one key, the exact rate-limit key in section 5, and no extra arguments. Confirm scripting and all invoked commands are permitted. Redis serializes the script on the owning shard. Script errors do not roll back earlier writes.

```lua
if #KEYS ~= 1 or #ARGV ~= 0 then
    return redis.error_reply("expected one key and no arguments")
end
local key = KEYS[1]
local ttl = redis.call("PTTL", key)
if ttl == -2 then
    redis.call("SET", key, "1", "PX", 60000)
    return {1, 1, 60000}
end
if ttl < 0 or ttl > 60000 then
    return redis.error_reply("invalid window expiry")
end
local raw = redis.call("GET", key)
if not raw or not string.match(raw, "^[1-9][0-9]*$") or #raw > 3 then
    return redis.error_reply("invalid counter")
end
local count = tonumber(raw)
if count > 100 then
    return redis.error_reply("counter outside policy")
end
if count == 100 then
    return {0, count, ttl}
end
return {1, redis.call("INCR", key), ttl}
```

The reply contains the admission flag, count and remaining milliseconds. Use a dedicated key writer. On a script error or ambiguous timeout, fail closed for the protected operation and record a dependency error separately from quota denial. Do not retry the same decision blindly.

Start 120 distinct attempts against a fresh key within one window. With no errors or failover, expect 100 admissions and 20 denials. Check that later calls do not reset the TTL and that a new window starts at one after expiry. Test failover separately. A promoted replica can lack recent increments, so this design alone cannot guarantee a strict global quota through failures.

# 9. Redis Streams

Use a disposable stream on the events endpoint. Enter the commands individually in an authenticated, TLS-verified Redis console. The examples use a Redis 7 or later compatible database with XAUTOCLAIM support. Stop if the stream or group already belongs to another run.

```redis
XGROUP CREATE tutorial:chapter51:run01:stream:profile-events profiles 0-0 MKSTREAM
XADD tutorial:chapter51:run01:stream:profile-events * event_id e7 profile p7 version 8
XREADGROUP GROUP profiles worker-a COUNT 1 STREAMS tutorial:chapter51:run01:stream:profile-events >
XPENDING tutorial:chapter51:run01:stream:profile-events profiles
```

Starting at 0-0 includes existing entries. The greater-than sign requests entries never delivered to this group. Record the generated stream entry ID separately from business event ID e7. Expect one pending entry. Simulate worker A stopping after its durable effect commits but before acknowledgement.

After more than 60 seconds of idle time, run the next command. In service, choose an idle threshold above legitimate processing time and account for slow workers that may still finish.

```redis
XAUTOCLAIM tutorial:chapter51:run01:stream:profile-events profiles worker-b 60000 0-0 COUNT 10
```

Inspect the next cursor, claimed records and deleted IDs. Continue with the returned cursor until 0-0 for a complete pass. Revisit later for entries that were too young. A missing payload requires investigation and possible replay from the outbox.

Worker B checks e7 against a durable record of completed effects. For a SQL effect, commit the event ID under a unique constraint and the effect in one transaction. For cache invalidation, repeat the safe invalidation if its outcome is uncertain. After success, call XACK with the actual stream entry ID returned by Redis. Expect one acknowledgement and zero pending entries for this one-message exercise. XACK removes pending tracking and leaves the stream entry intact.

Limit delivery attempts. Before acknowledging a poison message, durably record its event ID, original entry ID, sanitized failure reason and replay owner in a dead-letter store. Deduplicate that record on retries. Monitor both pending entries and undelivered group lag. Before trimming, verify the oldest required position for every group, the recovery window and retained outbox coverage. A length cap alone can discard data still needed by a consumer.

# 10. Persistence and HA

Classify which state is rebuildable and which requires durability. Validate replication, failure-domain placement, promotion capacity, client reconnect, and persistence behavior.

For this example, enable replication across verified failure domains. Rebuild the cache from PostgreSQL and require reauthentication for lost session metadata. Document the risk of counter loss with the security owner. For events, evaluate AOF with a supported synchronization policy and retain the outbox long enough to replay after a complete Redis loss. Verify actual data gaps and possible duplicates after promotion. Redis replication and persistence alone do not guarantee the event objective.

# 11. Backup and Restore

Where backup is required, define frequency, retention, destination, encryption, ownership, and complete an isolated restore with measured RPO/RTO evidence.

Use a complete backup set from the events database. Redis Software import erases existing destination data. Independently verify an empty isolated target, disable external consumers and validate stream entries, group state and replay coverage after restore. Compare unique committed outbox events against durable completed effects. Do not infer zero loss from matching counts alone. Record the recovery point objective (RPO) and recovery time objective (RTO) per service, with separate evidence for the PostgreSQL dependency.

# 12. Security

Validate service identity, least privilege, TLS trust/hostname, secret storage/rotation, network controls, and negative access tests.

Give the cache client no access to sessions or streams. Separate event publication, group administration and processing permissions. Confirm an authorized read succeeds and a harmless read outside the allowed key prefix is denied. Test the wrong hostname and an untrusted CA with a disposable client. Never relax certificate checks or include secrets in evidence.

# 13. Observability

Build a dashboard with aligned UTC windows. Track successful latency alongside logical request counts, errors and timeouts. Add retry attempts, pool wait, cache hit ratio, source concurrency, Redis CPU and memory per shard, connections, evictions, replication, persistence and underlying storage. Include stream lag, pending count, oldest pending age, dead letters and outbox age.

Route a synthetic alert to the test receiver. Verify delivery, acknowledgement, runbook access and resolution. Treat missing telemetry as unknown and hold any dependent traffic increase.

# 14. Capacity

Use the Chapter 41 model. Measure normal and peak load, memory, CPU saturation knee, network, connections, hottest shard, growth, N-1, and recovery capacity.

**Check the arithmetic before running load.**

- Peak demand is 1,800 reads and 200 writes per second. With one source fetch per miss, a 95% hit rate sends 90 reads/s to PostgreSQL. At 80% it sends 360 reads/s. If the origin budget is 250 reads/s, the latter exceeds it by 110 reads/s. A cold start could demand 1,800 reads/s. Test coalescing, bounded concurrency and load shedding against that budget.
- One million 2 KiB values occupy about 1.91 GiB of payload. One equal replica brings payload alone to about 3.81 GiB. Add keys, allocator overhead, buffers, growth and recovery margin before selecting limits. Verify the busiest surviving node after one node is lost.
- At one event per write, a 15-minute processing outage creates 180,000 entries. At 500 successful completions/s and 200 continuing arrivals/s, catch-up takes 600 seconds. Total time from interruption is 25 minutes, leaving five minutes for any other nonoverlapping recovery work. If completion rate does not exceed arrival rate, the queue never drains under these assumptions.

# 15. Representative Lab

Use an authenticated, TLS-verified console for each named endpoint. Confirm the run manifest and database UID before switching. Run each block once on a fresh target. Stop if SET NX does not return OK.

**Cache endpoint**

```redis
SET tutorial:chapter51:run01:profile:p7 profile-v7 NX EX 50
GET tutorial:chapter51:run01:profile:p7
PTTL tutorial:chapter51:run01:profile:p7
```

Expect profile-v7 and a positive lifetime of at most 50,000 ms when checked promptly.

**Session endpoint**

```redis
SET tutorial:chapter51:run01:session:s7 synthetic-active NX EX 300
GET tutorial:chapter51:run01:session:s7
PTTL tutorial:chapter51:run01:session:s7
```

Assume more than five minutes remain on the synthetic identity. Expect synthetic-active and at most 300,000 ms remaining. Verify that identity revocation takes effect before expiry. Never use this marker to authorize a real request.

On the other two endpoints, perform the section 8 and 9 exercises. Record decisions, observed TTLs, event IDs and pending counts. Confirm expired markers disappear. A PTTL of −1 indicates missing expiration and −2 indicates an absent key.

# 16. Test Matrix

Complete baseline, warm-cache, cold-cache, TTL-storm, hot-key, large-value, connection-scale, retry, failover-under-load, backup, restore, security-negative, monitoring, and alert-routing tests.

For each run capture the build, topology, duration, offered load, achieved throughput, error denominator, client p99 and limiting resource. Compare warm and cold runs at equal offered load. Hold the ramp if a required measurement is missing. Use an isolated environment with a recovery owner, maximum duration and stop criteria. Stop on unexpected customer impact, loss of visibility or a threatened dependency.

# 17. Fifteen Failure Scenarios

Begin with a tabletop review. Use isolated fault injection only for approved drills. For each row record the detection time, impact, mitigation, recovery, evidence, owner and corrective action. Keep live results pending until exercised.

| Scenario | Signal | Mitigation and recovery check |
|---|---|---|
| 1. Cache-miss storm | Origin reads approach budget | Bound refills and verify source recovery |
| 2. Hot key | One shard saturates | Coalesce reads and compare shard load |
| 3. Memory pressure | Evictions or rejected writes | Reduce lab load and validate required state |
| 4. Connection storm | Dials and pool waits rise | Limit concurrent dials and verify stable pools |
| 5. Redis failover | Promotion and reconnects | Check data gaps, service time and replica rebuild |
| 6. Network failure | Control client works but test client times out | Restore isolated path and verify fresh connections |
| 7. Authentication failure | Test credential rejected | Restore authorized credentials and reconnect |
| 8. Consumer failure | Pending age rises | Reclaim and verify one durable effect |
| 9. Backup failure | Recovery point ages | Escalate exposure and verify complete recovery set |
| 10. Monitoring failure | Stale timestamps | Hold changes and verify independent health signals |
| 11. Source slowdown | Pool wait increases | Bound concurrent reads and validate origin latency |
| 12. Retry amplification | Attempts per operation rise | Enforce retry budget and verify throughput |
| 13. Certificate trust failure | Handshake fails | Verify trust chain and hostname before retry |
| 14. Infrastructure node failure | Worker or VM unavailable | Confirm placement, endpoint health and capacity |
| 15. N−1 capacity loss | Survivors breach a limit | Hold expansion of traffic and retest after remediation |

# 18. Go-Live Gate

Apply the [Chapter 48 review](./48-redis-enterprise-production-readiness-operational-acceptance-go-live-engineering.md) to the exact release. A required FAIL or PENDING blocks acceptance. Require current evidence for ownership, recovery, security, capacity and rollout safety. A passing exercise permits a review. Only the designated change authority can approve a real release.

# 19. Traffic Ramp

Use a controlled ramp such as 10%, 25%, 50%, 75%, 100%. At each stage validate P99, errors, Redis CPU/memory/connections, source traffic, and failure headroom.

For this rehearsal use synthetic traffic. At each stage compare the candidate to a concurrent control where available. Check absolute service limits, the 250 reads/s origin budget, outbox age and correctness. Stop immediately on data corruption or unauthorized access. Hold on missing telemetry. If writes have occurred, identify the authoritative writer and reconcile events before switching back.

# 20. Incident Simulation

Use the [Chapter 49 incident method](./49-redis-enterprise-incident-management-rca-corrective-action-engineering.md). Compare a balanced traffic trace with a skewed trace at the same total load. Assign incident command, technical lead, communications and scribe roles. Preserve sanitized traces and check the order of shard saturation, pool wait and retry increases.

Compare a hot key with alternative hypotheses such as pool starvation or origin slowdown. Pause only the synthetic hot cohort, then verify throughput, correctness, retries and lag. Record unresolved causes explicitly. Assign preventive, detection and mitigation actions with owners and validation deadlines.

# 21. Recurrence Test

Repeat the original incident workload after corrective actions and compare before/after evidence.

# 22. Day-2 Operations

Complete daily health review, weekly operational review, monthly capacity forecast, and periodic restore/failover/access/certificate/runbook exercises according to service criticality.

Use [Chapter 50](./50-redis-enterprise-sre-runbooks-day2-production-operations-handbook.md) for review templates. Include open risks, expiration dates, upcoming changes, duty ownership and explicit handoff acceptance.

# 23. Project Runbooks

Maintain runbooks for high latency, cache-miss storm, Streams backlog, failover, backup/restore, security access failure, capacity risk, and major incident.

Each runbook must identify the trigger, owner, scope, first safe check, mitigation, stop condition, escalation, recovery evidence and rollback path. Ask another responder to rehearse one runbook without verbal guidance. Record and retest any missing step.

# 24. Evidence Package

Deliver architecture, dependency inventory, workload/key/TTL/client design, capacity model, load/N-1/failover/restore/security results, dashboards/alerts, failure tests, go-live gate, incident timeline/RCA/actions, Day-2 checklist, and final scorecard.

Give every result a test ID, UTC window, expected value, actual value, redacted evidence link, reviewer and date. Distinguish calculations, simulations and live observations. Never attach raw session data or credential material.

# 25. Final Scorecard

| Area | Initial result | Required evidence |
|---|---|---|
| Architecture | PENDING | Dependency ownership, endpoints and failure domains |
| Application | PENDING | Cache race, session revocation, quota and event replay |
| Client | PENDING | Deadlines, pools and reconnect behavior |
| Capacity | PENDING | Peak, cold cache, growth and N−1 |
| HA | PENDING | Promotion, service and redundancy timings |
| Recovery | PENDING | Isolated restore, replay and data reconciliation |
| Security | PENDING | Permissions, TLS and negative tests |
| Observability | PENDING | Dashboard freshness and alert receipt |
| Operations | PENDING | Runbook drills, incident actions and handoff |
| Launch | PENDING | Ramp, rollback and hypercare evidence |

Replace each PENDING with the reviewed result and reference the evidence. Record any approved exclusion with its rationale. A simulation cannot establish a required live result.

# 26. Final Acceptance Checklist

- [ ] Requirements and owners documented.
- [ ] Architecture/dependencies documented.
- [ ] Key/TTL/invalidation strategy validated.
- [ ] Stampede/source protection validated.
- [ ] Client connection/retry budget validated.
- [ ] Rate limiter and Streams tested.
- [ ] Persistence/HA decisions documented.
- [ ] Failover under load passed.
- [ ] Backup/restore passed where required.
- [ ] Security negative tests passed.
- [ ] Observability/alert routing passed.
- [ ] Peak/N-1/recovery capacity passed.
- [ ] Fifteen failure scenarios completed.
- [ ] Go-live/rollback/hypercare completed.
- [ ] Incident/RCA/recurrence test completed.
- [ ] Day-2 reviews completed.
- [ ] Eight runbooks reviewed.
- [ ] Final scorecard PASS.

# 27. Cleanup

Stop test traffic and producers. Resolve pending work and preserve approved evidence before retiring consumers. Let short-lived markers expire. For the stream, verify all groups and replay dependencies, then retire the disposable database through Chapter 47 or remove only the exact manifest-owned resource under the approved process. A matching prefix alone cannot establish ownership.

Restore test network changes and alert routes. Retire dedicated identities, dashboards and isolated restore targets. Verify neighboring services and retain the cleanup record.

# 28. Key Takeaways

The capstone is accepted only when design, application behavior, capacity, failure handling, recovery, security, observability, incident response, and Day-2 operations are all supported by evidence.

# 29. References

Validate all product-specific commands, capabilities, support boundaries, and architecture choices against the exact deployed Redis Enterprise version and official Redis documentation.

- [EVAL](https://redis.io/docs/latest/commands/eval/)
- [INCR](https://redis.io/docs/latest/commands/incr/)
- [PTTL](https://redis.io/docs/latest/commands/pttl/)
- [XADD](https://redis.io/docs/latest/commands/xadd/)
- [XREADGROUP](https://redis.io/docs/latest/commands/xreadgroup/)
- [XACK](https://redis.io/docs/latest/commands/xack/)
- [XAUTOCLAIM](https://redis.io/docs/latest/commands/xautoclaim/)
- [XTRIM](https://redis.io/docs/latest/commands/xtrim/)
- [XPENDING](https://redis.io/docs/latest/commands/xpending/)
- [XGROUP CREATE](https://redis.io/docs/latest/commands/xgroup-create/)
- [SET](https://redis.io/docs/latest/commands/set/)
- [Redis Software replication](https://redis.io/docs/latest/operate/rs/databases/durability-ha/replication/)
- [Import and destination data loss](https://redis.io/docs/latest/operate/rs/databases/import-export/import-data/)
- [Eviction policies](https://redis.io/docs/latest/operate/rs/databases/memory-performance/eviction-policy/)
- [Redis Lua API](https://redis.io/docs/latest/develop/programmability/lua-api/)

# Next Chapter

[Chapter 52 — Redis Enterprise Data Migration, Import/Export & Cutover Engineering](./52-redis-enterprise-data-migration-import-export-cutover-engineering.md)
