# Redis Enterprise repository audit

[Start here](README.md) · [Curriculum](MASTER-LAYOUT.md) · [Status](STATUS.md)

The 2026-12-23 audit covers the Redis Enterprise track in PR #52. It follows the chapter reviews through commit `13e22d5`. Previous notes used retired chapter names and described an earlier 36-tutorial sequence.

## What changed

| Finding | Resolution |
| --- | --- |
| The master layout listed titles without links. Some chapter headers used different part numbers. | Linked the exact filenames and aligned chapter titles, status and all 13 part assignments with the curriculum. |
| 26 chapters lacked a link to the preceding chapter and nine lacked a link to the following chapter. | Added a navigation row to every chapter and linked plain-text next-chapter headings. |
| Several subjects recur at different depths. | Added paired reading guidance for 11 and 19 (TTL), 13 and 20 (invalidation), and 21 and 27 (batching). |
| The old validator attempted to load a retired Chapter 06 file. | Updated it to audit the current inventory and optionally execute the Chapter 12 in-memory simulation. |
| Some warnings displayed whole-database flush commands as copyable examples. | Moved the warnings into prose. Review target identity and ownership before any cleanup. |

## Verification record

- Verified 80 sequential chapter files, 8,445 numbered sections, all master entries, both directions of adjacent navigation and the local section links. Checked that each chapter has references.
- Compiled 127 Python examples, checked 409 Bash blocks with Bash syntax mode, and parsed 20 JSON and 12 YAML blocks. Syntax checks cannot establish runtime behavior.
- Ran the Chapter 12 offline lab, including the eight-worker burst, source coalescing, failed reads and writes, malformed cache entries and invalidation failure.
- Checked 1,377 external references across all 80 chapters on 2026-12-23. Four Redis FAQs returned gateway errors. Chapters 05, 07 and 08 now cite the corresponding Redis documentation directly. Chapters 15, 45 and 46 use current Microsoft, AWS, Redis and Google Cloud URLs. That pass left 1,371 references to 427 distinct destinations. The technical review below added nine citations to the same source set, bringing the chapter total to 1,380. This check covered destination availability and the SQLite section anchor. It did not reassess every technical claim.
- Built a strict Material for MkDocs preview with 80 chapters and four guide pages. Checked rendered local links and anchors separately from the Markdown checks.

## Technical reference checks

On 2026-12-23 we compared selected technical claims in all 80 chapters with the cited documentation. Each row records one check that readers can repeat. The sources describe product behavior. Lab parameters, capacity margins, acceptance criteria and escalation rules are teaching examples or operational recommendations unless explicitly attributed.

- Chapters 06 and 71 explain why an all-nodes proxy policy blocks conversion to a quorum-only node.
- Chapter 11 links directly to the Active-Active expiry rule.
- Chapters 37 and 39 now flag conflicting syncer codes in two Redis publications. Chapter 66 explains how to confirm the mapping.
- Chapters 45 and 78 account for unavailable pods when evaluating a disruption budget.

This is a sample across all chapters. Individual claims outside these checks, code execution and compatibility with a specific installation require separate verification.

| Chapter | Technical check | Official source |
| --- | --- | --- |
| [01](01-redis-enterprise-fundamentals-architecture.md) | Quorum-only nodes vote but host neither shards nor endpoints. | [quorum nodes](https://redis.io/docs/latest/operate/rs/clusters/quorum-node/) |
| [02](02-connecting-to-redis-enterprise-clients-endpoints-tls-connection-management.md) | The redis-cli TLS option enables encryption and the CA file supplies trusted roots. | [cli](https://redis.io/docs/latest/develop/tools/cli/) |
| [03](03-redis-data-types-key-design-memory-aware-data-modeling.md) | Hash field expiry with HEXPIRE requires Redis 7.4 or later. | [HEXPIRE](https://redis.io/docs/latest/commands/hexpire/) |
| [04](04-redis-commands-command-semantics-safe-operations.md) | UNLINK removes a key before background memory reclamation completes. | [UNLINK](https://redis.io/docs/latest/commands/unlink/) |
| [05](05-redis-enterprise-databases-endpoints-configuration.md) | Once clustered, a database can grow to a multiple of its shard count but cannot shrink in place. | [clustering](https://redis.io/docs/latest/operate/rs/databases/durability-ha/clustering/) |
| [06](06-redis-enterprise-nodes-shards-proxies-placement.md) | A database can bind a single proxy, proxies on primary-hosting nodes or proxies on all nodes. | [proxy policy](https://redis.io/docs/latest/operate/rs/databases/configure/proxy-policy/) |
| [07](07-hash-slots-key-distribution-sharding-internals.md) | The Redis OSS Cluster model uses 16,384 slots. Verify the actual deployment’s hashing policy. | [cluster spec](https://redis.io/docs/latest/operate/oss_and_stack/reference/cluster-spec/) |
| [08](08-replication-architecture-primary-replica-behavior.md) | WAIT covers prior writes on the same connection and returns an acknowledgement count. | [WAIT](https://redis.io/docs/latest/commands/wait/) |
| [09](09-redis-enterprise-administration-interfaces-ui-rladmin-rest-api.md) | The Redis Software REST API uses port 9443 by default. | [quick start](https://redis.io/docs/latest/operate/rs/references/rest-api/quick-start/) |
| [10](10-architecture-inspection-foundation-acceptance-lab.md) | Primary and replica placement must use different nodes even without rack-zone awareness. | [rack zone awareness](https://redis.io/docs/latest/operate/rs/clusters/configure/rack-zone-awareness/) |
| [11](11-ttl-expiration-cache-freshness-engineering.md) | Replacing a value with plain SET clears its expiry. Incrementing a counter preserves it. | [EXPIRE](https://redis.io/docs/latest/commands/expire/) |
| [12](12-cache-aside-pattern.md) | A cache-aside miss reads the source and fills the cache. | [cache aside](https://redis.io/docs/latest/develop/use-cases/cache-aside/) |
| [13](13-cache-updates-invalidation-consistency.md) | Source updates precede cache invalidation. The durable outbox is an additional application control. | [cache aside](https://redis.io/docs/latest/develop/use-cases/cache-aside/) |
| [14](14-write-through-write-behind-read-through-patterns.md) | XACK removes a pending delivery. The application must separately establish that its downstream transaction committed. | [XACK](https://redis.io/docs/latest/commands/xack/) |
| [15](15-cache-stampede-thundering-herd-source-protection.md) | A unique owner token and SET with NX and PX acquire a time-limited lease. | [distributed locks](https://redis.io/docs/latest/develop/clients/patterns/distributed-locks/) |
| [16](16-cache-warming-refresh-ahead-cold-start-engineering.md) | NX restricts the fill to a missing key. It does not compare source revisions. | [SET](https://redis.io/docs/latest/commands/set/) |
| [17](17-redis-eviction-policies-memory-pressure-cache-survival-engineering.md) | LRM tracks modifications rather than reads and was introduced in Redis 8.6. | [eviction](https://redis.io/docs/latest/develop/reference/eviction/) |
| [18](18-redis-hot-keys-big-keys-workload-skew-engineering.md) | The redis-cli hot-key scan needs an LFU policy. | [cli](https://redis.io/docs/latest/develop/tools/cli/) |
| [19](19-redis-ttl-strategy-expiration-engineering-data-freshness.md) | KEEPTTL preserves the previous expiry on replacement. | [SET](https://redis.io/docs/latest/commands/set/) |
| [20](20-redis-cache-invalidation-consistency-change-propagation.md) | A SCAN iteration may repeat keys. COUNT is a hint. | [SCAN](https://redis.io/docs/latest/commands/scan/) |
| [21](21-redis-pipelining-batching-round-trip-optimization.md) | Pipelining reduces round trips by sending commands before reading individual replies. | [pipelining](https://redis.io/docs/latest/develop/using-commands/pipelining/) |
| [22](22-redis-transactions-watch-atomic-update-patterns.md) | Redis transactions do not roll back completed commands after a runtime error. | [transactions](https://redis.io/docs/latest/develop/using-commands/transactions/) |
| [23](23-redis-lua-scripting-server-side-atomic-logic.md) | Lua scripts execute atomically and block other work on the executing server. | [eval intro](https://redis.io/docs/latest/develop/programmability/eval-intro/) |
| [24](24-redis-distributed-locks-leases-coordination-patterns.md) | Lease release must compare the stored owner token before deleting the key. | [distributed locks](https://redis.io/docs/latest/develop/clients/patterns/distributed-locks/) |
| [25](25-redis-rate-limiting-quotas-traffic-protection.md) | ZREMRANGEBYSCORE includes the cutoff by default, leaving the window open at its lower boundary. | [ZREMRANGEBYSCORE](https://redis.io/docs/latest/commands/zremrangebyscore/) |
| [26](26-redis-connection-management-pooling-client-reliability.md) | A regular redis-py pipeline uses a transaction unless explicitly disabled. | [redis-py pipelines](https://redis.io/docs/latest/develop/clients/redis-py/transpipe/) |
| [27](27-redis-pipelining-batching-high-throughput-command-engineering.md) | Passing transaction=False separates batching from MULTI/EXEC in the regular client. | [redis-py pipelines](https://redis.io/docs/latest/develop/clients/redis-py/transpipe/) |
| [28](28-redis-serialization-compression-value-size-engineering.md) | STRLEN returns zero for a missing key as well as an empty string. | [STRLEN](https://redis.io/docs/latest/commands/strlen/) |
| [29](29-redis-key-naming-namespaces-keyspace-design.md) | SCAN consumers must tolerate duplicate observations. | [SCAN](https://redis.io/docs/latest/commands/scan/) |
| [30](30-redis-multi-tenancy-isolation-noisy-neighbor-engineering.md) | Redis OSS Cluster supports only logical database zero. | [SELECT](https://redis.io/docs/latest/commands/select/) |
| [31](31-redis-pubsub-messaging-real-time-event-delivery.md) | Pub/Sub delivers at most once per matching subscription. | [pubsub](https://redis.io/docs/latest/develop/pubsub/) |
| [32](32-redis-streams-consumer-groups-durable-event-processing.md) | Consumer group reads normally track unacknowledged entries in the pending entries list. | [XREADGROUP](https://redis.io/docs/latest/commands/xreadgroup/) |
| [33](33-redis-streams-reliability-retry-dlq-recovery-engineering.md) | XAUTOCLAIM scans a bounded portion of pending entries and returns a continuation cursor. | [XAUTOCLAIM](https://redis.io/docs/latest/commands/xautoclaim/) |
| [34](34-redis-persistence-rdb-aof-durability-engineering.md) | Standard snapshot intervals are one, six or twelve hours. AOF has different sync policies. | [database persistence](https://redis.io/docs/latest/operate/rs/databases/configure/database-persistence/) |
| [35](35-redis-replication-high-availability-failover-engineering.md) | Asynchronous replication leaves a window for acknowledged write loss. | [replication](https://redis.io/docs/latest/operate/oss_and_stack/management/replication/) |
| [36](36-redis-backup-restore-disaster-recovery-engineering.md) | Standard import erases existing destination data. | [import data](https://redis.io/docs/latest/operate/rs/databases/import-export/import-data/) |
| [37](37-redis-enterprise-active-active-geo-distribution-multi-region-engineering.md) | Syncer connectivity is separate from lag and synchronization status. | [Prometheus v2](https://redis.io/docs/latest/operate/rs/references/metrics/prometheus-metrics-v2/) |
| [38](38-redis-enterprise-security-authentication-authorization-tls-engineering.md) | ACLs can restrict keys by pattern. Pub/Sub channels have separate rules. | [redis acl overview](https://redis.io/docs/latest/operate/rs/security/access-control/redis-acl-overview/) |
| [39](39-redis-enterprise-observability-metrics-alerting-slo-engineering.md) | The monitoring v2 scrape path is /v2 on port 8070. | [Monitoring v2](https://redis.io/docs/latest/operate/rs/monitoring/metrics_stream_engine/) |
| [40](40-redis-enterprise-performance-troubleshooting-production-incident-engineering.md) | Slow log execution time excludes communication with clients. | [SLOWLOG GET](https://redis.io/docs/latest/commands/slowlog-get/) |
| [41](41-redis-enterprise-capacity-planning-scaling-resource-engineering.md) | The database memory limit includes primary and replica shards. | [memory limit](https://redis.io/docs/latest/operate/rs/databases/memory-performance/memory-limit/) |
| [42](42-redis-enterprise-upgrades-maintenance-change-engineering.md) | A rolling cluster upgrade adds updated nodes in stages. | [upgrade cluster](https://redis.io/docs/latest/operate/rs/installing-upgrading/upgrading/upgrade-cluster/) |
| [43](43-redis-enterprise-automation-api-cli-iac-engineering.md) | Cluster management uses the management API on port 9443 by default. | [quick start](https://redis.io/docs/latest/operate/rs/references/rest-api/quick-start/) |
| [44](44-redis-enterprise-governance-standards-operational-readiness-engineering.md) | Promotion restores service after primary failure. It does not undo a replicated application error. | [replication](https://redis.io/docs/latest/operate/rs/databases/durability-ha/replication/) |
| [45](45-redis-enterprise-kubernetes-operations-scheduling-platform-engineering.md) | A disruption budget limits voluntary evictions and cannot prevent a node crash. | [Kubernetes disruptions](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/) |
| [46](46-redis-enterprise-cloud-infrastructure-networking-storage-engineering.md) | Rack-zone IDs map nodes to physical or logical failure domains. | [rack zone awareness](https://redis.io/docs/latest/operate/rs/clusters/configure/rack-zone-awareness/) |
| [47](47-redis-enterprise-database-lifecycle-provisioning-configuration-engineering.md) | A replicated database limit covers both copies. | [memory limit](https://redis.io/docs/latest/operate/rs/databases/memory-performance/memory-limit/) |
| [48](48-redis-enterprise-production-readiness-operational-acceptance-go-live-engineering.md) | Import erases the target. Validate recovery on an isolated destination. | [import data](https://redis.io/docs/latest/operate/rs/databases/import-export/import-data/) |
| [49](49-redis-enterprise-incident-management-rca-corrective-action-engineering.md) | A support package contains cluster configuration and logs. | [creating support package](https://redis.io/docs/latest/operate/rs/installing-upgrading/creating-support-package/) |
| [50](50-redis-enterprise-sre-runbooks-day2-production-operations-handbook.md) | A restore runbook must account for destructive replacement during standard import. | [import data](https://redis.io/docs/latest/operate/rs/databases/import-export/import-data/) |
| [51](51-redis-enterprise-end-to-end-production-engineering-project.md) | Acknowledgement removes pending work for the named consumer group. | [XACK](https://redis.io/docs/latest/commands/xack/) |
| [52](52-redis-enterprise-data-migration-import-export-cutover-engineering.md) | PTTL returns remaining milliseconds, −1 for no expiry and −2 for an absent key. | [PTTL](https://redis.io/docs/latest/commands/pttl/) |
| [53](53-redis-enterprise-client-sdk-compatibility-application-integration-engineering.md) | Ordinary redis-py pipelines default to transactional execution. | [redis-py pipelines](https://redis.io/docs/latest/develop/clients/redis-py/transpipe/) |
| [54](54-redis-enterprise-benchmarking-load-testing-performance-qualification-engineering.md) | The benchmark pipeline depth is one unless changed with -P. | [benchmarks](https://redis.io/docs/latest/operate/oss_and_stack/management/optimization/benchmarks/) |
| [55](55-redis-enterprise-redisjson-data-modeling-document-engineering.md) | JSON.SET with NX requires a missing path. | [JSON.SET](https://redis.io/docs/latest/commands/json.set/) |
| [56](56-redis-enterprise-search-query-architecture-indexing-operations.md) | FT.SEARCH LIMIT takes a zero-based offset and a row count. | [FT.SEARCH](https://redis.io/docs/latest/commands/ft.search/) |
| [57](57-redis-enterprise-vector-search-embeddings-semantic-retrieval-engineering.md) | L2 is squared Euclidean distance. Smaller scores indicate closer matches. | [vectors](https://redis.io/docs/latest/develop/ai/search-and-query/vectors/) |
| [58](58-redis-enterprise-vector-search-performance-capacity-retrieval-quality-engineering.md) | FLAT prioritizes accuracy and can provide an exact reference on the same eligible corpus. | [vectors](https://redis.io/docs/latest/develop/ai/search-and-query/vectors/) |
| [59](59-redis-enterprise-modules-capabilities-lifecycle-compatibility-engineering.md) | Redis 8 bundled capabilities follow the engine version and lifecycle. | [modules lifecycle](https://redis.io/docs/latest/operate/rs/installing-upgrading/modules-lifecycle/) |
| [60](60-redis-enterprise-auto-tiering-flex-architecture-operations.md) | Search on Flex requires a new database and supports HNSW with FLOAT32 or FLOAT16 in the documented preview. | [search](https://redis.io/docs/latest/operate/rs/flex/search/) |
| [61](61-redis-enterprise-kubernetes-operator-architecture-reconciliation.md) | The Operator reconciles actual resources with the declared custom resource state. | [architecture](https://redis.io/docs/latest/operate/kubernetes/architecture/) |
| [62](62-redis-enterprise-rec-redb-rerc-reaadb-resource-administration.md) | An RERC can represent a local or remote participating cluster. | [redis_enterprise_remote_cluster_api](https://redis.io/docs/latest/operate/kubernetes/reference/api/redis_enterprise_remote_cluster_api/) |
| [63](63-redis-enterprise-kubernetes-storage-networking-failure-engineering.md) | The storage class identifies how persistent storage is provisioned. | [persistent volumes](https://redis.io/docs/latest/operate/kubernetes/recommendations/persistent-volumes/) |
| [64](64-redis-enterprise-kubernetes-upgrade-backup-recovery-operations.md) | Upgrade the Operator, then the REC, then the database versions. | [upgrade](https://redis.io/docs/latest/operate/kubernetes/upgrade/) |
| [65](65-redis-enterprise-active-active-crdt-semantics-conflict-engineering.md) | Concurrent expiry extensions preserve the longer deadline. | [develop for aa](https://redis.io/docs/latest/operate/rs/databases/active-active/develop/develop-for-aa/) |
| [66](66-redis-enterprise-active-active-operations-monitoring-failure-recovery.md) | The migration table distinguishes syncing from out of sync. Confirm the installed codes before alerting. | [Metric migration](https://redis.io/docs/latest/operate/rs/monitoring/metrics_stream_engine/prometheus-metrics-v1-to-v2/) |
| [67](67-redis-enterprise-active-active-regional-cutover-rejoin-failback-engineering.md) | Applications need their own connection failover and failback mechanism. | [disaster recovery](https://redis.io/docs/latest/operate/rs/databases/active-active/disaster-recovery/) |
| [68](68-redis-enterprise-multi-cluster-multi-environment-platform-standards.md) | Managing additional namespaces requires configuring the Operator to watch them. | [multi namespace](https://redis.io/docs/latest/operate/kubernetes/re-clusters/multi-namespace/) |
| [69](69-redis-enterprise-advanced-memory-forensics-fragmentation-allocator-engineering.md) | MEMORY USAGE with SAMPLES 0 examines all nested values. | [MEMORY USAGE](https://redis.io/docs/latest/commands/memory-usage/) |
| [70](70-redis-enterprise-command-complexity-slowlog-latency-forensics.md) | Slow log execution duration is measured in microseconds. | [SLOWLOG GET](https://redis.io/docs/latest/commands/slowlog-get/) |
| [71](71-redis-enterprise-proxy-endpoint-network-path-troubleshooting-engineering.md) | All-primary binding is per node hosting a primary, not per shard. | [proxy policy](https://redis.io/docs/latest/operate/rs/databases/configure/proxy-policy/) |
| [72](72-redis-enterprise-shard-rebalancing-resharding-placement-operations.md) | Three clustered shards can increase to six or nine, not four. | [clustering](https://redis.io/docs/latest/operate/rs/databases/durability-ha/clustering/) |
| [73](73-redis-enterprise-cost-optimization-finops-engineering.md) | Replicas count toward the database memory limit. | [memory limit](https://redis.io/docs/latest/operate/rs/databases/memory-performance/memory-limit/) |
| [74](74-redis-enterprise-configuration-drift-compliance-audit-automation.md) | kubectl diff returns 1 for changes and a larger value for errors. | [kubectl diff](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_diff/) |
| [75](75-redis-enterprise-business-continuity-regional-dr-failback-project.md) | Active-Active replication does not move client connections during regional failover. | [disaster recovery](https://redis.io/docs/latest/operate/rs/databases/active-active/disaster-recovery/) |
| [76](76-redis-enterprise-performance-capacity-engineering-project.md) | The benchmark pipeline option controls how many requests are batched. | [benchmarks](https://redis.io/docs/latest/operate/oss_and_stack/management/optimization/benchmarks/) |
| [77](77-redis-enterprise-security-hardening-credential-rotation-project.md) | Overlapping passwords require the REST API and a named user. A UI reset replaces existing passwords. | [rotate passwords](https://redis.io/docs/latest/operate/rs/security/access-control/manage-passwords/rotate-passwords/) |
| [78](78-redis-enterprise-kubernetes-production-operations-project.md) | Involuntary outages count against the disruption budget even though it cannot prevent them. | [Kubernetes disruptions](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/) |
| [79](79-redis-enterprise-incident-recovery-resilience-game-day-project.md) | Server slow logs exclude client I/O. Check the application path separately. | [SLOWLOG GET](https://redis.io/docs/latest/commands/slowlog-get/) |
| [80](80-redis-enterprise-final-production-readiness-acceptance-project.md) | Start with the measured primary footprint and account for replicas when sizing the database limit. | [memory limit](https://redis.io/docs/latest/operate/rs/databases/memory-performance/memory-limit/) |

## Reproduce locally

From the repository root, use Python 3.12. The basic audit needs only the standard library. The extended checks require Bash and PyYAML. The optional cache lab executes code extracted from a trusted checkout. It uses an in-memory model.

```bash
python redis-enterprise/tools/validate_tutorials.py
python redis-enterprise/tools/validate_tutorials.py --extended --cache-lab
```

For the preview, install mkdocs-material==9.6.23 in an isolated environment. Choose a new output directory outside the track. The preview nests headings below each chapter title and leaves source files unchanged.

```bash
python redis-enterprise/tools/build_preview.py redis-preview
python -m http.server 8000 --bind 127.0.0.1 --directory redis-preview
```

## Release decision

**Approved for educational publication.** The shared Pages workflow builds Redis Enterprise in its own directory alongside SQL, PostgreSQL, MongoDB and Snowflake. It checks the Redis homepage, curriculum and all 80 chapter routes before uploading the shared site. See the [deployment history](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/workflows/sql-tutorials-pages.yml) for the outcome of each release. Production acceptance remains service-specific.

Live Redis Software, client authentication, Operator reconciliation, fault injection, failover, restore, workload and regional recovery tests remain separate. This audit did not execute PowerShell, Lua, Redis commands or PromQL against live services. Use Chapter 80 to track evidence for a specific deployment.
