# Chapter 029 — CPU, Memory, I/O and Wait Event Diagnosis

**Audience:** DBRE and SRE. **Baseline:** PostgreSQL 18 on Linux; adapt host evidence to the deployment platform. **Outcome:** form a resource hypothesis from a shared measurement window, test it with bounded evidence, and choose an operational response.

## 1. Diagnose the service symptom first

Start with request latency, error rate, throughput and affected workload from Chapter 021. Define the incident window and compare with a similar healthy interval. Separate connection admission, execution, commit and result delivery where application traces allow it.

Reuse [Chapter 026](026-performance-triage-and-evidence-collection.md) for general incident evidence, [Chapter 027](027-explain-and-explain-analyze-safely.md) for safe execution plans and [Chapter 028](028-planner-estimates-statistics-and-extended-statistics.md) for estimate problems. This chapter correlates resource evidence; it does not prescribe a universal tuning percentage.

## 2. Build a common measurement window

Collect UTC timestamps, database/version identity, role, reset epochs, host identity, CPU allocation and workload phase. Take two cumulative snapshots plus repeated activity observations between them. Keep each observer transaction short; a long transaction can preserve cached activity/statistics. Publication of cumulative counters can lag an active query; a backend generally flushes pending local statistics before going idle, subject to the minimum reporting interval, and when it exits. With stats_fetch_consistency=snapshot, record pg_stat_get_snapshot_timestamp() after the first cumulative access. It is a statistics snapshot clock, not an atomic freeze of lock, activity and host data.

Do not subtract counters across a reset, restart, missing row, unknown reset epoch, decreasing counter or changed identity. Check every intermediate observed sample; no sampling scheme proves that an unobserved reset did not happen. Compute cumulative rates from the statistics snapshot timestamps, not the number of loop iterations. Cross-correlate separate activity/host timestamps and check clock alignment. Treat NULL fields and disabled timing as unavailable. A fresh observer session's settings describe that observer, not necessarily every workload backend's settings.

Keep the snapshot and activity output private. Application names, PIDs and backend timestamps can expose operational information even when query text is omitted. The supplied collector omits statement text, client addresses, user names, database names for unrelated sessions and object definitions.

## 3. Read state and wait events together

| Observation | Interpretation | Evidence needed next |
|---|---|---|
| active, no reported wait | Executing or between instrumented waits | Per-process CPU and scheduler evidence; this alone does not prove CPU saturation |
| active, Lock | Waiting for a heavyweight lock | Blocking PID/identity and transaction scope; Chapter 018 |
| active, LWLock | Waiting on an internal shared-memory lock | Exact event, concurrency and subsystem; ordinary blocking chains may be empty |
| IO | An instrumented I/O operation is pending | Event, bytes/operations, device latency and throughput |
| Client / ClientRead | Waiting for client input | State matters: idle can be normal, idle-in-transaction can retain locks/snapshots |
| Client / ClientWrite | Waiting to send data to the client | Result size, driver consumption, network and downstream backpressure |
| IPC | Interaction with another PostgreSQL process | Parallel/replication context and the exact event |
| Timeout / PgSleep | Deliberate timed delay | Do not classify sleep as CPU or storage distress |
| Activity | Background process awaiting work | Usually normal; relate to its backend type |
| BufferPin | Buffer access blocked by a pin | Cursor/transaction behavior; not simply a SQL row-lock problem |

An active query age is defined only when state=active; query_start in a non-active backend describes its last query, not a currently running request. Use state_change for state age and xact_start for transaction age. NULL due to access restrictions or absent fields is unknown, not idle. One sample is a point observation. Repeated one-second samples estimate occupancy at that cadence, not exact time spent waiting. Short waits can be missed. State and wait fields are sampled with possible transient inconsistencies. Retain backend_start with PID to protect against PID reuse; leader_pid connects parallel workers to their leader.

## 4. CPU: utilization, demand and entitlement

A PostgreSQL query generally runs in a backend process, with optional parallel workers. One serial backend can use one CPU heavily while the host average remains low. Examine the workload PID and workers in the server's PID namespace.

Correlate backend CPU with host user/system utilization, runnable queue, effective CPU allocation and application concurrency. On virtual machines inspect steal time. In containers inspect cgroup CPU quota and throttling deltas; a quiet host can contain a throttled database container. Load average also includes uninterruptible tasks and is not equivalent to CPU utilization.

A resource hypothesis should distinguish expensive SQL from excessive concurrency, quota constraints or work done by maintenance. Confirm the plan and query statistics before adding CPUs. Response choices include reducing admitted concurrency, fixing query work, rescheduling competing maintenance or changing allocation after capacity review. Never disable maintenance blindly.

For cgroup v2, correlate cpu.max (quota/period, or max for no local quota) with deltas of cpu.stat, including nr_throttled and throttled_usec, plus cpuset.cpus.effective where available. Ancestor quotas may further constrain the effective entitlement. Throttle time is not a per-query latency measurement. Locate the actual database cgroup from its server-side /proc/PID/cgroup and mount namespace; reading the observer shell's cgroup can describe the wrong service.

## 5. Memory: budget concurrent operations, not connections alone

Account for shared buffers, process-private memory, active operations, maintenance, OS cache and deployment overhead. work_mem is an operation budget: several sorts/hashes can coexist in one query and many sessions can execute them concurrently. Parallel execution and hash_mem_multiplier further affect the envelope. It is not a guaranteed per-connection allocation or a total query cap.

Use a safely executed EXPLAIN ANALYZE with BUFFERS to identify actual sort methods, reported memory/disk use, hash batches and temporary blocks. Plain estimated EXPLAIN does not show runtime spill evidence. PostgreSQL 18 EXPLAIN MEMORY describes planner memory, not total execution memory. pg_backend_memory_contexts describes the inspecting backend; it cannot establish the entire cluster's memory consumption.

At the host, consider MemAvailable, swap-in/out rates, memory pressure and OOM evidence. Within a cgroup, the host MemAvailable value may not describe the container budget. Low free memory alone can reflect useful cache. Summing backend RSS can double-count shared mappings; use appropriate PSS/shared-private accounting if needed. For cgroup v2 inspect memory.current, memory.max and memory.events deltas; counters require an interval and an allocation context.

Memory pressure and a query spill are different findings. A spill can happen because one operation's budget is low even when the host has headroom. Increasing work_mem globally to remove it can make concurrency unsafe. Prefer a tested session/local change for the relevant workload and validate the aggregate envelope.

## 6. I/O: separate PostgreSQL operations from storage requests

| Source | Scope | Limitation |
|---|---|---|
| pg_stat_database | Per-database counters for the selected row, temp bytes/files and timing | Does not identify the responsible query |
| pg_stat_io | Cluster-wide backend type/object/context counters | Not a per-database or per-query device trace |
| EXPLAIN BUFFERS | Statement/node buffer activity and temporary blocks | Shared read does not prove physical device access; OS cache may serve it |
| pg_stat_checkpointer / pg_stat_wal | Checkpoint and WAL activity | Keep reset/window boundaries; concurrent subsystems contribute |
| Linux device metrics / cloud volume telemetry | Latency, queues, throughput, IOPS and allocation | Map the correct mount/device/volume and include platform throttling |

PostgreSQL 18 pg_stat_io has read_bytes, write_bytes and extend_bytes (byte totals), and includes WAL object rows. WAL write/fsync operations and timing now belong in pg_stat_io, while pg_stat_wal tracks WAL generation and full-buffer occurrences. pg_stat_checkpointer distinguishes timed/requested checkpoints (which include skipped checkpoints) from num_done (completed checkpoints). Use the schema for the pinned version; older scripts relying on op_bytes need review. Use backend_type, object and context as the row identity, and stats_reset as the separate epoch guard. When timing policies are mixed or unknown, avoid reporting a time-per-operation mean even when the count delta is valid. Unsupported combinations can have NULLs or no row.

Its temp relation rows describe temporary relations, not all executor sort/hash work files. temp_file_limit bounds total executor temporary-file space in one PostgreSQL process at any instant; it excludes explicit temporary tables and is not a cumulative byte limit. Use database temp_bytes/temp_files, EXPLAIN temporary blocks and controlled temporary-file logging when investigating spills. PostgreSQL statistics cannot determine whether a read went to media or was satisfied by the operating-system cache.

For matching rows and a valid interval, byte rate is delta(read_bytes)/elapsed_seconds; operation rate is delta(reads)/elapsed_seconds. Mean instrumented read time is delta(read_time)/delta(reads) in milliseconds only when timing was enabled throughout and reads increased. This is an average instrumented PostgreSQL operation duration, not a device percentile. A PostgreSQL read operation may span several blocks; byte and operation rates are distinct. track_io_timing and track_wal_io_timing are separate controls; a zero time with collection disabled is not zero latency. Benchmark overhead before changing timing policy.

Map PGDATA, WAL, tablespaces and temporary storage separately when applicable. Compare device latency, queue growth and achieved throughput/IOPS to the volume's actual limits. A busy-device percentage alone does not prove saturation for every storage topology. CPU iowait is not a per-query wait-duration metric.

## 7. Linux commands and interpretation

Run these on the database host/namespace with an authorized account; optional tools may be absent. They collect evidence and do not change the host.

~~~bash
date -u +%FT%TZ
vmstat 1 6
iostat -x -y 1 5
pidstat -u -r -d -p 12345 1 5
free -m
df -h
df -i
for resource in cpu memory io; do
    path="/proc/pressure/$resource"
    if ! cat "$path" 2>/dev/null; then
        printf 'PSI unavailable for %s\n' "$resource" >&2
    fi
done
~~~

Replace 12345 only with a current PostgreSQL PID verified against backend_start and the host namespace. In the first vmstat report, rates normally reflect averages since boot, while process and memory fields describe the current state. Subsequent rates cover the sample interval. These commands run sequentially. Record separate start and end times or use concurrent collectors when comparing the same incident interval. Missing PSI files mean pressure is unknown. iostat -y omits the first since-boot report. Filesystem fullness/inode exhaustion is a capacity finding; it does not measure latency.

Pressure Stall Information reports time tasks are stalled for CPU, memory or I/O. The some line describes at least one task stalled; full describes all non-idle tasks simultaneously stalled (system-level CPU full is undefined and reported as zero for compatibility). Averages cover 10/60/300-second windows; total is cumulative microseconds. Compare totals only within the same scope and valid time interval. Correlate its window with service behavior and allocation. The supplied lab intentionally avoids generating host memory exhaustion or storage saturation. On managed PostgreSQL, use provider metrics for OS/cgroup evidence unavailable to SQL and record the visibility gap.

## 8. Response matrix

| Combined evidence | Working hypothesis | Controlled next action |
|---|---|---|
| Backend CPU high, runnable pressure, no dominant reported wait | CPU demand or CPU entitlement constraint | Inspect plan/concurrency/quota; test reduced admission or query change |
| Lock samples, blockers, low CPU | Concurrency blocking | Diagnose oldest relevant transaction; scoped Chapter 020 response |
| External sort/hash batches, temp growth, host memory healthy | Operation spilling | Test local budget/query change; validate concurrent memory headroom |
| Memory pressure/swap/OOM evidence with many active operations | Aggregate memory pressure | Reduce concurrency; review per-operation and maintenance budgets |
| IO waits plus growing device latency/queues and volume-limit telemetry | Storage bottleneck | Identify reads/WAL/checkpoints/spills; reduce source work or revise volume allocation |
| ClientWrite plus slow consumer | Delivery backpressure | Examine result size, application reader, network and downstream |
| No clear correlation or missing permissions/metrics | Incomplete evidence | State uncertainty, improve coverage and repeat a bounded window |

Several causes can coexist. Choose an action that addresses observed pressure, define the expected metric change and rollback, and compare the same workload after recovery. Do not terminate sessions, reset counters, drop caches, disable fsync or change global memory settings as a diagnostic shortcut.

## 9. Lab and operational acceptance

Run the [hands-on lab](../labs/029-cpu-memory-io-and-wait-event-diagnosis-lab.md). It observes intentional sleep, CPU work, a controlled lock wait, and a low/high local-memory sort. It collects a guarded baseline sample before dispatch, eight intermediate observations, and a final sample after known workload clients exit. The controller validates source identity, versioned snapshot structure, observed counter epochs and monotonic counts; unavailable metrics remain unknown. Host evidence is optional and has independently recorded bounds, not a verified PostgreSQL cgroup measurement. The completed collection receipt does not establish a bottleneck. A short CPU query or lock wait can still be missed by periodic sampling.

Acceptance requires a phase-by-phase diagnosis, correlated timestamps, valid reset boundaries, explicit missing observations, resource-budget reasoning, successful cleanup and an actionable response with rollback. [Partial PostgreSQL 18.7 test results and remaining checks](../REVIEW-021-030.md)

## References

- [PostgreSQL 18 monitoring](https://www.postgresql.org/docs/18/monitoring.html)
- [Cumulative statistics and wait events](https://www.postgresql.org/docs/18/monitoring-stats.html)
- [Resource consumption settings](https://www.postgresql.org/docs/18/runtime-config-resource.html)
- [EXPLAIN interpretation](https://www.postgresql.org/docs/18/using-explain.html)
- [Kernel cgroup v2](https://www.kernel.org/doc/html/latest/admin-guide/cgroup-v2.html)
- [Kernel pressure stall information](https://www.kernel.org/doc/html/latest/accounting/psi.html)
- [vmstat manual](https://manpages.debian.org/trixie/procps/vmstat.8.en.html)
- [iostat manual](https://manpages.debian.org/trixie/sysstat/iostat.1.en.html)
- [pidstat manual](https://manpages.debian.org/trixie/sysstat/pidstat.1.en.html)
- [free manual](https://manpages.debian.org/trixie/procps/free.1.en.html)
- [sysstat upstream](https://github.com/sysstat/sysstat)

- [PostgreSQL 18 EXPLAIN options](https://www.postgresql.org/docs/18/sql-explain.html)

### Additional primary sources

- [PostgreSQL 18 · pg_backend_memory_contexts](https://www.postgresql.org/docs/18/view-pg-backend-memory-contexts.html)

[Previous · 028](028-planner-estimates-statistics-and-extended-statistics.md) · [Course index](../README.md) · [Lab 029](../labs/029-cpu-memory-io-and-wait-event-diagnosis-lab.md) · [Next · 030 — Production Slowness Investigation Project](030-production-slowness-investigation-project.md)
