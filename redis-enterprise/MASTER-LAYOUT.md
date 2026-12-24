# Redis Enterprise curriculum

[Start here](README.md) · [Validation status](STATUS.md) · [Audit results](REVIEW.md)

All 80 chapters have received static review. The status column covers the written material. Live exercises and operational sign-off require separate evidence.

## Part 1 — Foundations & Architecture

| # | Tutorial | Status |
|---|---|---|
| 01 | [Redis Enterprise Fundamentals & Architecture](01-redis-enterprise-fundamentals-architecture.md) | Reviewed |
| 02 | [Connecting to Redis Enterprise: Clients, Endpoints, TLS & Connection Management](02-connecting-to-redis-enterprise-clients-endpoints-tls-connection-management.md) | Reviewed |
| 03 | [Redis Data Types, Key Design & Memory-Aware Data Modeling](03-redis-data-types-key-design-memory-aware-data-modeling.md) | Reviewed |
| 04 | [Redis Commands, Command Semantics & Safe Operations](04-redis-commands-command-semantics-safe-operations.md) | Reviewed |
| 05 | [Redis Enterprise Databases, Endpoints & Configuration](05-redis-enterprise-databases-endpoints-configuration.md) | Reviewed |
| 06 | [Redis Enterprise Nodes, Shards, Proxies & Placement](06-redis-enterprise-nodes-shards-proxies-placement.md) | Reviewed |
| 07 | [Hash Slots, Key Distribution & Sharding Internals](07-hash-slots-key-distribution-sharding-internals.md) | Reviewed |
| 08 | [Replication Architecture & Primary/Replica Behavior](08-replication-architecture-primary-replica-behavior.md) | Reviewed |
| 09 | [Redis Enterprise Administration Interfaces: UI, `rladmin` & REST API](09-redis-enterprise-administration-interfaces-ui-rladmin-rest-api.md) | Reviewed |
| 10 | [Architecture Inspection & Foundation Acceptance Lab](10-architecture-inspection-foundation-acceptance-lab.md) | Reviewed |

## Part 2 — Caching & Application Engineering

| # | Tutorial | Status |
|---|---|---|
| 11 | [TTL, Expiration & Cache Freshness Engineering](11-ttl-expiration-cache-freshness-engineering.md) | Reviewed |
| 12 | [Cache-Aside Pattern](12-cache-aside-pattern.md) | Reviewed |
| 13 | [Cache Updates, Invalidation & Consistency](13-cache-updates-invalidation-consistency.md) | Reviewed |
| 14 | [Write-Through, Write-Behind & Read-Through Patterns](14-write-through-write-behind-read-through-patterns.md) | Reviewed |
| 15 | [Cache Stampede, Thundering Herd & Source Protection](15-cache-stampede-thundering-herd-source-protection.md) | Reviewed |
| 16 | [Cache Warming, Refresh-Ahead & Cold-Start Engineering](16-cache-warming-refresh-ahead-cold-start-engineering.md) | Reviewed |
| 17 | [Redis Eviction Policies, Memory Pressure & Cache Survival Engineering](17-redis-eviction-policies-memory-pressure-cache-survival-engineering.md) | Reviewed |
| 18 | [Redis Hot Keys, Big Keys & Workload Skew Engineering](18-redis-hot-keys-big-keys-workload-skew-engineering.md) | Reviewed |
| 19 | [Redis TTL Strategy, Expiration Engineering & Data Freshness](19-redis-ttl-strategy-expiration-engineering-data-freshness.md) | Reviewed |
| 20 | [Redis Cache Invalidation, Consistency & Change Propagation](20-redis-cache-invalidation-consistency-change-propagation.md) | Reviewed |

## Part 3 — Application Reliability & Command Engineering

| # | Tutorial | Status |
|---|---|---|
| 21 | [Redis Pipelining, Batching & Round-Trip Optimization](21-redis-pipelining-batching-round-trip-optimization.md) | Reviewed |
| 22 | [Redis Transactions, WATCH & Atomic Update Patterns](22-redis-transactions-watch-atomic-update-patterns.md) | Reviewed |
| 23 | [Redis Lua Scripting & Server-Side Atomic Logic](23-redis-lua-scripting-server-side-atomic-logic.md) | Reviewed |
| 24 | [Redis Distributed Locks, Leases & Coordination Patterns](24-redis-distributed-locks-leases-coordination-patterns.md) | Reviewed |
| 25 | [Redis Rate Limiting, Quotas & Traffic Protection](25-redis-rate-limiting-quotas-traffic-protection.md) | Reviewed |
| 26 | [Redis Connection Management, Pooling & Client Reliability](26-redis-connection-management-pooling-client-reliability.md) | Reviewed |
| 27 | [Redis Pipelining, Batching & High-Throughput Command Engineering](27-redis-pipelining-batching-high-throughput-command-engineering.md) | Reviewed |
| 28 | [Redis Serialization, Compression & Value-Size Engineering](28-redis-serialization-compression-value-size-engineering.md) | Reviewed |
| 29 | [Redis Key Naming, Namespaces & Keyspace Design](29-redis-key-naming-namespaces-keyspace-design.md) | Reviewed |
| 30 | [Redis Multi-Tenancy, Isolation & Noisy-Neighbor Engineering](30-redis-multi-tenancy-isolation-noisy-neighbor-engineering.md) | Reviewed |


## Part 4 — Messaging, Persistence, HA & Geo

| # | Tutorial | Status |
|---|---|---|
| 31 | [Redis Pub/Sub, Messaging & Real-Time Event Delivery](31-redis-pubsub-messaging-real-time-event-delivery.md) | Reviewed |
| 32 | [Redis Streams, Consumer Groups & Durable Event Processing](32-redis-streams-consumer-groups-durable-event-processing.md) | Reviewed |
| 33 | [Redis Streams Reliability, Retry, DLQ & Recovery Engineering](33-redis-streams-reliability-retry-dlq-recovery-engineering.md) | Reviewed |
| 34 | [Redis Persistence: RDB, AOF & Durability Engineering](34-redis-persistence-rdb-aof-durability-engineering.md) | Reviewed |
| 35 | [Redis Replication, High Availability & Failover Engineering](35-redis-replication-high-availability-failover-engineering.md) | Reviewed |
| 36 | [Redis Backup, Restore & Disaster Recovery Engineering](36-redis-backup-restore-disaster-recovery-engineering.md) | Reviewed |
| 37 | [Redis Enterprise Active-Active, Geo-Distribution & Multi-Region Engineering](37-redis-enterprise-active-active-geo-distribution-multi-region-engineering.md) | Reviewed |

## Part 5 — Security

| # | Tutorial | Status |
|---|---|---|
| 38 | [Redis Enterprise Security, Authentication, Authorization & TLS Engineering](38-redis-enterprise-security-authentication-authorization-tls-engineering.md) | Reviewed |

## Part 6 — Observability, Reliability, Change & Governance

| # | Tutorial | Status |
|---|---|---|
| 39 | [Redis Enterprise Observability, Metrics, Alerting & SLO Engineering](39-redis-enterprise-observability-metrics-alerting-slo-engineering.md) | Reviewed |
| 40 | [Redis Enterprise Performance Troubleshooting & Production Incident Engineering](40-redis-enterprise-performance-troubleshooting-production-incident-engineering.md) | Reviewed |
| 41 | [Redis Enterprise Capacity Planning, Scaling & Resource Engineering](41-redis-enterprise-capacity-planning-scaling-resource-engineering.md) | Reviewed |
| 42 | [Redis Enterprise Upgrades, Maintenance & Change Engineering](42-redis-enterprise-upgrades-maintenance-change-engineering.md) | Reviewed |
| 43 | [Redis Enterprise Automation, APIs, CLI & Infrastructure-as-Code Engineering](43-redis-enterprise-automation-api-cli-iac-engineering.md) | Reviewed |
| 44 | [Redis Enterprise Governance, Standards & Operational Readiness Engineering](44-redis-enterprise-governance-standards-operational-readiness-engineering.md) | Reviewed |

## Part 7 — Platform, Cloud & Database Service Operations

| # | Tutorial | Status |
|---|---|---|
| 45 | [Redis Enterprise Kubernetes Operations, Scheduling & Platform Engineering](45-redis-enterprise-kubernetes-operations-scheduling-platform-engineering.md) | Reviewed |
| 46 | [Redis Enterprise Cloud Infrastructure, Networking & Storage Engineering](46-redis-enterprise-cloud-infrastructure-networking-storage-engineering.md) | Reviewed |
| 47 | [Redis Enterprise Database Lifecycle, Provisioning & Configuration Engineering](47-redis-enterprise-database-lifecycle-provisioning-configuration-engineering.md) | Reviewed |

## Part 8 — Production Operations

| # | Tutorial | Status |
|---|---|---|
| 48 | [Redis Enterprise Production Readiness, Operational Acceptance & Go-Live Engineering](48-redis-enterprise-production-readiness-operational-acceptance-go-live-engineering.md) | Reviewed |
| 49 | [Redis Enterprise Incident Management, RCA & Corrective Action Engineering](49-redis-enterprise-incident-management-rca-corrective-action-engineering.md) | Reviewed |
| 50 | [Redis Enterprise SRE Runbooks, Day-2 Operations & Production Operations Handbook](50-redis-enterprise-sre-runbooks-day2-production-operations-handbook.md) | Reviewed |

## Part 9 — Integrated Project

| # | Tutorial | Status |
|---|---|---|
| 51 | [Redis Enterprise End-to-End Production Engineering Project](51-redis-enterprise-end-to-end-production-engineering-project.md) | Reviewed |

## Part 10 — Migration, Data Services & Advanced Capabilities

| # | Tutorial | Status |
|---|---|---|
| 52 | [Redis Enterprise Data Migration, Import/Export & Cutover Engineering](52-redis-enterprise-data-migration-import-export-cutover-engineering.md) | Reviewed |
| 53 | [Redis Enterprise Client SDK Compatibility & Application Integration Engineering](53-redis-enterprise-client-sdk-compatibility-application-integration-engineering.md) | Reviewed |
| 54 | [Redis Enterprise Benchmarking, Load Testing & Performance Qualification Engineering](54-redis-enterprise-benchmarking-load-testing-performance-qualification-engineering.md) | Reviewed |
| 55 | [Redis Enterprise RedisJSON Data Modeling & Document Engineering](55-redis-enterprise-redisjson-data-modeling-document-engineering.md) | Reviewed |
| 56 | [Redis Enterprise Search & Query Architecture, Indexing & Operations](56-redis-enterprise-search-query-architecture-indexing-operations.md) | Reviewed |
| 57 | [Redis Enterprise Vector Search, Embeddings & Semantic Retrieval Engineering](57-redis-enterprise-vector-search-embeddings-semantic-retrieval-engineering.md) | Reviewed |
| 58 | [Redis Enterprise Vector Search Performance, Capacity & Retrieval Quality Engineering](58-redis-enterprise-vector-search-performance-capacity-retrieval-quality-engineering.md) | Reviewed |
| 59 | [Redis Enterprise Modules / Capabilities Lifecycle & Compatibility Engineering](59-redis-enterprise-modules-capabilities-lifecycle-compatibility-engineering.md) | Reviewed |
| 60 | [Redis Enterprise Auto Tiering / Flex Architecture & Operations](60-redis-enterprise-auto-tiering-flex-architecture-operations.md) | Reviewed |

## Part 11 — Advanced Kubernetes, Active-Active & Platform Engineering

| # | Tutorial | Status |
|---|---|---|
| 61 | [Redis Enterprise Kubernetes Operator Architecture & Reconciliation](61-redis-enterprise-kubernetes-operator-architecture-reconciliation.md) | Reviewed |
| 62 | [Redis Enterprise REC, REDB, RERC & REAADB Resource Administration](62-redis-enterprise-rec-redb-rerc-reaadb-resource-administration.md) | Reviewed |
| 63 | [Redis Enterprise Kubernetes Storage, Networking & Failure Engineering](63-redis-enterprise-kubernetes-storage-networking-failure-engineering.md) | Reviewed |
| 64 | [Redis Enterprise Kubernetes Upgrade, Backup & Recovery Operations](64-redis-enterprise-kubernetes-upgrade-backup-recovery-operations.md) | Reviewed |
| 65 | [Redis Enterprise Active-Active CRDT Semantics & Conflict Engineering](65-redis-enterprise-active-active-crdt-semantics-conflict-engineering.md) | Reviewed |
| 66 | [Redis Enterprise Active-Active Operations, Monitoring & Failure Recovery](66-redis-enterprise-active-active-operations-monitoring-failure-recovery.md) | Reviewed |
| 67 | [Redis Enterprise Active-Active Regional Cutover, Rejoin & Failback Engineering](67-redis-enterprise-active-active-regional-cutover-rejoin-failback-engineering.md) | Reviewed |
| 68 | [Redis Enterprise Multi-Cluster / Multi-Environment Platform Standards](68-redis-enterprise-multi-cluster-multi-environment-platform-standards.md) | Reviewed |

## Part 12 — Advanced Operations, FinOps & Resilience

| # | Tutorial | Status |
|---|---|---|
| 69 | [Redis Enterprise Advanced Memory Forensics, Fragmentation & Allocator Engineering](69-redis-enterprise-advanced-memory-forensics-fragmentation-allocator-engineering.md) | Reviewed |
| 70 | [Redis Enterprise Command Complexity, SLOWLOG & Latency Forensics](70-redis-enterprise-command-complexity-slowlog-latency-forensics.md) | Reviewed |
| 71 | [Redis Enterprise Proxy, Endpoint & Network Path Troubleshooting Engineering](71-redis-enterprise-proxy-endpoint-network-path-troubleshooting-engineering.md) | Reviewed |
| 72 | [Redis Enterprise Shard Rebalancing, Resharding & Placement Operations](72-redis-enterprise-shard-rebalancing-resharding-placement-operations.md) | Reviewed |
| 73 | [Redis Enterprise Cost Optimization & FinOps Engineering](73-redis-enterprise-cost-optimization-finops-engineering.md) | Reviewed |
| 74 | [Redis Enterprise Configuration Drift, Compliance & Audit Automation](74-redis-enterprise-configuration-drift-compliance-audit-automation.md) | Reviewed |
| 75 | [Redis Enterprise Business Continuity, Regional DR & Failback Project](75-redis-enterprise-business-continuity-regional-dr-failback-project.md) | Reviewed |

## Part 13 — Production Projects & Final Acceptance

| # | Tutorial | Status |
|---|---|---|
| 76 | [Redis Enterprise Performance & Capacity Engineering Project](76-redis-enterprise-performance-capacity-engineering-project.md) | Reviewed |
| 77 | [Redis Enterprise Security Hardening & Credential-Rotation Project](77-redis-enterprise-security-hardening-credential-rotation-project.md) | Reviewed |
| 78 | [Redis Enterprise Kubernetes Production Operations Project](78-redis-enterprise-kubernetes-production-operations-project.md) | Reviewed |
| 79 | [Redis Enterprise Incident, Recovery & Resilience Game-Day Project](79-redis-enterprise-incident-recovery-resilience-game-day-project.md) | Reviewed |
| 80 | [Redis Enterprise Final Production Readiness & Acceptance Project](80-redis-enterprise-final-production-readiness-acceptance-project.md) | Reviewed |
