# Redis Enterprise Production Engineering

[Start Chapter 01](01-redis-enterprise-fundamentals-architecture.md) · [All 80 chapters](MASTER-LAYOUT.md) · [Validation status](STATUS.md) · [Audit results](REVIEW.md)

Follow a request from the client to a Redis shard, measure how the service behaves under load and decide what evidence you need before launch. The final project brings capacity, recovery, security and on-call ownership into one readiness review.

## Choose a starting point

| Goal | Start here | What to produce |
| --- | --- | --- |
| Understand the architecture | [Chapter 01](01-redis-enterprise-fundamentals-architecture.md) | A map of clients, endpoints, nodes and replicas |
| Design a cache | [Chapter 11](11-ttl-expiration-cache-freshness-engineering.md) | A freshness and source-protection plan |
| Review application reliability | [Chapter 21](21-redis-pipelining-batching-round-trip-optimization.md) | A bounded batching and retry policy |
| Choose delivery and recovery semantics | [Chapter 31](31-redis-pubsub-messaging-real-time-event-delivery.md) | A decision on messaging and durability |
| Operate a service | [Chapter 39](39-redis-enterprise-observability-metrics-alerting-slo-engineering.md) | A monitoring baseline and incident runbook |
| Plan migrations and advanced workloads | [Chapter 52](52-redis-enterprise-data-migration-import-export-cutover-engineering.md) | A compatibility and cutover plan |
| Manage Kubernetes and Active-Active | [Chapter 61](61-redis-enterprise-kubernetes-operator-architecture-reconciliation.md) | A resource ownership and recovery map |
| Diagnose production bottlenecks | [Chapter 69](69-redis-enterprise-advanced-memory-forensics-fragmentation-allocator-engineering.md) | A measured capacity and cost proposal |
| Prepare for launch | [Chapter 76](76-redis-enterprise-performance-capacity-engineering-project.md) | A go/no-go review with test evidence |

## Before a lab

Start with the offline examples. For live work, match the Redis Software, database, client and Operator versions to the exercise. Use a dedicated disposable target, synthetic records, scoped credentials and verified TLS. Follow each chapter's prerequisites. A key prefix alone cannot isolate load or failures.

Record the target, baseline, stop conditions and recovery owner. Stop if the destination is uncertain or impact escapes the lab. Remove only verified test resources. Keep credentials and customer data out of evidence.

## What completion means

All 80 chapters have received static review. Live Redis, Kubernetes and disaster recovery acceptance remains environment-specific. Record unverified controls as UNKNOWN in the final project. The [review](REVIEW.md) explains which checks you can reproduce offline.
