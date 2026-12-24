# Chapter 73 — Redis Enterprise Cost Optimization & FinOps Engineering

[← Previous · 72](72-redis-enterprise-shard-rebalancing-resharding-placement-operations.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 74 →](74-redis-enterprise-configuration-drift-compliance-audit-automation.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 12 — Advanced Operations, FinOps & Resilience\
**Level:** Advanced → FinOps, Capacity Economics & Cost Governance\
**Audience:** SREs, DBREs, Redis Administrators, Platform Engineers,
FinOps Engineers, Engineering Managers, Cloud Infrastructure Engineers\
**Lab type:** Cost inventory, allocation, unit economics, memory and
infrastructure right-sizing, replication/HA/DR economics, network and
storage cost, Auto Tiering/Flex analysis, anomaly detection,
optimization guardrails, scenario modeling, runbooks, and production
acceptance

---

# 1. Objective

A team proposes shortening cache retention to cut monthly Redis costs by USD 300. How much additional source traffic can the service absorb? Would the change release billable capacity? Use the examples in sections 17, 33 and 97 to decide whether to proceed.

By the end of this chapter you should be able to model shared costs, calculate unit costs, forecast demand, compare deployment options and verify savings while meeting availability, latency, security and recovery requirements.

---

# 2. Core Production Principle

Never optimize Redis cost by removing the capacity required to survive
the failure you claim to support.

---

# Part 1 — Cost Architecture

## 3. Cost Layers

Redis platform cost may include:

``` text
Redis Enterprise licensing/subscription
compute
RAM
flash/storage
persistent storage
backup storage
network transfer
load balancers
Kubernetes worker nodes
observability
support
DR/secondary region
operational labor
```

The exact model depends on deployment.

---

# Part 2 — Cost Inventory

## 4. Record

For each environment:

``` text
cluster
region
node count
instance/VM type
vCPU
RAM
storage
network
license/subscription
backup
DR
Kubernetes
observability
```

---

# Part 3 — Database Inventory

## 5. Record

For each Redis database:

``` text
owner
application
environment
allocated memory
used memory
peak memory
replication
shard count
persistence
backup
traffic
SLO
RPO
RTO
```

---

# Part 4 — Ownership

## 6. Requirement

Every production database should have:

``` text
technical owner
business/application owner
cost center/team
lifecycle status
```

Unowned infrastructure tends to become permanent waste.

---

# Part 5 — Tagging

## 7. Dimensions

Where supported by platform/cloud governance, tag or map:

``` text
environment
team
application
business unit
cost center
criticality
```

---

# Part 6 — Shared Cluster Allocation

## 8. Problem

Build a ledger for one billing period in one currency. Choose a cost basis, such as amortized effective cost after discounts. Reconcile that basis to the billing export and explain any timing differences with the invoice. Record labor separately if the analysis includes it. Count bundled resources once. A VM rate that includes RAM needs no second RAM charge. A Kubernetes workload allocation is a share of the worker bill.

Assign direct costs first. For each shared pool, allocate its cost in proportion to a measured driver over the same interval. Keep any pool with missing or zero total weights explicitly unallocated. Reconcile direct, shared and unallocated amounts to the ledger.

---

# Part 7 — Allocation Drivers

## 9. Possible

Example in USD for one month. Apps A and B account for 60% and 40% of provisioned memory-hours, but 25% and 75% of metered transfer bytes.

| Cost pool | Allocation driver | A | B | Total |
| --- | --- | ---: | ---: | ---: |
| Dedicated services | Direct attribution | 300 | 100 | 400 |
| Shared nodes | Memory-hours | 900 | 600 | 1500 |
| Network | Billable bytes | 125 | 375 | 500 |
| Total | | 1325 | 1075 | 2400 |

For example, A receives 500 × 0.25 = 125 in network cost. Use separate pools for routes with different rates. Document who funds shared resilience capacity. A change in allocation can move cost between teams without reducing the bill.

---

# Part 8 — Allocated vs Used Memory

## 10. Distinguish

The Redis Software database memory limit covers primary and replica shards together within a cluster (reference 1). A configured limit measures permitted capacity. Current memory usage can include metadata and buffers. Process resident memory measures a different layer again. Record each metric's scope and units before comparing them.

Define logical payload separately, for example serialized application values counted once per unique record, excluding replicas and regional duplicates. Use a consistent application measurement or a documented sample estimate. A database usage counter alone cannot establish this quantity.

---

# Part 9 — Peak Memory

## 11. Better Signal

Average memory may hide production peaks.

Use:

``` text
P95/P99 or observed peak
+
growth
+
failure headroom
```

for sizing decisions.

---

# Part 10 — Headroom Is Not Waste

## 12. Critical

Unused capacity can represent:

``` text
failure capacity
growth capacity
traffic burst capacity
maintenance capacity
recovery capacity
```

Do not label all idle capacity as waste.

---

# Part 11 — True Waste

## 13. Examples

``` text
unused database
abandoned environment
over-sized nonproduction
stale backup retention
duplicate monitoring
unnecessary cross-region traffic
oversized values
unbounded TTL
```

---

# Part 12 — Cost Baseline

## 14. Monthly

Record:

``` text
total Redis platform cost/month
compute/month
license/month
storage/month
network/month
backup/month
DR/month
observability/month
```

---

# Part 13 — Unit Economics

## 15. Why

Absolute cost does not explain efficiency.

Examples:

``` text
$/GB logical dataset
$/million operations
$/application
$/tenant
$/environment
$/request
```

---

# Part 14 — Cost per GB

## 16. Formula

Divide monthly cost by time-weighted average logical GB for the same month. With irregular samples, sum each observed size times the interval it represents, then divide by covered time. Flag missing periods. Use decimal GB throughout this example. Report USD per logical GB-month and retain physical consumption separately.

For the USD 2,400 ledger and 120 average logical GB, the unit cost is USD 20 per logical GB-month.

---

# Part 15 — Cost per Million Operations

## 17. Formula

Divide cost by completed application operations in millions. Count each successful logical operation once. Report retries, failed attempts and Redis command volume separately so a retry storm cannot artificially improve the metric. Aggregate counts over the billing interval, accounting for counter resets. Mark a metric unavailable when its denominator is zero or missing.

This offline Python example takes decimal strings or integers. The last result estimates the change in recurring spend. Pass the incremental monthly cost of other systems as a signed amount. Round for reporting only.

```python
from decimal import Decimal, InvalidOperation

def amount(value):
    if type(value) not in (str, int):
        raise ValueError("Use a decimal string or integer")
    try:
        result = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError("Invalid amount") from exc
    if not result.is_finite():
        raise ValueError("Expected a finite amount")
    return result

def economics(current, logical_gb, completed, proposed, other_delta):
    cost, gb, new_cost, delta = map(
        amount, (current, logical_gb, proposed, other_delta)
    )
    if min(cost, gb, new_cost) < 0 or type(completed) is not int or completed < 0:
        raise ValueError("Invalid cost, volume or operation count")
    per_gb = cost / gb if gb else None
    per_million = cost * 1_000_000 / completed if completed else None
    return per_gb, per_million, cost - new_cost - delta

print(economics(2400, 120, 600_000_000, 2100, 360))
# (Decimal('20'), Decimal('4'), Decimal('-60'))
```

Missing observations must be investigated before running the model. A negative saving means higher total spend.

---

# Part 16 — Cost per Application

## 18. Showback

Shared-platform costs can be allocated to application owners using
documented methodology.

Showback often improves engineering behavior even without chargeback.

---

# Part 17 — Cost per Tenant

## 19. Multi-Tenant

Total monthly cost divided by active tenants is a portfolio average. Define activity consistently, for example at least one successful business request that month. To identify costly tenants, compare each tenant's allocated spend with its own completed requests and service tier. Keep unassigned traffic visible.

---

# Part 18 — Reliability-Adjusted Cost

## 20. Better Comparison

Compare solutions at equivalent:

``` text
availability
RPO
RTO
latency
security
```

A cheaper non-redundant design is not equivalent to a replicated
production design.

---

# Part 19 — Memory Economics

## 21. Redis

Memory is commonly a major Redis cost driver.

Optimize:

``` text
key count
key/value size
TTL
data model
replication
fragmentation
headroom
```

before blindly shrinking nodes.

---

# Part 20 — Logical vs Physical Memory

## 22. Distinguish

Physical memory demand includes more than user values.

Account for:

``` text
key metadata
data structure overhead
allocator overhead
buffers
replication
process overhead
fragmentation
```

---

# Part 21 — Memory Efficiency

## 23. Concept

``` text
memory efficiency
=
useful application data / physical memory consumed
```

Exact measurement requires careful workload-specific accounting.

---

# Part 22 — Small-Key Overhead

## 24. Pattern

Millions of tiny keys can create significant metadata overhead.

Sometimes fewer larger bounded objects are more memory-efficient.

But avoid creating dangerous big keys.

---

# Part 23 — Oversized Values

## 25. Pattern

Large JSON/documents may contain fields never used by Redis consumers.

Reduce unnecessary cached payload.

---

# Part 24 — Serialization

## 26. Cost

Compare:

``` text
JSON
MessagePack/protobuf-like formats
compressed payloads
```

based on application requirements.

Compression trades memory/network savings for CPU.

---

# Part 25 — TTL

## 27. Cost Control

Data that no longer provides value should not remain forever.

Use business-aligned TTLs.

---

# Part 26 — TTL Audit

## 28. Questions

In an isolated lab, use a known synthetic key created by the exercise. Run these read-only commands at the authenticated database prompt where supported.

```redis
TTL tutorial:chapter73:run42:item1
MEMORY USAGE tutorial:chapter73:run42:item1
```

TTL returns remaining seconds, −1 for a persistent key and −2 for a missing key. A persistent key can be intentional. MEMORY USAGE estimates bytes including overhead and may sample nested values. It is neither serialized payload size nor total host RAM. Record missing observations separately. Avoid collecting customer keys or scanning an entire production database for this exercise.

---

# Part 27 — Cache Retention

## 29. Example

If cache hit value is negligible after 24 hours, a 30-day TTL may be
pure memory cost.

Measure before changing.

---

# Part 28 — Eviction Is Not a Sizing Strategy

## 30. Caution

Do not intentionally undersize critical Redis simply because eviction
exists.

Eviction can shift cost and latency to the source system.

---

# Part 29 — Source Protection

## 31. FinOps

A cheaper Redis configuration that overloads a database/API backend can
increase total system cost.

Optimize the whole system.

---

# Part 30 — Hit Ratio

## 32. Economic Metric

Cache value depends on:

``` text
hit ratio
source cost avoided
latency avoided
```

A low-value cache may not justify its footprint.

---

# Part 31 — Cache Value Model

## 33. Concept

Suppose 600 million monthly cache lookups each generate one source request on a miss. Shortening TTL lowers the hit rate from 95% to 92%. Misses rise from 30 million to 48 million. At a hypothetical marginal USD 20 per million source requests, 18 million extra misses cost USD 360. Saving USD 300 on Redis increases total spend by USD 60 per month. Reject this proposal.

Measure actual source calls when requests are coalesced, retried or fanned out. Model step changes such as a larger source database separately. Verify source peak capacity and end-to-end latency even if marginal billing is zero.

---

# Part 32 — Database Right-Sizing

## 34. Inputs

Use:

``` text
peak used memory
growth
replication
SLO
failure capacity
migration/recovery overhead
```

---

# Part 33 — Right-Sizing Formula

## 35. Concept

Start with a peak primary-only footprint of 80 GB including measured key overhead. Growth of 25% raises this to 100 GB. With one equally sized replica, allow 200 GB across copies before additional buffers and operating margin. If starting from a measurement that already includes both copies, skip the doubling step.

For a simplified N−1 screen, assume 20 GB of additional recovery demand and 100 GB usable per node after system reserves. Three nodes leave 200 GB after a loss, below the 220 GB requirement. Four leave 300 GB. This passes only the aggregate memory check. Verify placement of individual shards, quorum, failure domains, CPU, network, persistence and recovery time under the proposed layout. Do not set a database limit from this aggregate alone.

---

# Part 34 — Headroom Policy

## 36. Document

Define headroom by service tier.

Example concept:

``` text
Tier 1: enough for required failure scenario + burst
Tier 2: lower but documented resilience
nonprod: cost-optimized with relaxed SLO
```

Do not invent universal percentages.

---

# Part 35 — Node Right-Sizing

## 37. Evaluate

``` text
CPU peak
RAM peak
network peak
storage
failure capacity
node count
```

---

# Part 36 — Large Nodes vs More Nodes

## 38. Tradeoff

Larger nodes may reduce:

``` text
node count
management overhead
```

but may increase:

``` text
failure blast radius
replacement/recovery impact
capacity granularity
```

---

# Part 37 — Instance Generation

## 39. Cloud

Newer instance/VM generations may provide better:

``` text
price/performance
memory bandwidth
network
CPU
```

Benchmark before migration.

---

# Part 38 — Reserved / Committed Capacity

## 40. Cloud FinOps

For stable baseline infrastructure, cloud commitment discounts may
reduce compute cost.

Balance with:

``` text
growth uncertainty
architecture changes
contract flexibility
```

---

# Part 39 — Spot / Preemptible

## 41. Caution

Do not place critical Redis state on interruptible capacity unless the
exact architecture explicitly tolerates it and has been qualified.

Cost savings do not override resilience.

---

# Part 40 — Consolidation

## 42. Opportunity

Multiple lightly used databases/clusters may be candidates for
consolidation.

---

# Part 41 — Consolidation Risk

## 43. Check

``` text
noisy neighbor
security isolation
failure blast radius
maintenance coupling
SLO differences
network locality
```

---

# Part 42 — Database Isolation

## 44. Cost vs Risk

Separate databases/clusters may cost more but provide:

``` text
isolation
independent lifecycle
clear ownership
blast-radius reduction
```

Price that value explicitly.

---

# Part 43 — Nonproduction

## 45. Opportunity

Development/test environments often have lower availability
requirements.

Potential savings:

``` text
smaller capacity
reduced replication where allowed
scheduled availability
shorter backup retention
```

subject to policy.

---

# Part 44 — Scheduled Nonproduction

## 46. Where Supported

If an environment is truly unused outside business hours and
architecture permits, scheduling can reduce infrastructure cost.

Do not apply production assumptions.

---

# Part 45 — Replication Cost

## 47. HA

Replication intentionally increases physical resource consumption.

Budget for:

``` text
replica memory
CPU
network
storage/persistence
```

---

# Part 46 — Replication Is Not Waste

## 48. Principle

If business requires HA, replica capacity is the price of that
availability.

Optimize implementation, not away the requirement.

---

# Part 47 — Failure Capacity

## 49. Hidden Cost

A replicated design also needs enough remaining capacity during
failure/recovery.

This headroom has economic value.

---

# Part 48 — DR Cost

## 50. Components

DR can include:

``` text
secondary infrastructure
replicated data
backup storage
cross-region transfer
testing
operations
```

---

# Part 49 — RPO/RTO Economics

## 51. Tradeoff

Stricter:

``` text
RPO
RTO
```

usually costs more.

Business owners should understand this tradeoff.

---

# Part 50 — Active-Active Cost

## 52. Multi-Region

Price each participating region independently. Include local replication, conflict-resolution metadata, replication backlogs, cross-region writes and capacity for synchronization after an interruption. Redis Software documents an earlier eviction threshold for Active-Active at 80% of an instance's memory limit (reference 1). Check the configured eviction policy and release. Plan for the busiest participating instance and test disconnected writes and catch-up before assigning savings.

---

# Part 51 — Region Count

## 53. Economics

Each additional region can add:

``` text
infrastructure
replication bandwidth
observability
operational complexity
```

---

# Part 52 — Cross-Region Network

## 54. Cost

Replication and application traffic across regions may incur
data-transfer charges.

Measure:

``` text
GB transferred
direction
region pair
```

---

# Part 53 — Cross-Zone Network

## 55. Cloud

Some providers charge for cross-zone/AZ traffic.

Understand actual architecture and provider pricing.

---

# Part 54 — Client Locality

## 56. Optimization

Keeping clients close to Redis can improve both:

``` text
latency
network cost
```

when architecture permits.

---

# Part 55 — Large Values and Network Cost

## 57. Example

At 100,000 response bytes and 100 responses per second for 30 days, payload is 25,920 decimal GB. If 10% crosses a billed boundary, that is 2,592 GB. At an illustrative USD 0.01 per GB charged on one side, the estimate is USD 25.92. Reconcile both directions, protocol overhead, replication and backups with metering. Replace sample rates and units with the actual route's billing rules.

---

# Part 56 — Network Unit Economics

## 58. Formula

``` text
network GB per million operations
```

can reveal payload growth.

---

# Part 57 — Persistence Cost

## 59. Components

Depending on configuration:

``` text
persistent volume
IOPS/throughput tier
snapshot/storage
operational overhead
```

---

# Part 58 — Persistence Requirement

## 60. Data Classification

Classify database as:

``` text
disposable cache
rebuildable state
durable state
```

Then choose persistence based on recovery requirement.

---

# Part 59 — Backup Cost
## 61. Drivers

``` text
dataset size
frequency
retention
copies
region
storage class
egress
```

---

# Part 60 — Backup Retention

## 62. Optimize

Long retention may be required for compliance.

If not, stale backups can become silent cost.

Document policy.

---

# Part 61 — Restore Cost

## 63. FinOps + Resilience

Cheapest backup storage may increase restore time or retrieval cost.

Evaluate against RTO.

---

# Part 62 — Backup Success Value

## 64. Important

A backup that cannot meet restore requirements is not economically
efficient.

Restore testing is part of backup value.

---

# Part 63 — Observability Cost

## 65. Components

High-cardinality metrics/logs can become expensive.

Optimize:

``` text
retention
sampling
labels
duplicate collection
```

without removing critical incident evidence.

---

# Part 64 — Log Volume

## 66. Guardrail

Avoid verbose debug logging permanently in production unless justified.

Use temporary diagnostic elevation with rollback.

---

# Part 65 — Metric Cardinality

## 67. Risk

Labels such as:

``` text
key
request ID
user ID
```

can explode observability cost.

Design labels carefully.

---

# Part 66 — Auto Tiering / Flex

## 68. Economics

Auto Tiering keeps key names in RAM even for values on flash. Many small keys can therefore exhaust RAM. Flex uses a different storage engine that can move warm keys and values to flash. Confirm version, platform, data types and Search or vector support before pricing either design. See references 2 and 5 and the compatibility discussion in Chapter 60.

---

# Part 67 — Working Set

## 69. Key Input

Tiering economics depend on:

``` text
hot working set
cold data proportion
access distribution
flash performance
SLO
```

---

# Part 68 — Tiering Cost Model

## 70. Concept

Compare:

``` text
all-RAM cost
vs
RAM + flash cost
```

at equivalent:

``` text
dataset
replication
SLO
failure capacity
```

---

# Part 69 — Tiering Performance Gate

## 71. Requirement

Do not choose tiering only because flash is cheaper.

Validate:

``` text
P95/P99
throughput
recovery
failure behavior
```

---

# Part 70 — Tiering Storage

## 72. Include

Redis Software guidance sizes available Auto Tiering flash at least as large as total database memory (RAM plus flash). For Flex, budget approximately three times the combined peak memory limits of Flex databases on the node (reference 5). A 200 GB aggregate Flex limit implies roughly 600 GB of flash on that node. Recalculate after failure redistribution. Price suitable SSD throughput, endurance, persistent storage and backups separately where billed. Tiering storage alone does not establish recoverability.

---

# Part 71 — License Economics

## 73. Model

Licensing/subscription terms vary.

Use current contract and official product terms.

Do not infer license cost from infrastructure utilization alone.

---

# Part 72 — Kubernetes Cost

## 74. Components

Redis Enterprise on Kubernetes may consume:

``` text
worker nodes
persistent volumes
load balancers
network
control/monitoring overhead
```

---

# Part 73 — Kubernetes Requests

## 75. Stranded Capacity

Large resource requests can reserve worker-node capacity even when
actual usage is lower.

But requests also protect scheduling/reliability.

Optimize based on measured peaks and support guidance.

---

# Part 74 — Kubernetes Bin Packing

## 76. Tradeoff

Better packing can reduce worker nodes.

But excessive packing can increase:

``` text
failure blast radius
resource contention
scheduling difficulty
```

---

# Part 75 — Dedicated Node Pools

## 77. Cost vs Isolation

Dedicated Redis nodes can cost more but provide:

``` text
predictable resources
isolation
operational control
```

Quantify rather than assuming waste.

---

# Part 76 — StorageClass

## 78. Kubernetes

Premium storage tiers may be required for persistence/recovery SLO.

Right-size:

``` text
capacity
IOPS
throughput
```

not merely GB.

---

# Part 77 — Idle Database Detection

## 79. Candidate

Potentially unused database:

``` text
near-zero commands
no active connections
no recent application owner activity
```

But verify before deletion.

---

# Part 78 — Decommission Workflow

## 80. Safe

``` text
identify owner
confirm dependency
observe
backup if required
disable traffic
monitor
delete after approval
```

Never delete solely from one quiet metric window.

---

# Part 79 — Stale Keys

## 81. Cost

Large stale key populations can consume memory.

Use application semantics, TTL policy, and safe sampling to identify.

---

# Part 80 — Big Keys

## 82. FinOps

Big keys can drive:

``` text
memory
network
latency
backup
recovery
```

Reducing unnecessary payload can improve both cost and performance.

---

# Part 81 — Duplicate Data

## 83. Audit

Applications may cache duplicate representations of the same source
data.

Determine whether duplication provides measurable value.

---

# Part 82 — Key Naming / Namespace

## 84. Ownership

Good namespaces make it easier to attribute:

``` text
memory
TTL
traffic
ownership
```

---

# Part 83 — Cost Anomaly Detection

## 85. Monitor

Alert on unexpected change in:

``` text
memory growth
node count
network transfer
backup storage
database allocation
license consumption
```

---

# Part 84 — Memory Growth Anomaly

## 86. Example

If normal growth:

``` text
2 GB/day
```

becomes:

``` text
20 GB/day
```

investigate before buying more capacity.

---

# Part 85 — Traffic Anomaly

## 87. Example

A retry storm can increase:

``` text
operations
network
CPU
```

and potentially cost.

Reliability defects can become FinOps defects.

---

# Part 86 — Backup Anomaly

## 88. Example

A retention configuration mistake can multiply backup storage
unexpectedly.

Monitor backup inventory and age.

---

# Part 87 — Cost Forecast

## 89. Formula

For a linear example, start with 120 logical GB and add 2 GB per day. The 30-, 60- and 90-day points are 180, 240 and 300 GB. At 3 GB per day they are 210, 300 and 390 GB. Convert each forecast to measured primary memory, replica demand and failure-safe placement before selecting the next billable node or license tier. Include procurement lead time. Do not extrapolate the current unit cost across a pricing step.

---

# Part 88 — Growth Scenarios

## 90. Model

At minimum:

``` text
expected
high-growth
stress
```

---

# Part 89 — 30/60/90-Day Forecast

## 91. Operational

Forecast near-term capacity to avoid emergency purchases/scaling.

---

# Part 90 — Annual Forecast

## 92. Strategic

Include:

``` text
traffic growth
new applications
new regions
retention changes
DR requirements
instance generation changes
```

---

# Part 91 — Optimization Backlog

## 93. Rank

Each item should contain:

``` text
estimated savings
engineering effort
risk
SLO impact
owner
target date
```

---

# Part 92 — Savings Confidence

## 94. Avoid False Precision

Use:

``` text
high
medium
low
```

confidence when exact cost allocation is uncertain.

---

# Part 93 — Risk-Adjusted Savings

## 95. Principle

A \$10k/month saving with high outage risk may be inferior to a
\$5k/month safe saving.

Prioritize sustainable savings.

---

# Part 94 — Cost Optimization Gate

## 96. Before Change

Require:

``` text
baseline
SLO
capacity model
failure model
rollback
expected savings
validation plan
```

---

# Part 95 — Savings Verification

## 97. After Change

Compare matched workload periods using the same rates and allocation rules, then reconcile to actual billing after discounts and commitments settle. Report separately the measured bill change, avoided future purchases and freed capacity. If a smaller footprint releases no paid resources, record no realized infrastructure saving.

Subtract incremental downstream spend from recurring Redis savings. For positive net savings, divide one-time migration cost by monthly net savings for simple payback in months. A nonpositive result for net savings has no payback under these assumptions. Restore the prior configuration if latency, errors, recovery or source-load gates fail.

---

# Part 96 — Optimization Regression

## 98. Watch

A cost change can create hidden downstream cost:

``` text
more source DB load
more retries
more network
more incidents
```

Measure total system.

---

# Part 97 — Cost Dashboard

## 99. Suggested Views

``` text
monthly total
cost by environment
cost by application/team
cost by database
logical GB
$/GB
ops
$/million ops
network GB
backup GB
headroom
```

---

# Part 98 — Executive View

## 100. Keep Simple

``` text
cost
growth
unit cost
top drivers
savings delivered
risks
forecast
```

---

# Part 99 — Engineering View

## 101. More Detail

``` text
memory utilization
fragmentation
TTL
key growth
CPU
network
node utilization
replication
backup
```

---

# Part 100 — Showback

## 102. Purpose

Show teams:

``` text
their Redis footprint
growth
unit cost
optimization opportunities
```

without necessarily charging them directly.

---

# Part 101 — Chargeback

## 103. Governance

If chargeback is used, allocation methodology must be:

``` text
documented
consistent
auditable
```

---

# Part 102 — Lab 1: Cost Inventory

## 104. Exercise

Use synthetic data and the same currency and cost basis across rows. The production row uses the section 9 ledger. All prices in this chapter are teaching examples.

| Environment | Nodes | HA | DR | Monthly USD |
| --- | ---: | --- | --- | ---: |
| Development | 3 | No database replication | None | 300 |
| Staging | 3 | Local replication | Restore exercise | 600 |
| Production | 4 | Local replication | Backup restore | 2400 |

Total spend is USD 3,300. Use only the production row for the production unit costs. Record RAM, storage and actual recovery objectives separately. The example does not establish that backup restore meets a particular RTO.

---

# Part 103 — Lab 2: Database Allocation

## 105. Exercise

For each database record:

``` text
allocated memory
used memory
peak
owner
SLO
```

Identify allocation gaps.

---

# Part 104 — Lab 3: Unit Cost

## 106. Exercise

Run section 17 with the production row. Expect USD 20 per logical GB-month and USD 4 per million completed operations. Recalculate with zero operations. Explain why an unavailable ratio should trigger a data-quality review. Reconcile A and B to the production total before comparing them.

---

# Part 105 — Lab 4: TTL Opportunity

## 107. Exercise

Using safe metadata/sampling, identify a test namespace with excessive
retention.

Model memory savings from a shorter business-valid TTL.

---

# Part 106 — Lab 5: Payload Optimization

## 108. Exercise

Compare representative serialized value sizes:

``` text
full object
required fields only
compressed representation
```

Measure memory, network, and client CPU.

---

# Part 107 — Lab 6: Right-Sizing

## 109. Exercise

Given:

``` text
peak memory
growth
failure requirement
```

calculate safe capacity.

Compare with current allocation.

---

# Part 108 — Lab 7: Replication Economics

## 110. Exercise

Model physical capacity for:

``` text
no replica
one replica
multi-region copy
```

Then explain why availability tiers differ in cost.

---

# Part 109 — Lab 8: Auto Tiering / Flex

## 111. Exercise

Compare:

``` text
all-RAM
vs
RAM + flash
```

for the same synthetic dataset and required SLO.

Use actual supported pricing/infrastructure data from your environment.

---

# Part 110 — Lab 9: Network Cost

## 112. Exercise

Estimate monthly data transfer from:

``` text
average response bytes
operations/sec
seconds/month
```

Then identify cross-zone/region portions.

---

# Part 111 — Lab 10: Savings Gate

## 113. Exercise

Evaluate section 33 with the source rate reduced to USD 10 per million additional calls. Net savings become USD 120 per month. A USD 600 migration would take five months to recover. Require source-load, latency and failure tests before approval.

Run subsequent scenarios only in a disposable environment with synthetic traffic, explicit rate and key-count caps, a deadline and a rollback owner. Use a tabletop if isolation or telemetry is unavailable. Stop on unexpected errors, source saturation or an SLO breach.

---

# Part 112 — Failure Scenario 1: Over-Aggressive Right-Sizing

## 114. Test/Tabletop

Reduce modeled capacity below failure headroom.

Show why normal-day utilization alone is insufficient.

---

# Part 113 — Failure Scenario 2: Short TTL Hurts Hit Ratio

## 115. Test

In nonproduction, shorten TTL.

Measure:

``` text
memory saving
hit ratio
source load
latency
```

---

# Part 114 — Failure Scenario 3: Compression CPU Cost

## 116. Test

Compare compressed/uncompressed values.

Measure:

``` text
memory
network
client CPU
P99
```

---

# Part 115 — Failure Scenario 4: Consolidation Noisy Neighbor

## 117. Test/Tabletop

Model two workloads sharing capacity.

Show how one burst can affect another.

---

# Part 116 — Failure Scenario 5: Removed Replica

## 118. Tabletop

Model cost saving from lower replication and the resulting
availability/RPO/RTO change.

Do not change production HA merely for tutorial testing.

---

# Part 117 — Failure Scenario 6: Tiering SLO Regression

## 119. Test

In approved environment, compare cold-data access latency before/after
tiering design.

Reject savings if SLO is violated.

---

# Part 118 — Failure Scenario 7: Cross-Region Cost Spike

## 120. Tabletop

Model application traffic accidentally routed to remote Redis.

Measure:

``` text
latency
GB transfer
cost
```

---

# Part 119 — Failure Scenario 8: Backup Retention Error

## 121. Tabletop

Model backup retention doubling unexpectedly.

Validate anomaly alert.

---

# Part 120 — Failure Scenario 9: Memory Leak / TTL Regression

## 122. Test

Generate bounded synthetic keys without expected TTL.

Detect abnormal memory growth.

---

# Part 121 — Failure Scenario 10: Savings Causes Source Overload

## 123. Test/Tabletop

Reduce cache effectiveness in nonproduction.

Measure increased source requests.

Calculate total-system impact.

---

# Part 122 — Troubleshooting Matrix

## 124. Common Problems

| Symptom | First check |
| --- | --- |
| Spend outpaces traffic | Break down rate, volume and commitments |
| Low utilization | Recalculate failure and maintenance reserves |
| High cost per GB | Check logical denominator, replicas and metadata |
| Network spike | Compare response bytes and billed routes |
| Rising backup bill | Inspect retention, copy count and change rate |
| New workers | Inspect scheduling requests and placement |
| Memory growth with stable traffic | Compare key creation, expiration and payload size |
| Higher source spend | Compare miss volume and retries |
| Tiering increases P99 | Measure working set and SSD saturation |
| Disputed allocation | Reconcile driver totals and unallocated costs |

---

# Part 123 — Runbook 1: Monthly Redis Cost Review

## 125. Procedure

1. collect total cost.
2. compare month over month.
3. compare traffic/data growth.
4. review unit cost.
5. identify top drivers.
6. inspect anomalies.
7. update optimization backlog.
8. update forecast.

---
# Part 124 — Runbook 2: Memory Cost Spike

## 126. Procedure

1. confirm memory growth.
2. identify databases/namespaces.
3. inspect TTL/key count/value size.
4. inspect application releases.
5. classify valid growth vs leak.
6. stop unsafe growth.
7. reclaim safely.
8. update guardrails.

---

# Part 125 — Runbook 3: Database Right-Sizing

## 127. Procedure

1. collect peak resource use.
2. identify SLO/RPO/RTO.
3. calculate failure/growth headroom.
4. model new capacity.
5. test under peak/failure.
6. implement gradually.
7. validate SLO.
8. verify savings.

---

# Part 126 — Runbook 4: Unused Database Decommission

## 128. Procedure

1. identify candidate.
2. find owner.
3. verify traffic/connections/dependencies.
4. preserve backup if required.
5. disable/reroute traffic.
6. observe.
7. delete after approval.
8. verify cost reduction.

---

# Part 127 — Runbook 5: Network Cost Spike

## 129. Procedure

1. identify source/destination.
2. measure GB growth.
3. inspect payload size.
4. inspect zone/region routing.
5. inspect retries.
6. restore locality/reduce payload.
7. validate latency.
8. verify cost reduction.

---

# Part 128 — Runbook 6: Backup Cost Optimization

## 130. Procedure

1. inventory backups.
2. map policy/compliance.
3. inspect frequency/retention.
4. identify stale/duplicate copies.
5. validate RPO/RTO.
6. change policy safely.
7. perform restore test.
8. verify savings.

---

# Part 129 — Runbook 7: Auto Tiering / Flex Evaluation

## 131. Procedure

1. measure dataset/working set.
2. define P95/P99 SLO.
3. model RAM + flash.
4. benchmark representative workload.
5. test failure/recovery.
6. compare equivalent cost.
7. approve only if SLO/resilience pass.
8. verify production economics.

---

# Part 130 — Runbook 8: Cost Anomaly

## 132. Procedure

1. identify cost dimension.
2. identify start time.
3. correlate infrastructure/config/application changes.
4. identify owner.
5. stop unintended growth.
6. remediate root cause.
7. verify spend trend.
8. add anomaly guardrail.

---

# Part 131 — Cost Inventory Template

## 133. Record

``` text
Environment:
Cluster:
Region:
Nodes:
vCPU:
RAM:
Storage:
License:
Network:
Backup:
DR:
Observability:
Monthly cost:
Owner:
```

---

# Part 132 — Database Cost Template

## 134. Record

``` text
Database:
Application:
Owner:
Environment:
Allocated memory:
Used memory:
Peak memory:
Replication:
Persistence:
Backup:
Ops/month:
Network GB/month:
Logical GB:
Estimated monthly allocation:
$/GB:
$/million ops:
```

---

# Part 133 — Optimization Proposal Template

## 135. Record

``` text
Opportunity:
Current cost:
Proposed cost:
Expected monthly savings:
Annualized savings:
Confidence:
Engineering effort:
SLO impact:
RPO/RTO impact:
Failure-capacity impact:
Security impact:
Rollback:
Validation:
Owner:
```

---

# Part 134 — Production Acceptance

## 136. Cost Visibility

-   [ ] total monthly cost known.
-   [ ] cost components documented.
-   [ ] database ownership documented.
-   [ ] environment ownership documented.
-   [ ] shared cost allocation methodology documented.
-   [ ] unit economics calculated.
-   [ ] monthly trend available.

## 137. Capacity / Reliability

-   [ ] peak memory measured.
-   [ ] growth measured.
-   [ ] CPU/network peaks measured.
-   [ ] failure headroom defined.
-   [ ] recovery capacity included.
-   [ ] HA cost explicitly recognized.
-   [ ] DR/Active-Active cost tied to business requirements.

## 138. Optimization

-   [ ] TTL policy reviewed.
-   [ ] stale/unused databases reviewed.
-   [ ] value-size opportunities reviewed.
-   [ ] node/database right-sizing reviewed.
-   [ ] network locality reviewed.
-   [ ] backup retention reviewed.
-   [ ] observability retention/cardinality reviewed.
-   [ ] Auto Tiering/Flex evaluated where relevant.
-   [ ] nonproduction policy reviewed.

## 139. Governance

-   [ ] optimization backlog exists.
-   [ ] savings have owners.
-   [ ] cost anomaly alerts exist.
-   [ ] SLO gate required for savings changes.
-   [ ] rollback required.
-   [ ] post-change savings verification required.
-   [ ] ten failure scenarios completed.
-   [ ] eight runbooks reviewed.
-   [ ] production acceptance completed.

---

# 140. Knowledge Validation

1.  Why is reducing node count not a complete FinOps strategy?
2.  What cost layers can contribute to Redis Enterprise total cost?
3.  Why should every database have an owner?
4.  Why is shared-cluster cost allocation difficult?
5.  What is the difference between allocated and used memory?
6.  Why is unused capacity not automatically waste?
7.  What are examples of true waste?
8.  Why are unit economics useful?
9.  Why should cost comparisons use equivalent reliability requirements?
10. Why is memory a major Redis cost driver?
11. What physical memory overhead exists beyond application values?
12. Why can millions of small keys be expensive?
13. How can TTL policy reduce cost?
14. Why is eviction not a safe substitute for capacity planning?
15. How can a cheaper cache increase total system cost?
16. What inputs belong in database right-sizing?
17. Why must failure headroom be retained?
18. What are the tradeoffs between large nodes and more nodes?
19. Why is replication capacity not simply waste?
20. How do stricter RPO/RTO requirements affect cost?
21. What costs can Active-Active add?
22. Why can client locality improve both latency and cost?
23. What drives backup cost?
24. Why should restore requirements influence backup storage choice?
25. How can observability cardinality increase cost?
26. What determines whether Auto Tiering/Flex is economically suitable?
27. Why should idle databases not be deleted from one quiet metric
    window?
28. What is a cost anomaly?
29. Why must cost savings be verified after implementation?
30. What must pass before Redis FinOps engineering is production-ready?

---

# 141. Hands-On Acceptance Checklist

-   [ ] Built cluster cost inventory.
-   [ ] Built database inventory.
-   [ ] Assigned owners/cost dimensions.
-   [ ] Calculated monthly baseline.
-   [ ] Calculated \$/logical GB.
-   [ ] Calculated \$/million operations.
-   [ ] Reviewed allocated vs peak memory.
-   [ ] Classified headroom vs waste.
-   [ ] Reviewed TTL opportunity.
-   [ ] Reviewed value/payload sizes.
-   [ ] Modeled safe right-sizing.
-   [ ] Modeled replication economics.
-   [ ] Modeled DR/Active-Active economics.
-   [ ] Reviewed cross-zone/region traffic.
-   [ ] Reviewed persistence/storage.
-   [ ] Reviewed backup retention.
-   [ ] Reviewed observability cost.
-   [ ] Evaluated Auto Tiering/Flex where relevant.
-   [ ] Reviewed Kubernetes requests/bin packing where relevant.
-   [ ] Identified unused database candidates.
-   [ ] Built cost anomaly checks.
-   [ ] Built 30/60/90-day forecast.
-   [ ] Built optimization backlog.
-   [ ] Built optimization proposal.
-   [ ] Completed ten failure scenarios.
-   [ ] Completed eight runbooks.
-   [ ] Completed production acceptance.

---

# 142. Cleanup

Stop synthetic traffic. Restore any changed lab TTL, routing and monitoring settings. Remove only exact keys recorded as created by this run in the disposable database, including intentionally persistent test keys. Verify absence and normal source load. Never flush a shared database. Dispose of temporary billing exports under the applicable retention policy and retain sanitized evidence. Confirm that no production capacity or HA controls changed.

---

# 143. Key Takeaways

1.  Redis FinOps must optimize cost while preserving SLO, resilience,
    security, and growth requirements.
2.  Total Redis cost includes more than compute and RAM.
3.  Every database and environment needs ownership for meaningful cost
    governance.
4.  Shared-cluster costs require a documented allocation methodology.
5.  Allocated, used, and peak memory answer different questions.
6.  Reliability, recovery, and growth headroom are economically valuable
    capacity, not automatic waste.
7.  Unit economics such as \$/GB and \$/million operations make
    efficiency trends easier to compare.
8.  Cost comparisons must use equivalent availability, RPO, RTO,
    latency, and security requirements.
9.  Memory efficiency depends on data model, key count, value size, TTL,
    metadata, fragmentation, and buffers.
10. TTL and retention should match business value.
11. Eviction-driven undersizing can shift cost to downstream systems.
12. Cache optimization must consider source-system protection and
    total-system economics.
13. Right-sizing requires peaks, growth, failure headroom, and recovery
    capacity.
14. Newer infrastructure generations can improve price/performance but
    require qualification.
15. Consolidation saves money only when noisy-neighbor, isolation, and
    blast-radius risks remain acceptable.
16. Replication is an intentional cost of availability.
17. DR and Active-Active costs should be tied to explicit business
    continuity requirements.
18. Cross-zone and cross-region traffic can be both a latency and cost
    driver.
19. Persistence and backup economics must be evaluated against RPO/RTO.
20. Cheap backups that cannot meet restore objectives are false savings.
21. Observability cost should be optimized without removing critical
    operational evidence.
22. Auto Tiering/Flex economics depend on working set, flash
    characteristics, and latency SLO.
23. Kubernetes requests and dedicated node pools can create apparent
    idle capacity that may serve reliability goals.
24. Cost anomalies often reveal engineering defects such as TTL
    regressions, retry storms, or routing mistakes.
25. Every savings change requires baseline, SLO gate, capacity model,
    rollback, validation, and post-change cost verification.

---

# 144. References

Use current Redis Enterprise product documentation, deployment-specific
licensing/subscription terms, cloud-provider pricing, Kubernetes
infrastructure pricing, and organizational FinOps policy when
calculating actual savings.

1. [Redis Software database memory limits](https://redis.io/docs/latest/operate/rs/databases/memory-performance/memory-limit/)
2. [Redis Software Flex databases](https://redis.io/docs/latest/operate/rs/flex/)
3. [Planning Active-Active databases](https://redis.io/docs/latest/operate/rs/databases/active-active/planning/)
4. [Redis Software hardware requirements](https://redis.io/docs/latest/operate/rs/installing-upgrading/install/plan-deployment/hardware-requirements/)
5. [Flex and Auto Tiering](https://redis.io/docs/latest/operate/rs/databases/flash/)
6. [Redis resource usage metrics](https://redis.io/docs/latest/operate/rs/references/metrics/resource-usage/)
7. [Redis TTL](https://redis.io/docs/latest/commands/ttl/)
8. [Redis MEMORY USAGE](https://redis.io/docs/latest/commands/memory-usage/)
9. [Kubernetes resource requests and limits](https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/)
10. [FinOps Foundation allocation](https://www.finops.org/framework/capabilities/allocation/)
11. [FinOps Foundation unit economics](https://www.finops.org/framework/capabilities/unit-economics/)

---

[Previous chapter — Shard placement and resharding](72-redis-enterprise-shard-rebalancing-resharding-placement-operations.md)

# Next Chapter

[Chapter 74 — Redis Enterprise Configuration Drift, Compliance & Audit Automation](74-redis-enterprise-configuration-drift-compliance-audit-automation.md)

Chapter 74 will focus on desired-state configuration,
cluster/database/client/security baselines, GitOps and IaC, drift
detection, policy-as-code, privileged changes, evidence collection,
secrets and certificate compliance, backup/DR compliance, Kubernetes
configuration drift, exception handling, remediation safety, audit
reporting, automated controls, failure scenarios, runbooks, and
production acceptance.
