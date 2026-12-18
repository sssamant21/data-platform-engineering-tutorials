# MongoDB Enterprise — Rebuild Status

**Updated:** 2026-12-17  
**Written:** 80/80  
**Runtime validated:** 0/80  
**Documentation accepted:** 80/80 (Chapters 01–80)  
**Runtime-certified canonical:** 0/80  
**Authoring:** Complete — Chapters 01–80 written.  
**Next phase:** Repository-wide publication/navigation audit and targeted remediation; runtime labs deferred.

The previous 28-chapter track was removed from the active folder in this rebuild. Its contents remain recoverable through the parent Git commit. No old completion status carries forward.

| # | Chapter | Content | Static review | Runtime lab |
|---|---|---|---|---|
| 01 | MongoDB Enterprise Fundamentals | Written | Documentation accepted (2026-12-14); clarified sharded `_id` uniqueness and security | Deferred |
| 02 | Document Model and BSON Types | Written | Documentation accepted (2026-12-14); clarified BSON type queries, EJSON, permissions and backfill safeguards | Deferred |
| 03 | Server Architecture and WiredTiger | Written | Documentation accepted (2026-12-15); cache sizing, metric guards, topology and cleanup | Deferred |
| 04 | Community Enterprise Advanced and Atlas | Written | Documentation accepted (2026-12-15); edition, Atlas audit, identity, controller and inventory safeguards | Deferred |
| 05 | Lab Setup and Version Inventory | Written | Documentation accepted (2026-12-15); bootstrap, image identity, FCV, networking and cleanup guards | Deferred |
| 06 | mongosh Connections TLS and Authentication | Written | Documentation accepted (2026-12-15); TLS, SCRAM, image identity and cleanup safeguards | Deferred |
| 07 | Databases Collections and Namespaces | Written | Documentation accepted (2026-12-15); namespace limits, privileges, rename/CDC and owned cleanup | Deferred |
| 08 | CRUD Filters Projections and Sorting | Written | Documentation accepted (2026-12-15); replay, bounded writes, topology and UUID cleanup | Deferred |
| 09 | Nested Documents and Arrays | Written | Documentation accepted (2026-12-15); positional restrictions, replay, multikey and UUID cleanup | Deferred |
| 10 | Embedding Versus Referencing | Written | Documentation accepted (2026-12-15); bounded summaries, replay, tenant isolation and UUID cleanup | Deferred |
| 11 | Schema Validation and Evolution | Written | Documentation accepted (2026-12-15); validator compatibility, migration guards, quarantine and UUID cleanup | Deferred |
| 12 | Updates Upserts and Bulk Writes | Written | Documentation accepted (2026-12-15); bulk error classification, retry boundaries, bounded migration and UUID cleanup | Deferred |
| 13 | Aggregation Pipeline Fundamentals | Written | Documentation accepted (2026-12-15); scalar types, reconciliation, spill limits and UUID cleanup | Deferred |
| 14 | Advanced Aggregations and Joins | Written | Documentation accepted (2026-12-15); join cardinality, tenant isolation, window/facet limits and UUID cleanup | Deferred |
| 15 | Pagination and API Query Design | Written | Documentation accepted (2026-12-15); cursor validation, deadlines, consistency and UUID cleanup | Deferred |
| 16 | Transactions Sessions and Retry Semantics | Written | Documentation accepted (2026-12-15); retry boundaries, bounded arithmetic, topology and UUID cleanup | Deferred |
| 17 | Single Field and Compound Indexes | Written | Documentation accepted (2026-12-15); true timestamp ties, index evidence, FCV/privilege and UUID cleanup safeguards; assembled JS syntax and fixture arithmetic checked | Deferred |
| 18 | ESR Index Design and Covered Queries | Written | Documentation accepted (2026-12-16); ESR/ERS coverage, exact fixture assertions, topology, deadlines, index readiness and UUID cleanup reviewed by inspection | Deferred |
| 19 | Multikey Partial Sparse and Unique Indexes | Written | Documentation accepted (2026-12-16); multikey bounds, sparse/null membership, partial uniqueness, fixture ordering and UUID cleanup reviewed by inspection | Deferred |
| 20 | TTL Retention and Index Lifecycle | Written | Documentation accepted (2026-12-16); TTL semantics, retention changes, bounded polling and UUID cleanup reviewed by inspection | Deferred |
| 21 | Explain Plans and Query Optimization | Written | Documentation accepted (2026-12-16); explain counters, fixture arithmetic, query deadlines and UUID cleanup reviewed by inspection | Deferred |
| 22 | Profiling Slow Queries and Query Statistics | Written | Documentation accepted (2026-12-16); member/process restoration, query deadlines, privilege boundaries and UUID cleanup reviewed by inspection | Deferred |
| 23 | WiredTiger Cache Eviction and Checkpoints | Written | Documentation accepted (2026-12-16); checkpoint mapping, cache sizing, process identity, bounded scans and UUID cleanup reviewed by inspection | Deferred |
| 24 | CPU Memory Storage IOPS and Capacity | Written | Documentation accepted (2026-12-17); isolated namespace, cleanup guard and finite/nonnegative model input checks | Deferred |
| 25 | Replica Set Architecture and Oplog | Written | Documentation accepted (2026-12-17); isolated fixture, secondary database identity, bounded oplog correlation and cleanup guard | Deferred |
| 26 | Build a Three Member Replica Set | Written | Documentation accepted (2026-12-17); initialization guard, isolated fixture and guarded cleanup | Deferred |
| 27 | Read Preference Read Concern and Write Concern | Written | Documentation accepted (2026-12-17); unique fixture, topology checks and cleanup guard | Deferred |
| 28 | Elections Stepdown and Planned Maintenance | Written | Documentation accepted (2026-12-17); isolated fixture, guarded cleanup and readiness checks | Deferred |
| 29 | Replication Lag and Oplog Sizing | Written | Documentation accepted (2026-12-17); guarded fixture and read-only resize proposal | Deferred |
| 30 | Initial Sync Resync and Member Replacement | Written | Documentation accepted (2026-12-17); isolated fixture, guarded cleanup, production resync distinction | Deferred |
| 31 | Network Partitions Rollback and Consistency | Written | Documentation accepted (2026-12-17); dynamic probe namespace and cleanup guard | Deferred |
| 32 | Replica Set Failure and Recovery Lab | Written | Documentation accepted (2026-12-17); isolated writer, topology and cleanup guards | Deferred |
| 33 | Sharded Cluster Architecture | Written | Documentation accepted (2026-12-17); architecture and synthetic routing reviewed, scoped cleanup | Deferred |
| 34 | Shard Key Selection and Workload Analysis | Written | Documentation accepted (2026-12-17); candidate analysis and cleanup guards reviewed | Deferred |
| 35 | Build a Sharded Lab Cluster | Written | Documentation accepted (2026-12-17); topology, router failover, namespace safeguards reviewed | Deferred |
| 36 | Chunk Distribution Balancing and Zones | Written | Documentation accepted (2026-12-17); zone placement, migration and cleanup safeguards reviewed | Deferred |
| 37 | Targeted Queries Scatter Gather and Hot Shards | Written | Documentation accepted (2026-12-17); routing evidence and cleanup guards reviewed | Deferred |
| 38 | Resharding and Shard Key Refinement | Written | Documentation accepted (2026-12-17); refinement/resharding recovery and cleanup reviewed | Deferred |
| 39 | Sharded Cluster Administration and Recovery | Written | Documentation accepted (2026-12-17); recovery drills, data checks and failure-safe restart reviewed | Deferred |
| 40 | Scaling and Sharding Acceptance Lab | Written | Documentation accepted (2026-12-17); distribution, workload, router recovery and cleanup reviewed | Deferred |
| 41 | Users Roles and Least Privilege | Written | Documentation accepted (2026-12-17); scoped roles, negative tests, credential rotation and cleanup reviewed | Deferred |
| 42 | TLS Certificates and x509 Authentication | Written | Documentation accepted (2026-12-17); TLS trust, x.509 identity, renewal and recovery reviewed | Deferred |
| 43 | Enterprise External Authentication Compatibility | Written | Documentation accepted (2026-12-17); edition, identity-provider, client and recovery gates reviewed | Deferred |
| 44 | Enterprise Audit Configuration and Analysis | Written | Documentation accepted (2026-12-17); audit configuration, event correlation, analyzer and recovery reviewed | Deferred |
| 45 | Encryption at Rest and Key Management | Written | Documentation accepted (2026-12-17); encryption, backup, key custody, KMIP and recovery reviewed | Deferred |
| 46 | Client Side and Queryable Encryption | Written | Documentation accepted (2026-12-17); CSFLE, QE, key-vault scope and recovery reviewed | Deferred |
| 47 | Secrets Rotation and Access Review | Written | Documentation accepted (2026-12-17); successor cutover, privilege drift and rollback reviewed | Deferred |
| 48 | Security Hardening Acceptance Lab | Written | Documentation accepted (2026-12-17); scoped controls, negative tests, evidence integrity and recovery reviewed | Deferred |
| 49 | Backup Architecture RPO and RTO | Written | Documentation accepted (2026-12-17); RPO/RTO definitions, backup consistency and timeline evaluator reviewed | Deferred |
| 50 | mongodump mongorestore and Logical Recovery | Written | Documentation accepted (2026-12-17); consistency, namespace isolation, metadata and restore validation reviewed | Deferred |
| 51 | Consistent Snapshots and Restore Validation | Written | Documentation accepted (2026-12-17); cold-copy consistency, isolated restore and snapshot boundaries reviewed | Deferred |
| 52 | Ops Manager Backup and Point in Time Recovery | Written | Documentation accepted (2026-12-17); snapshot/replay cutoff, restore isolation and evidence reviewed | Deferred |
| 53 | Accidental Delete and Drop Recovery | Written | Documentation accepted (2026-12-17); scoped reconciliation, guarded restore and non-overwriting promotion reviewed | Deferred |
| 54 | Replica Set Disaster Recovery | Written | Documentation accepted (2026-12-17); fencing, scoped restore, initial sync and acknowledged-loss accounting reviewed | Deferred |
| 55 | Sharded Cluster Backup and Disaster Recovery | Written | Documentation accepted (2026-12-17); coordinated capture, catalog isolation, shard verification and transaction safeguards reviewed | Deferred |
| 56 | Restore Drill and Recovery Acceptance Project | Written | Documentation accepted (2026-12-17); evidence gates, loss budgets, timing and fail-closed evaluator reviewed | Deferred |
| 57 | Ops Manager Architecture and Prerequisites | Written | Documentation accepted (2026-12-17); compatibility, backing stores, identity, TLS and host prerequisite gates reviewed | Deferred |
| 58 | Ops Manager Automation Monitoring and Agents | Written | Documentation accepted (2026-12-17); agent authority, monitoring freshness, config diff and convergence safeguards reviewed | Deferred |
| 59 | Linux Installation Configuration and Service Operations | Written | Documentation accepted (2026-12-17); service ownership, TLS, configuration drift and restart-persistence safeguards reviewed | Deferred |
| 60 | Kubernetes Operator Compatibility and Deployment | Written | Documentation accepted (2026-12-17); compatibility, controller ownership, TLS, storage and database acceptance gates reviewed | Deferred |
| 61 | Kubernetes Storage Scheduling and Maintenance | Written | Documentation accepted (2026-12-17); PDB, UID-bound eviction, retained PV identity and majority recovery gates reviewed | Deferred |
| 62 | Rolling Upgrades FCV and Rollback Constraints | Written | Documentation accepted (2026-12-17); member-by-member rollout, FCV gating, restore and downgrade constraints reviewed | Deferred |
| 63 | Drivers Connection Pools Timeouts and Retries | Written | Documentation accepted (2026-12-17); pool fan-out, CSOT boundaries, retry identity and reconciliation safeguards reviewed | Deferred |
| 64 | Change Streams Resume Tokens and CDC | Written | Documentation accepted (2026-12-17); checkpoint ordering, replay deduplication, oplog and rebuild boundaries reviewed | Deferred |
| 65 | Time Series Collections and Retention | Written | Documentation accepted (2026-12-17); bucket/TTL semantics, deterministic queries and retention ownership reviewed | Deferred |
| 66 | GridFS Capped Collections and Workload Boundaries | Written | Documentation accepted (2026-12-17); GridFS integrity/publication, capped overwrite and consumer-gap safeguards reviewed | Deferred |
| 67 | MongoDB to Snowflake Direct Integration | Written | Documentation accepted (2026-12-17); source identity, MERGE version barriers, tombstones and replay/rollback boundaries reviewed | Deferred |
| 68 | Import Export Migration and Data Reconciliation | Written | Documentation accepted (2026-12-17); consistency boundary, typed digests, metadata/constraints and cutover rollback reviewed | Deferred |
| 69 | Metrics Logs FTDC and Dashboard Design | Written | Documentation accepted (2026-12-17); member-local rate semantics, FTDC/log evidence and monitoring freshness reviewed | Deferred |
| 70 | Alert Thresholds SLOs and Capacity Forecasting | Written | Documentation accepted (2026-12-17); burn windows, low-volume coverage, capacity reserve and oplog recovery budgets reviewed | Deferred |
| 71 | Daily Administration and Maintenance Runbook | Written | Documentation accepted (2026-12-17); health evidence, index reversal, probe correctness and maintenance stop gates reviewed | Deferred |
| 72 | Cost Optimization and Enterprise License Planning | Written | Documentation accepted (2026-12-17); direct/economic cost, entitlement scope, technical gates and realized-savings evidence reviewed | Deferred |
| 73 | Query Slowness Investigation Runbook | Written | Documentation accepted (2026-12-17); latency boundaries, explain work, tenant/type correctness and index restoration reviewed | Deferred |
| 74 | Connection Authentication and TLS Troubleshooting | Written | Documentation accepted (2026-12-17); network/TLS layers, authSource/SCRAM, least privilege and fresh-session recovery reviewed | Deferred |
| 75 | Disk Pressure Cache Pressure and Resource Incidents | Written | Documentation accepted (2026-12-17); disk/PVC identity, I/O and cache evidence, reclamation limits and recovery stop gates reviewed | Deferred |
| 76 | Replication Elections and Sharding Troubleshooting | Written | Documentation accepted (2026-12-17); voting quorum, acknowledged data, safe handoff, member convergence and sharded dependencies reviewed | Deferred |
| 77 | Production Data Modeling and Query Tuning Project | Written | Documentation accepted (2026-12-17); schema/index, tenant-scoped seek pages, CAS updates and representative workload gates reviewed | Deferred |
| 78 | HA Failover and Application Resilience Project | Written | Documentation accepted (2026-12-17); durable intent ledger, bounded failover, ambiguous writes, idempotent replay and member convergence reviewed | Deferred |
| 79 | Backup Restore and Disaster Recovery Project | Written | Documentation accepted (2026-12-17); frozen restore point, artifact seal, typed metadata reconciliation, known acknowledged loss and RPO/RTO gates reviewed | Deferred |
| 80 | Production Readiness and Final Acceptance Project | Written | Documentation accepted (2026-12-17); deployment-bound gates, smoke contract, evidence freshness, applicability and owner signoff reviewed | Deferred |

Documentation acceptance is tracked separately from historical static review and runtime certification. Chapters 01–80 are accepted for documentation; no chapters await documentation acceptance review. Runtime execution is deferred for all chapters; remaining Pending entries denote missing recorded runtime evidence, not required work in this phase. Runtime-certified canonical status still requires actual compatible-environment results and cleanup evidence. See [chapter standard](CHAPTER-STANDARD.md).
