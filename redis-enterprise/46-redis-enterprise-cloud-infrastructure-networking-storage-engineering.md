# Chapter 46 — Redis Enterprise Cloud Infrastructure, Networking & Storage Engineering

[← Previous · 45](45-redis-enterprise-kubernetes-operations-scheduling-platform-engineering.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 47 →](47-redis-enterprise-database-lifecycle-provisioning-configuration-engineering.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 7 — Platform, Cloud & Database Service Operations\
**Level:** Advanced → Production Cloud Infrastructure Engineering\
**Audience:** SREs, DBREs, Platform Engineers, Cloud Engineers, Redis
Administrators\
**Lab type:** Infrastructure inventory, compute sizing, failure-domain
analysis, network latency/throughput testing, DNS and load-balancer
validation, private connectivity, firewall validation, storage
IOPS/throughput/latency analysis, capacity modeling, maintenance
planning, controlled failure injection, troubleshooting, runbooks, and
production acceptance

------------------------------------------------------------------------

# 1. Objective

Redis is an in-memory datastore, but production Redis performance and
availability still depend heavily on infrastructure.

This chapter focuses on self-managed Redis Software on cloud VMs. For Redis Cloud, use the managed service’s documented controls and provider evidence. For Kubernetes, also apply Chapter 45.

A client typically resolves the endpoint when opening a connection. TCP and TLS setup precede authenticated requests. A reused connection can carry many commands through a proxy to the responsible shard. Replication, persistence and backups compete for resources, with their impact on acknowledgement time depending on the configured policy.

A Redis incident may therefore originate outside Redis.

By the end, you should be able to:

-   inventory Redis cloud infrastructure;
-   choose appropriate compute characteristics;
-   plan CPU and memory headroom;
-   design failure-domain placement;
-   understand network latency and throughput;
-   validate private connectivity;
-   troubleshoot DNS and load-balancer behavior;
-   validate firewall/security-group rules;
-   understand storage IOPS, throughput, and latency;
-   model persistence and recovery storage demand;
-   identify cloud infrastructure bottlenecks;
-   plan cloud maintenance safely;
-   perform controlled failure testing;
-   build infrastructure runbooks;
-   validate production readiness.

------------------------------------------------------------------------

# 2. Core Production Principle

Do not assume:

```text
Redis is in memory
therefore infrastructure storage/network does not matter
```

Production Redis depends on:

```text
CPU
memory
network
storage
DNS
failure domains
cloud control plane
```

------------------------------------------------------------------------

# Part 1 --- Infrastructure Inventory

## 3. Record

Maintain:

```text
cloud provider
region
availability zones
instance/VM type
vCPU
RAM
network bandwidth
disk type
disk capacity
disk IOPS
disk throughput
Redis version
Redis topology
backup destination
DNS
load balancer/proxy
security controls
```

------------------------------------------------------------------------

# Part 2 --- Compute Selection

## 4. Evaluate

Redis infrastructure sizing should consider:

```text
dataset
ops/sec
command mix
connections
network bytes/sec
replication
persistence
backup
failover
recovery
growth
```

------------------------------------------------------------------------

# Part 3 --- CPU

## 5. Capacity

CPU demand can come from:

```text
command processing
TLS
network processing
serialization effects
replication
persistence
background operations
cluster management
```

Do not size from average CPU alone.

------------------------------------------------------------------------

# Part 4 --- CPU Headroom

## 6. Production

Capacity planning should include enough headroom for:

```text
traffic spikes
failover
recovery
background work
maintenance
```

------------------------------------------------------------------------

# Part 5 --- CPU Saturation

## 7. Symptoms

Possible signals:

```text
higher P99 latency
queueing
lower throughput efficiency
replication delay
background task slowdown
```

Correlate Redis metrics with host/VM CPU.

Compare the busiest shard and proxy with the VM average. One saturated execution thread can coexist with low utilization across many vCPUs. Break down traffic by command and payload size before proposing a larger VM.

------------------------------------------------------------------------

# Part 6 --- CPU Steal / Host Contention

## 8. Virtualization

Where exposed by the platform, investigate host contention or steal-like
signals.

A VM can show poor latency even when Redis configuration is unchanged.

------------------------------------------------------------------------

# Part 7 --- Burstable Compute

## 9. Caution

Burst-credit instance families can behave well during low load and
degrade after credits are exhausted.

For sustained Redis production workloads, understand the exact cloud
instance behavior before choosing burstable compute.

------------------------------------------------------------------------

# Part 8 --- Memory

## 10. More Than Dataset

Host memory must account for:

```text
Redis dataset
Redis overhead
replication buffers
client buffers
persistence overhead
fork/COW where applicable
OS
Redis Enterprise services
operational headroom
```

------------------------------------------------------------------------

# Part 9 --- Memory Headroom

## 11. Failure Conditions

Memory planning must survive:

```text
traffic spike
replica recovery
persistence
failover
resharding/rebalance
maintenance
```

------------------------------------------------------------------------

# Part 10 --- Swap

## 12. Latency Risk

Unexpected swapping can produce severe latency.

Follow Redis Enterprise vendor guidance for host/VM memory and swap
configuration.

Monitor actual host behavior.

Inventory primary and replica bytes on each host. Distinguish logical dataset size, allocator and process memory, database limits and actual host consumption. Check what each metric already includes before adding a reserve. For Auto Tiering, budget flash separately and validate the RAM working set under the expected access pattern.

------------------------------------------------------------------------

# Part 11 --- NUMA

## 13. Large Hosts

On large multi-socket systems, NUMA can influence memory locality and
latency.

Use supported Redis Enterprise infrastructure guidance rather than
arbitrary OS tuning.

------------------------------------------------------------------------

# Part 12 --- Instance Generations

## 14. Benchmark

Newer cloud instance generations can differ in:

```text
CPU architecture
clock/per-core performance
network
storage attachment
virtualization
```

Benchmark representative workloads before production migration.

------------------------------------------------------------------------

# Part 13 --- Architecture Compatibility

## 15. CPU Architecture

Before moving between architectures such as x86 and ARM, validate:

```text
Redis Enterprise support
modules
agents
monitoring
backup tooling
automation
```

------------------------------------------------------------------------

# Part 14 --- Failure Domains

## 16. Design

Cloud failure domains include:

```text
VM
rack/hardware domain
availability zone
region
network path
storage service
```

Redis redundancy should not collapse into one failure domain.

------------------------------------------------------------------------

# Part 15 --- Availability Zones

## 17. Placement

Where supported, distribute redundant Redis components across intended
zones.

Verify actual placement rather than assuming the cloud scheduler did it.

Map cloud zone identifiers to Redis rack-zone IDs, check rack-zone awareness at cluster and database level, and inspect each primary, corresponding replica and endpoint. Different VMs can share a zone. For three voting nodes split 2+1 across two zones, losing the larger zone leaves one vote when two are needed for a majority. A 1+1+1 layout retains two votes after one zone loss. Also verify shard availability, routing and spare capacity independently.

------------------------------------------------------------------------

# Part 16 --- Cross-Zone Tradeoff

## 18. Availability vs. Latency

Cross-zone placement can improve failure isolation but may introduce:

```text
additional latency
network cost
bandwidth dependency
```

Measure and design intentionally.

------------------------------------------------------------------------

# Part 17 --- N-1 Capacity

## 19. Requirement

After losing one infrastructure unit/failure domain, remaining capacity
should support:

```text
production traffic
Redis recovery
replication
operational headroom
```

Test the largest required failure domain explicitly. N−1 for one worker may be much smaller than a zone outage. Separate continued service after promotion from the capacity to rebuild full redundancy while the failed domain remains unavailable.

------------------------------------------------------------------------

# Part 18 --- Network Latency

## 20. Redis Sensitivity

Redis operations can be very fast, so network RTT can become a large
portion of end-to-end latency.

Approximate:

```text
client latency
≈
client queueing
+ network RTT
+ Redis processing
+ response transfer
```

For a small request on an established connection, treat RTT as the baseline path delay and count only additional transfer time beyond that baseline. Measure pool wait, retries and connection establishment separately. Compute tail latency from complete request samples. Adding component p99 values does not produce the request p99.

------------------------------------------------------------------------

# Part 19 --- RTT

## 21. Measure

Measure latency between:

```text
application -> Redis
Redis node -> Redis node
region -> region for Active-Active
```

Use cloud-approved tools and representative paths.

------------------------------------------------------------------------

# Part 20 --- Network Throughput

## 22. Capacity

Estimate:

```text
request bytes/sec
+
response bytes/sec
+
replication
+
backup/recovery traffic
+
management overhead
```

Peak demand matters more than average.

Example for a single endpoint handling 50,000 requests/s at 200 request bytes and 2,000 response bytes each. Payload ingress is 10 MB/s (80 Mb/s) and egress is 100 MB/s (800 Mb/s), using decimal units. Add protocol and TLS overhead, retries and concurrent replication or recovery on the interfaces they actually cross. Compare directions separately unless the provider specifies an aggregate cap.

------------------------------------------------------------------------

# Part 21 --- Packet Rate

## 23. Small Requests

High operations/sec with small payloads can become packet-processing
intensive even when bandwidth appears low.

Monitor both:

```text
bytes/sec
packets/sec where available
```

------------------------------------------------------------------------

# Part 22 --- Connection Count

## 24. Infrastructure Effect

Large connection fleets consume:

```text
sockets
memory
network state
load-balancer state
```

Use application connection pooling.

------------------------------------------------------------------------

# Part 23 --- Reconnect Storm

## 25. Failure Recovery

After endpoint or node disruption:

```text
thousands of clients
      |
      v
simultaneous reconnect
      |
      v
network + Redis + TLS pressure
```

Use bounded retry with jitter.

For 80 application replicas with a pool ceiling of 20 connections each to one endpoint, allow up to 1,600 pooled connections before deployment overlap, monitoring and other clients. Cap concurrent dials, bound total retry time and reconcile uncertain writes before replay.

------------------------------------------------------------------------

# Part 24 --- TLS Cost

## 26. Handshakes

Frequent new TLS connections add CPU and network overhead.

Connection reuse reduces repeated handshake cost.

------------------------------------------------------------------------

# Part 25 --- Private Networking

## 27. Prefer

Where architecture permits, use private/internal connectivity for Redis
rather than exposing database endpoints publicly.

------------------------------------------------------------------------

# Part 26 --- Routing

## 28. Document

Record:

```text
VPC/VNet/project network
subnets
route tables
peering/transit
private endpoints
NAT if relevant
```

Know the real traffic path.

------------------------------------------------------------------------

# Part 27 --- Firewall / Security Group

## 29. Least Exposure

Allow only required:

```text
source
destination
port
protocol
```

Avoid broad inbound access.

Maintain a flow matrix with separate rows for clients to the assigned database port, administrators to the management plane, cluster peers, DNS, monitoring and backups. Look up the release-specific port table and actual endpoint records. Do not expose management or inter-node ports to application networks. Verify both directions where stateless filtering applies.

------------------------------------------------------------------------

# Part 28 --- Stateful Network Devices

## 30. Timeouts

Firewalls, NAT, proxies, and load balancers may have idle-connection
timeouts.

These can cause periodic disconnects that look like Redis instability.

------------------------------------------------------------------------

# Part 29 --- DNS

## 31. Dependency

Applications often reach Redis through DNS.

A DNS incident can become a Redis outage even when Redis is healthy.

------------------------------------------------------------------------

# Part 30 --- DNS TTL

## 32. Failover

DNS TTL affects how quickly clients may learn endpoint changes.

But application and OS DNS caching can differ from authoritative TTL
behavior.

Existing TCP sessions do not move when DNS changes. Measure time to detect a broken connection, resolve the name again, establish TLS and complete an authenticated command. Test from the application network using its resolver and client settings.

------------------------------------------------------------------------

# Part 31 --- DNS Troubleshooting

## 33. Check

```text
resolution
returned addresses
TTL
resolver
cache
split-horizon/private DNS
recent DNS change
```

------------------------------------------------------------------------

# Part 32 --- Load Balancers / Proxies

## 34. Understand

If Redis traffic passes through a load balancer/proxy, document:

```text
type
health checks
idle timeout
connection limits
TLS termination
backend selection
```

------------------------------------------------------------------------

# Part 33 --- Health Checks

## 35. Correct Layer

A TCP-open health check may not prove the Redis database is usable.

Use supported health-check architecture appropriate to Redis Enterprise.

For a supported TCP load balancer, align backend membership with the Redis proxy policy and configured database ports. Keep the required TCP health checks and monitor a separate authenticated application probe. Record the certificate name and trust boundary on each TLS leg.

------------------------------------------------------------------------

# Part 34 --- Connection Draining

## 36. Maintenance

Understand how the network layer handles existing connections during:

```text
backend removal
maintenance
failover
```

------------------------------------------------------------------------

# Part 35 --- MTU

## 37. Network Path

MTU mismatch can produce unusual packet loss/fragmentation symptoms.

Consider it when failures are payload-size/path-specific.

------------------------------------------------------------------------

# Part 36 --- Packet Loss

## 38. Effect

Packet loss can increase:

```text
retransmission
latency
timeouts
client retries
```

A small network problem can create application retry amplification.

------------------------------------------------------------------------

# Part 37 --- Storage Still Matters

## 39. Redis Persistence

Storage affects:

```text
RDB
AOF
backup
restore
recovery
logs
system operations
```

------------------------------------------------------------------------

# Part 38 --- Storage Dimensions

## 40. Four Core Signals

Always distinguish:

```text
capacity
IOPS
throughput
latency
```

A disk can have free space and still be too slow.

------------------------------------------------------------------------

# Part 39 --- IOPS

## 41. Definition

IOPS measures operations per second.

Random/small I/O workloads can be IOPS-bound.

------------------------------------------------------------------------

# Part 40 --- Throughput

## 42. Definition

Throughput measures bytes transferred per second.

Large sequential operations may be throughput-bound.

For fixed-size I/O, throughput equals completed IOPS multiplied by bytes per operation at the same measurement layer. At 8,192 IOPS and 16 KiB per operation, the workload needs 128 MiB/s. If the disk permits 200 MiB/s but the VM has only 96 MiB/s available, the path can deliver at most 6,144 such IOPS before other limits. Check request splitting, merging and provider accounting against measured service metrics.

------------------------------------------------------------------------

# Part 41 --- Latency

## 43. Critical

Storage latency affects how quickly persistence/recovery operations
complete.

Monitor read and write latency separately where possible.

------------------------------------------------------------------------

# Part 42 --- Queue Depth

## 44. Saturation

Rising queue depth plus rising latency often indicates storage
saturation.

------------------------------------------------------------------------

# Part 43 --- Provisioned Storage Performance

## 45. Cloud Disks

Cloud disk performance may depend on:

```text
disk type
disk size
provisioned IOPS
provisioned throughput
VM limits
attachment limits
burst credits
```

Validate both disk and VM ceilings.

------------------------------------------------------------------------

# Part 44 --- VM Storage Ceiling

## 46. Important

A high-performance disk cannot exceed the compute instance's supported
storage bandwidth/IOPS limits.

Capacity planning must check both layers.

------------------------------------------------------------------------

# Part 45 --- Disk Burst Credits

## 47. Caution

Some disk classes provide burst performance.

A workload can look healthy until burst capacity is exhausted.

Use sustained-performance requirements for production sizing.

------------------------------------------------------------------------

# Part 46 --- Persistence Spike

## 48. Background Operations

RDB/AOF operations can create temporary:

```text
storage throughput
CPU
memory
```

pressure.

Correlate infrastructure metrics with Redis persistence metrics.

Identify which shards actually persist for this database and whether dual persistence is enabled. Measure snapshot or AOF rewrite overlap with replication and network-attached storage. Persistence supports restart recovery. An independent retained backup and a tested restore are still needed for historical recovery.

------------------------------------------------------------------------

# Part 47 --- AOF

## 49. Storage Sensitivity

AOF durability behavior can be sensitive to storage latency.

Use supported Redis Enterprise persistence configuration and monitor
fsync-related behavior where exposed.

------------------------------------------------------------------------

# Part 48 --- Snapshot / RDB

## 50. Storage Demand

Snapshot activity can produce significant sequential write activity and
memory/COW effects.

Size infrastructure for peak persistence windows.

------------------------------------------------------------------------

# Part 49 --- Backup

## 51. Network + Storage

Backup demand may include:

```text
local read
network egress
object-storage throughput
encryption
```

Do not schedule all heavy infrastructure work simultaneously.

------------------------------------------------------------------------

# Part 50 --- Restore

## 52. RTO

Restore time can be constrained by:

```text
backup retrieval
network
storage throughput
CPU
Redis recovery
validation
```

Measure real restore time.

A 300 GiB backup read at a sustained 150 MiB/s takes at least 2,048 seconds (34 min 8 s) to transfer. This alone misses a 30-minute service recovery target if the entire transfer is required after disruption. Measure the end-to-end interval through client validation, counting overlapping work only once.

------------------------------------------------------------------------

# Part 51 --- Full Synchronization

## 53. Recovery Traffic

Replica full synchronization can create substantial:

```text
network
CPU
storage
memory
```

pressure.

Plan recovery capacity, not only steady-state capacity.

------------------------------------------------------------------------

# Part 52 --- Combined Failure Pressure

## 54. Example

```text
node failure
   |
failover
   |
client reconnect
   |
replica rebuild
   |
network + CPU + storage spike
```

This is why independent resource headroom matters.

------------------------------------------------------------------------

# Part 53 --- Disk Capacity

## 55. Headroom

Reserve capacity for:

```text
persistent data
temporary files
backup staging if applicable
rewrite/snapshot behavior
logs
recovery
growth
```

------------------------------------------------------------------------

# Part 54 --- Disk Full

## 56. High Risk

Disk-full conditions can disrupt persistence, logs, backup, and platform
services.

Alert before critical utilization.

Calculate time to the reserved free-space boundary from recent net growth. For 120 GiB free, a 60 GiB reserve and growth of 5 GiB/hour, only 12 hours remain. Escalate now if expansion plus validation needs 14 hours. Account separately for sudden rewrite or snapshot peaks and inode exhaustion.

------------------------------------------------------------------------

# Part 55 --- Separate OS/Data Storage

## 57. Where Architecture Supports

Separating workload/data storage from OS/system activity can reduce
contention and blast radius.

Follow Redis Enterprise deployment guidance for the platform.

------------------------------------------------------------------------

# Part 56 --- Object Storage

## 58. Backup Destination

Validate:

```text
network access
authentication
encryption
retention
throughput
regional availability
```

------------------------------------------------------------------------

# Part 57 --- Cross-Region Backup

## 59. DR

Cross-region backup improves regional disaster resilience but
introduces:

```text
transfer time
cost
data residency
network dependency
```

------------------------------------------------------------------------

# Part 58 --- Cloud Quotas

## 60. Often Missed

Recovery or scale-out can fail because of:

```text
VM quota
IP quota
disk quota
load-balancer quota
network interface quota
```

Review quotas before incidents.

------------------------------------------------------------------------

# Part 59 --- Reserved Capacity

## 61. Recovery

If rapid node replacement is required, ensure the cloud environment can
actually allocate the needed instance class in the intended zone.

------------------------------------------------------------------------

# Part 60 --- Capacity Model

## 62. Compute

Conceptually:

```text
required CPU
=
steady-state peak
+ failure overhead
+ recovery overhead
+ growth
```

Use consistent units, such as busy vCPU equivalents on comparable instances. Estimate each credible concurrent scenario separately. Count only incremental recovery demand above the measured baseline. Take the highest scenario requirement and compare it to available capacity after the corresponding loss.

------------------------------------------------------------------------

# Part 61 --- Memory Model

## 63. Concept

```text
required memory
=
resident primary and replica data on this node
+ Redis overhead
+ buffers
+ persistence/recovery overhead
+ OS/platform
+ safety headroom
```

------------------------------------------------------------------------

# Part 62 --- Network Model

## 64. Concept

```text
peak network
=
client traffic
+ replication
+ recovery
+ backup
+ operational overhead
```

------------------------------------------------------------------------

# Part 63 --- Storage Model

## 65. Concept

Size independently for:

```text
capacity
IOPS
throughput
latency
```

Passing one dimension does not imply the others pass.

------------------------------------------------------------------------

# Part 64 --- Growth

## 66. Forecast

Track:

```text
dataset growth
connections
ops/sec
network
backup size
storage
```

over time.

------------------------------------------------------------------------

# Part 65 --- Cloud Monitoring

## 67. Infrastructure Signals

Monitor:

```text
VM CPU
memory
network bytes
packet drops/errors
disk IOPS
disk throughput
disk latency
disk queue
disk capacity
instance health
```

------------------------------------------------------------------------

# Part 66 --- Correlation

## 68. Same Timeline

Correlate:

```text
Redis P99
host CPU
network throughput
disk latency
replication lag
client errors
```

on the same incident window.

------------------------------------------------------------------------

# Part 67 --- Maintenance Events

## 69. Cloud Platform

Cloud maintenance can affect:

```text
VM reboot
host migration
network
storage
```

Understand provider maintenance behavior and Redis failover
implications.

------------------------------------------------------------------------

# Part 68 --- Planned VM Maintenance

## 70. Prechecks

Before removing/rebooting a Redis node:

```text
Redis health
redundancy
N-1 capacity
replication
application health
backup/recovery readiness
```

Use supported Redis Enterprise procedures.

Define stop limits for errors, latency and replication health before the change. Pause on missing telemetry, degraded redundancy, unexpected placement or a breached service limit. Recheck shard roles, endpoint reachability and client recovery before advancing to another node.

------------------------------------------------------------------------

# Part 69 --- Instance Replacement

## 71. Avoid In-Place Assumptions

Replacing a Redis infrastructure node may require product-specific
cluster operations.

Do not simply terminate a production Redis VM without the supported
workflow.

------------------------------------------------------------------------

# Part 70 --- OS Patching

## 72. Sequence

Patch nodes in a controlled rolling sequence with Redis health gates
between nodes.

------------------------------------------------------------------------

# Part 71 --- Kernel / OS Tuning

## 73. Vendor Guidance

Do not apply generic Redis tuning blindly to Redis Enterprise.

Use Redis Enterprise-supported OS and infrastructure recommendations.

------------------------------------------------------------------------

# Part 72 --- Time Synchronization

## 74. Infrastructure

Accurate time matters for:

```text
TLS
logs
incident timelines
authentication
monitoring
```

------------------------------------------------------------------------

# Part 73 --- Monitoring Agents

## 75. Resource Use

Host agents can consume:

```text
CPU
memory
disk
network
```

Measure their impact and avoid uncontrolled log collection.

------------------------------------------------------------------------

# Part 74 --- Log Growth

## 76. Disk Risk

Unbounded logs can fill system storage.

Use rotation and retention appropriate to Redis Enterprise and the OS.

------------------------------------------------------------------------

# Part 75 --- Cloud Cost

## 77. Performance First

Optimize cost only after reliability requirements are met.

Cost levers include:

```text
instance family
disk class
disk size
network topology
backup retention
cross-zone traffic
```

------------------------------------------------------------------------

# Part 76 --- Cost vs. Failure Headroom

## 78. Do Not Remove Safety

Reducing spare capacity may lower steady-state cost but increase outage
risk during:

```text
failover
maintenance
recovery
traffic spikes
```

------------------------------------------------------------------------

# Part 77 --- FinOps Metric

## 79. Useful

Track cost together with:

```text
utilization
headroom
SLO
growth
```

A cheap under-sized cluster is not efficient if it causes incidents.

------------------------------------------------------------------------

# Part 78 --- Hands-On Lab Safety

## 80. Environment

Use an approved nonproduction Redis Enterprise environment.

Do not intentionally saturate production disks or networks.

Use a disposable database containing synthetic data. Record the approved account, project, region, cluster and database ID, endpoint, TLS name, allowed key prefix and test duration. Verify identity against the inventory before connecting. For sections 92–98 use a tabletop scenario unless the fault is confined to isolated lab resources with an approved rollback, owner and stop limits. Keep skipped drills pending.

------------------------------------------------------------------------

# Part 79 --- Lab: Infrastructure Inventory

## 81. Record

Record the observation window, units and source. Mark missing evidence as unverified.

|Component|Verified value|Source and date|
|---|---|---|
|Cloud| | |
|Region| | |
|Zones| | |
|VM type| | |
|vCPU| | |
|RAM| | |
|Network limit| | |
|Disk type| | |
|Disk capacity| | |
|Disk IOPS| | |
|Disk throughput| | |
|Backup destination| | |

------------------------------------------------------------------------

# Part 80 --- Lab: Network Baseline

## 82. Measure

From an approved application host:

```text
DNS resolution time
TCP connection time
TLS connection time
Redis PING latency
application command latency
```

Collect multiple samples rather than one result.

------------------------------------------------------------------------

# Part 81 --- Lab: DNS

## 83. Inspect

In Bash on the approved client host, set the following example values from the verified lab record. The reserved example hostname will not resolve publicly. Use the actual TLS database endpoint and assigned port.

```bash
export REDIS_HOST=redis-lab.example.invalid
export REDIS_PORT=12345
export REDIS_CA=/path/to/lab-ca.pem
export REDIS_USER=lab46
```

With BIND dig installed, inspect status, answer, TTL and resolver for both address families.

```bash
dig +time=2 +tries=1 "$REDIS_HOST" A
dig +time=2 +tries=1 "$REDIS_HOST" AAAA
```

Distinguish NXDOMAIN from a successful response with no records of one type. Compare with the application resolver. Stop on unexpected addresses, including unintended public routing.

------------------------------------------------------------------------

# Part 82 --- Lab: TCP

## 84. Test

Use an approved TCP connectivity tool to validate:

```text
host
port
connect time
```

Do not treat TCP success as proof that Redis authentication is healthy.

------------------------------------------------------------------------

# Part 83 --- Lab: TLS

## 85. Inspect

Use OpenSSL 3 and GNU timeout. This example assumes server-authenticated TLS with a DNS hostname. For mutual TLS, use the approved client certificate configuration. Never substitute an insecure connection.

```bash
timeout 8s openssl s_client \
  -connect "${REDIS_HOST:?}:${REDIS_PORT:?}" \
  -servername "$REDIS_HOST" -verify_hostname "$REDIS_HOST" \
  -CAfile "${REDIS_CA:?}" -verify_return_error -brief </dev/null
```

SNI selects the server name. Hostname verification checks the certificate identity. Require a successful exit and successful verification. Stop on timeout, trust, validity or name errors. Record certificate expiry separately for rotation planning. This handshake does not authenticate a Redis user.

------------------------------------------------------------------------

# Part 84 --- Lab: Redis Latency

## 86. Application-Safe

Use the [Chapter 11 helper](./11-ttl-expiration-cache-freshness-engineering.md) as `ttl_connection.py` in the documented redis-py environment with section 83’s exported settings. The helper prompts interactively, verifies TLS and performs PING. Permit PING and restrict SET, GET and TTL to `tutorial:chapter46:*`. Use a primary-routed endpoint for read-after-write consistency.

Time one GET per sample after a warm-up. The setup writes one random expiring marker with NX. Abort on collision, expiry, timeout or incorrect data. Run once in a supervised lab window. The client socket timeouts apply per operation.

```python
from math import ceil
from secrets import token_hex
from time import perf_counter


def nearest_rank(ordered, p):
    if not ordered or not 0 < p <= 100:
        raise ValueError("invalid sample or percentile")
    return ordered[ceil(len(ordered) * p / 100) - 1]


def measure(client):
    key = "tutorial:chapter46:" + token_hex(16)
    value = token_hex(16).encode()
    if client.set(key, value, nx=True, ex=120) is not True:
        raise RuntimeError("marker creation unconfirmed")
    ttl = client.ttl(key)
    if type(ttl) is not int or not 0 < ttl <= 120:
        raise RuntimeError("invalid marker expiry")
    if client.get(key) != value:
        raise RuntimeError("warm-up failed")
    samples = []
    for _ in range(200):
        start = perf_counter()
        result = client.get(key)
        elapsed = (perf_counter() - start) * 1000
        if result != value:
            raise RuntimeError("sample missing or incorrect")
        samples.append(elapsed)
    samples.sort()
    return {p: nearest_rank(samples, p) for p in (50, 95, 99)}


if __name__ == "__main__":
    from ttl_connection import connect_approved
    client = connect_approved("DISPOSABLE CH46 LATENCY LAB")
    try:
        print("GET milliseconds", measure(client))
    finally:
        client.close()
```

For sorted samples 1 through 200 ms, nearest ranks give 100, 190 and 198 ms. These are synthetic checks. The measured values include client and network time. A short sequential test cannot establish a production p99 under concurrency. Record failures separately and discard partial runs.

------------------------------------------------------------------------

# Part 85 --- Lab: Connection Reuse

## 87. Compare

Measure:

```text
new connection per request
vs.
reused pooled connection
```

Observe latency and connection count.

Do not generate excessive connections on shared environments.

------------------------------------------------------------------------

# Part 86 --- Lab: Host CPU

## 88. Observe

During a controlled workload, collect:

```text
Redis ops/sec
Redis P99
host CPU
network
```

Determine whether latency rises as CPU approaches saturation.

------------------------------------------------------------------------

# Part 87 --- Lab: Memory

## 89. Observe

Collect:

```text
Redis used memory
host memory
available memory
swap activity
```

Do not deliberately exhaust shared hosts.

------------------------------------------------------------------------

# Part 88 --- Lab: Disk Baseline

## 90. Approved Tooling

Use cloud metrics or approved storage benchmark tooling in a disposable
environment.

Record:

```text
IOPS
throughput
latency
queue depth
```

Never run an aggressive raw disk benchmark against a production Redis
data disk.

------------------------------------------------------------------------

# Part 89 --- Lab: Persistence Correlation

## 91. Observe

During a normal approved persistence/backup event, correlate:

```text
Redis persistence metric
disk IOPS
disk throughput
disk latency
CPU
Redis P99
```

------------------------------------------------------------------------

# Part 90 --- Lab: Network Constraint

## 92. Disposable

In a controlled test environment, introduce a supported network
limitation or use a lower-bandwidth test path.

Observe:

```text
latency
throughput
timeouts
retry behavior
```

Do not manipulate production network paths.

------------------------------------------------------------------------

# Part 91 --- Lab: DNS Failure

## 93. Disposable Client

Use a deliberately invalid lab hostname.

Confirm the application distinguishes:

```text
DNS failure
```

from:

```text
TCP/TLS/Redis failure
```

------------------------------------------------------------------------

# Part 92 --- Lab: Firewall Failure

## 94. Controlled

Temporarily block a disposable client's path to lab Redis.

Observe:

```text
connect timeout/refusal
client retry
alert
recovery
```

Restore immediately.

Use a test-client-only rule with automatic expiry and an independent recovery channel. Preserve DNS and the management path. Confirm a separate control client remains healthy. Stop and revert immediately on unexpected impact. Verify fresh connections after rollback.

------------------------------------------------------------------------

# Part 93 --- Lab: Reconnect Storm

## 95. Bounded

Use a small controlled client fleet.

Restart/reconnect clients simultaneously and observe:

```text
connections/sec
TLS CPU
Redis CPU
application latency
```

Then repeat with exponential backoff and jitter.

------------------------------------------------------------------------

# Part 94 --- Lab: Failure-Domain Mapping

## 96. Map

Record Redis components by:

```text
VM
zone
region
```

Verify redundant components are not unintentionally colocated.

------------------------------------------------------------------------

# Part 95 --- Lab: N-1 Capacity

## 97. Calculate

For each resource:

```text
normal peak
remaining capacity after one node/domain loss
recovery overhead
headroom
```

Document PASS/FAIL.

**Worked capacity decision.** Three nodes each provide 40 GiB of usable memory after fixed platform reserves. Losing one leaves 80 GiB. Rebuilding all copies of 34 GiB of primary data with one replica needs 68 GiB. Assume a further 8 GiB for concurrent buffers and recovery. Demand is 76 GiB, leaving 4 GiB or 5% of surviving capacity. With an illustrative minimum free margin of 10%, the maximum allowed demand is 72 GiB. Record FAIL. Even a passing aggregate result would still need per-node shard placement, quorum, CPU, network, disk and client checks.

------------------------------------------------------------------------

# Part 96 --- Failure Injection

## 98. Ten Scenarios

1.  VM CPU saturation.
2.  Memory pressure.
3.  Network latency increase.
4.  Packet loss / connectivity disruption.
5.  DNS resolution failure.
6.  Firewall/security-group denial.
7.  Disk latency spike.
8.  Disk throughput/IOPS saturation.
9.  Redis infrastructure node loss.
10. Backup/recovery traffic competes with production.

For each record:

```text
detection
Redis impact
application impact
infrastructure evidence
mitigation
recovery
prevention
```

------------------------------------------------------------------------

# Part 97 --- Troubleshooting Matrix

## 99. Symptoms

| Symptom | Infrastructure checks | Redis checks |
|---|---|---|
| High p99 | CPU, RTT, loss | Command and shard latency |
| Timeouts | DNS, firewall, routing, load balancer | Database health |
| Reconnects | Idle timeout, NAT | Connection churn |
| Replication lag | Network, CPU | Replication state |
| Persistence slow | Disk latency and IOPS | Persistence metrics |
| Backup slow | Object storage, network | Backup job status |
| Restore slow | Network, disk, CPU | Recovery progress |
| Node unavailable | VM and zone health | Failover and redundancy |
| Disk full | Filesystem, inodes, volume | Persistence and log impact |
| Uneven performance | VM generation, zone, path | Shard and workload skew |

------------------------------------------------------------------------

# Part 98 --- Runbook 1: High Redis Latency with Infrastructure Suspected

## 100. Procedure

```text
1. Confirm application impact and time window.
2. Check Redis P50/P95/P99.
3. Check Redis CPU/shard behavior.
4. Check host CPU/memory.
5. Check application-to-Redis RTT.
6. Check network errors/loss.
7. Check disk latency if persistence/recovery active.
8. Compare with known-good baseline.
9. Mitigate the saturated layer.
10. Validate P99 and error recovery.
```

------------------------------------------------------------------------

# Part 99 --- Runbook 2: Redis Network Connectivity Failure

## 101. Procedure

```text
1. Confirm affected clients.
2. Resolve DNS.
3. Validate route/private connectivity.
4. Check firewall/security groups.
5. Check LB/proxy if present.
6. Test TCP.
7. Test TLS.
8. Test Redis authentication.
9. Restore failing network layer.
10. Validate applications.
```

------------------------------------------------------------------------

# Part 100 --- Runbook 3: Storage Latency / Persistence Pressure

## 102. Procedure

```text
1. Confirm Redis persistence symptoms.
2. Check disk latency.
3. Check IOPS.
4. Check throughput.
5. Check queue depth.
6. Check VM storage ceiling.
7. Check concurrent backup/recovery.
8. Reduce competing work if safe.
9. Scale/change storage through approved process.
10. Validate Redis persistence and P99.
```

------------------------------------------------------------------------

# Part 101 --- Runbook 4: Redis Infrastructure Node Failure

## 103. Procedure

```text
1. Confirm VM/node failure.
2. Confirm Redis failover.
3. Check application errors.
4. Check remaining CPU/memory/network.
5. Check replication recovery.
6. Check replacement capacity/quota.
7. Restore node through supported Redis procedure.
8. Restore redundancy.
9. Validate application/SLO.
10. Record RTO and evidence.
```

------------------------------------------------------------------------

# Part 102 --- Runbook 5: DNS / Endpoint Incident

## 104. Procedure

```text
1. Confirm failing hostname.
2. Query authoritative/private DNS.
3. Compare returned addresses.
4. Check TTL/cache behavior.
5. Check recent DNS changes.
6. Check endpoint/LB health.
7. Correct DNS/routing.
8. Flush/recycle client cache only when appropriate.
9. Validate new connections.
10. Monitor recovery.
```

------------------------------------------------------------------------

# Part 103 --- Runbook 6: Disk Capacity Emergency

## 105. Procedure

```text
1. Confirm filesystem/volume utilization.
2. Identify growth source.
3. Protect Redis availability.
4. Check persistence/backup impact.
5. Do not delete Redis data files manually.
6. Apply supported cleanup/expansion procedure.
7. Verify storage health.
8. Verify persistence.
9. Verify Redis/application health.
10. Correct capacity alerts/forecast.
```

------------------------------------------------------------------------

# Part 104 --- Infrastructure Design Template

## 106. Record

```text
Cloud:
Region:
Zones:
VM family:
vCPU/node:
RAM/node:
Network/node:
Disk type:
Disk size:
Disk IOPS:
Disk throughput:
Backup destination:
Private networking:
DNS:
Load balancer/proxy:
Firewall model:
Failure-domain strategy:
N-1 capacity:
Growth horizon:
```

------------------------------------------------------------------------

# Part 105 --- Capacity Worksheet

## 107. Record

Record the observation window, units and source. Mark missing evidence as unverified.

|Resource|Normal peak|Failure peak|Limit|Headroom|Status|
|---|---|---|---|---|---|
|CPU| | | | | |
|Memory| | | | | |
|Network ingress| | | | | |
|Network egress| | | | | |
|Disk IOPS| | | | | |
|Disk throughput| | | | | |
|Disk capacity| | | | | |

------------------------------------------------------------------------

# Part 106 --- Network Baseline Template

## 108. Record

Record the observation window, units and source. Mark missing evidence as unverified.

|Path|P50 RTT|P95 RTT|P99 RTT|Throughput|Notes|
|---|---|---|---|---|---|
|App → Redis| | | | | |
|Redis → Redis| | | | | |
|Redis → Backup| | | | | |
|Region A → B| | | | | |

------------------------------------------------------------------------

# Part 107 --- Storage Baseline Template

## 109. Record

Record the observation window, units and source. Mark missing evidence as unverified.

|Metric|Normal|Peak|Limit|Alert|
|---|---|---|---|---|
|IOPS| | | | |
|Throughput| | | | |
|Read latency| | | | |
|Write latency| | | | |
|Queue depth| | | | |
|Capacity %| | | | |

------------------------------------------------------------------------

# Part 108 --- Maintenance Checklist

## 110. Before

-   [ ] Redis healthy.
-   [ ] Replication healthy.
-   [ ] No active incident.
-   [ ] N-1 capacity sufficient.
-   [ ] Backup/recovery readiness verified.
-   [ ] Infrastructure quota available.
-   [ ] Application monitoring active.
-   [ ] Maintenance sequence approved.
-   [ ] Recovery path documented.
-   [ ] Stakeholders notified as required.

## 111. After

-   [ ] Redis healthy.
-   [ ] Redundancy restored.
-   [ ] P99 normal.
-   [ ] Error rate normal.
-   [ ] CPU/memory normal.
-   [ ] Network normal.
-   [ ] Storage normal.
-   [ ] Backup/persistence normal.
-   [ ] Alerts normal.
-   [ ] Evidence recorded.

------------------------------------------------------------------------

# Part 109 --- Production Acceptance Checklist

## 112. Cloud Infrastructure Engineering

-   [ ] Cloud infrastructure inventory complete.
-   [ ] Compute family validated for Redis Enterprise.
-   [ ] CPU peak/headroom measured.
-   [ ] Memory headroom modeled.
-   [ ] Burstable-resource behavior understood where applicable.
-   [ ] Failure-domain placement validated.
-   [ ] Cross-zone tradeoffs documented.
-   [ ] N-1 capacity validated.
-   [ ] Application-to-Redis RTT baselined.
-   [ ] Redis-to-Redis network baselined.
-   [ ] Network throughput capacity validated.
-   [ ] Packet-loss/error monitoring available.
-   [ ] Connection/reconnect behavior tested.
-   [ ] Private connectivity documented.
-   [ ] Firewall/security-group rules reviewed.
-   [ ] DNS dependency documented.
-   [ ] DNS TTL/cache behavior understood.
-   [ ] LB/proxy behavior documented where applicable.
-   [ ] Storage capacity baselined.
-   [ ] Disk IOPS requirement validated.
-   [ ] Disk throughput requirement validated.
-   [ ] Disk latency monitored.
-   [ ] Disk queue monitored.
-   [ ] VM storage ceilings checked.
-   [ ] Burst-credit behavior understood where applicable.
-   [ ] Persistence pressure tested.
-   [ ] Backup/restore infrastructure measured.
-   [ ] Recovery/full-sync capacity modeled.
-   [ ] Disk-full alerts configured.
-   [ ] Cloud quotas reviewed.
-   [ ] Replacement capacity considered.
-   [ ] Infrastructure monitoring correlated with Redis.
-   [ ] Maintenance procedure rehearsed.
-   [ ] Six production runbooks validated.
-   [ ] Ten failure scenarios exercised.

------------------------------------------------------------------------

# Knowledge Validation

## 113. Questions

1.  Why does storage still matter for an in-memory datastore?
2.  What workload dimensions influence Redis compute sizing?
3.  Why is average CPU insufficient for sizing?
4.  What belongs in Redis memory headroom?
5.  Why can swap affect Redis latency?
6.  Why should new VM generations be benchmarked?
7.  What is a cloud failure domain?
8.  Why distribute redundant Redis components across failure domains?
9.  What is N-1 capacity?
10. Why can network RTT dominate Redis command latency?
11. Why can small Redis requests be packet-rate intensive?
12. What causes a reconnect storm?
13. Why does connection reuse matter with TLS?
14. Why prefer private connectivity?
15. How can network-device idle timeouts look like Redis instability?
16. Why can DNS cause a Redis outage?
17. Why can client DNS caching differ from DNS TTL?
18. What four storage dimensions must be measured independently?
19. What is the difference between IOPS and throughput?
20. What does rising queue depth plus latency suggest?
21. Why must VM storage ceilings be checked as well as disk limits?
22. Why can burst storage be misleading?
23. Why can persistence increase infrastructure pressure?
24. What constrains restore RTO?
25. Why can full synchronization stress infrastructure?
26. Why should disk capacity include temporary/recovery headroom?
27. Why should cloud quotas be reviewed before incidents?
28. Why correlate Redis and infrastructure metrics on one timeline?
29. Why must cloud maintenance use Redis health gates?
30. What must pass before Redis cloud infrastructure is
    production-ready?

------------------------------------------------------------------------

# Hands-On Acceptance Checklist

## 114. Lab Completion

-   [ ] Built infrastructure inventory.
-   [ ] Collected network baseline.
-   [ ] Validated DNS.
-   [ ] Validated TCP.
-   [ ] Validated TLS.
-   [ ] Measured client GET p50, p95 and p99.
-   [ ] Compared connection reuse.
-   [ ] Correlated CPU with Redis latency.
-   [ ] Reviewed memory/headroom.
-   [ ] Collected safe disk baseline.
-   [ ] Correlated persistence with storage.
-   [ ] Tested controlled network constraint.
-   [ ] Tested DNS failure.
-   [ ] Tested firewall denial.
-   [ ] Tested bounded reconnect storm.
-   [ ] Mapped failure domains.
-   [ ] Calculated N-1 capacity.
-   [ ] Exercised ten failure scenarios.
-   [ ] Used troubleshooting matrix.
-   [ ] Reviewed six runbooks.
-   [ ] Completed infrastructure design template.
-   [ ] Completed capacity worksheet.
-   [ ] Completed network baseline.
-   [ ] Completed storage baseline.
-   [ ] Completed maintenance checklist.
-   [ ] Completed production acceptance checklist.

------------------------------------------------------------------------

# 115. Lab Cleanup

Remove only disposable Chapter 46 resources:

```text
test firewall rules
test DNS records
temporary diagnostic hosts
temporary load generators
test credentials
temporary cloud disks
test backup objects according to retention policy
```

The section 86 marker expires automatically after 120 seconds. Allow expiry even after an interrupted run. Investigate any unexpected persistent marker with the database owner. Avoid broad scans, wildcard cleanup and manual deletion of unverified keys.

Verify after cleanup:

```text
Redis healthy
network normal
firewall restored
DNS normal
storage normal
alerts normal
```

------------------------------------------------------------------------

# 116. Key Takeaways

1.  Redis is in memory, but production reliability depends on the entire
    cloud infrastructure stack.
2.  Size compute from peak workload, failure, recovery, and growth---not
    averages.
3.  CPU headroom is necessary for failover and background work.
4.  Memory planning must include more than the dataset.
5.  Burstable compute/storage can hide sustained-capacity problems.
6.  Redundant Redis components must be distributed across meaningful
    failure domains.
7.  N-1 capacity is essential for maintenance and failure recovery.
8.  Network RTT can dominate end-to-end Redis latency.
9.  Small requests can saturate packet processing before bandwidth.
10. Reconnect storms amplify failures.
11. Connection reuse reduces TLS and connection overhead.
12. Private connectivity reduces unnecessary exposure.
13. DNS, firewalls, NAT, proxies, and load balancers are Redis
    dependencies.
14. Storage must be evaluated by capacity, IOPS, throughput, and latency
    independently.
15. Disk queue and latency reveal saturation even when free space
    remains.
16. VM storage ceilings can limit otherwise fast disks.
17. Persistence, backup, restore, and replication recovery can create
    large infrastructure spikes.
18. Recovery capacity must be modeled separately from steady state.
19. Disk-full conditions require proactive alerts and supported
    remediation.
20. Cloud quotas can block recovery even when architecture is correct.
21. Redis and cloud metrics should be correlated on one incident
    timeline.
22. Cloud maintenance must use Redis health gates.
23. Generic OS tuning should not override Redis Enterprise vendor
    guidance.
24. Cost optimization must preserve failure headroom and SLOs.
25. Production readiness requires testing infrastructure failure modes,
    not only Redis commands.

------------------------------------------------------------------------

# 117. References

Validate exact infrastructure requirements and limits against the
deployed Redis Enterprise version and the selected cloud
provider/service.

- [Redis Software hardware requirements](https://redis.io/docs/latest/operate/rs/installing-upgrading/install/plan-deployment/hardware-requirements/)
- [Redis Software network ports](https://redis.io/docs/latest/operate/rs/networking/port-configurations/)
- [Redis Software persistence](https://redis.io/docs/latest/operate/rs/databases/configure/database-persistence/)
- [Rack-zone awareness](https://redis.io/docs/latest/operate/rs/clusters/configure/rack-zone-awareness/)
- [Cluster load balancing](https://redis.io/docs/latest/operate/rs/networking/cluster-lba-setup/)
- [Scheduled backups](https://redis.io/docs/latest/operate/rs/databases/import-export/schedule-backups/)
- [OpenSSL s_client](https://docs.openssl.org/3.5/man1/openssl-s_client/)
- [Redis SET conditions and expiry](https://redis.io/docs/latest/commands/set/)
- [AWS EBS I/O characteristics](https://docs.aws.amazon.com/ebs/latest/userguide/ebs-io-characteristics.html)
- [Azure VM and disk performance](https://learn.microsoft.com/en-us/azure/virtual-machines/disks-performance)
- [Google Cloud Persistent Disk performance](https://docs.cloud.google.com/compute/docs/disks/performance)
- [BIND dig manual](https://bind9.readthedocs.io/en/stable/manpages.html)

# Next Chapter

[Chapter 47 — Redis Enterprise Database Lifecycle, Provisioning & Configuration Engineering](./47-redis-enterprise-database-lifecycle-provisioning-configuration-engineering.md)
