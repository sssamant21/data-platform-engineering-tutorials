# PostgreSQL Tutorial Master Plan — DBRE and SRE

## Before the first module

[Chapter 000 — PostgreSQL fundamentals and use cases](fundamentals.md) introduces databases, PostgreSQL architecture, SQL, keys, transactions and workload selection. Read it before Chapter 001 if you are new to PostgreSQL. The optional introduction precedes the 100 operational chapters and their paired labs.

## Audience and scope

**Audience: DBRE and SRE teams only.** The series teaches how to deploy, operate, observe, troubleshoot, secure, recover and scale PostgreSQL in production. SQL, schemas and application behavior appear when needed to explain reliability or diagnose incidents. General application development, ORM training and analytics coursework are outside scope.

**Curriculum: 100 chapters in 20 modules.** All chapters are authored. Consult the [tracker](PROGRESS.md) for execution evidence. Self-managed PostgreSQL is the common foundation. Managed services and Kubernetes are separate deployment tracks.

## Prerequisites and lab design

- Linux command line, basic networking, Git and elementary SQL.
- Disposable Linux VMs or containers for the core lab, with a primary and two standbys introduced progressively.
- A repeatable synthetic workload, separate backup destination and configurable storage limits.
- Optional provider and Kubernetes sandboxes for the corresponding tracks; these may incur charges.
- Pin the PostgreSQL major version and all tool versions when each lab is authored. Annotate version-dependent views, settings, privileges and feature availability. Use official documentation for the selected versions.
- Run failure injection and destructive SQL only in disposable environments. Administrative examples use restricted roles where possible and explain when elevated access is required.

## Documentation and version policy

Use the [PostgreSQL 18 documentation](https://www.postgresql.org/docs/18/) as the primary source. The reference major for this curriculum is PostgreSQL 18, with version-specific commands. Pin the exact minor version used for each lab and retain version-specific /docs/18/ links for reproducibility. Review release notes before updating the baseline. Document differences for older production versions and provider-supported versions; beta and development releases are optional preview topics.

## Chapter standard

Every chapter follows the same operational format:

1. Operational problem, learning objectives and prerequisite chapters.
2. Concepts and architecture relevant to the DBRE/SRE decision.
3. Deployment and version assumptions, privileges and lab preparation.
4. Commands and SQL with expected output and interpretation.
5. Hands-on exercise with baseline measurements and a reproducible trigger.
6. Diagnosis: symptom → evidence → cause → mitigation → verification.
7. Production procedure: prechecks, blast radius, stop conditions and recovery or rollback boundaries.
8. Monitoring, alert signals and workload-specific thresholds.
9. Cleanup and restoration of the lab baseline.
10. Acceptance checks and evidence to retain.
11. Troubleshooting table and official references.

Use service objectives and measured workloads to choose thresholds. Avoid universal tuning values. Restore and failover exercises must measure achieved RPO and RTO; a successful backup command alone is insufficient evidence of recoverability.

## Learning routes

| Goal | Modules | What to demonstrate |
|---|---|---|
| On-call foundations | 01–08 | Diagnose access, lock, query and storage incidents using bounded checks. |
| Service operations | 09–12 | Verify restore, failover, access controls and pool behavior. |
| Recovery and security | 13–16 | Repeat recovery and security decisions under stricter evidence requirements. |
| Fleet and regional operations | 17–19 | Review changes, capacity and regional recovery against service objectives. |
| Independent acceptance | 20 | Rehearse incident response, retest fixes and submit the capstone evidence. |

Use the [enterprise learning path](postgresql-dbre-sre-enterprise-learning-path/README.md) for managed-service and Kubernetes onboarding. Its chapter numbers are independent.

## Master chapter list

Each module links to the authored lesson and its matching lab. For individual execution limits see the [progress tracker](PROGRESS.md).

## 01 — Operational foundations

| Chapter | Tutorial | Exercise |
|---|---|---|
| 001 | [PostgreSQL Responsibilities for DBRE and SRE](chapters/001-postgresql-responsibilities-for-dbre-and-sre.md) | [Lab 001](labs/001-operational-ownership-and-readiness-lab.md) |
| 002 | [Architecture: Processes, Memory, Storage and WAL](chapters/002-architecture-processes-memory-storage-and-wal.md) | [Lab 002](labs/002-postgresql-architecture-inspection-lab.md) |
| 003 | [Linux, Networking and Storage Prerequisites](chapters/003-linux-networking-and-storage-prerequisites.md) | [Lab 003](labs/003-linux-network-storage-readiness-lab.md) |
| 004 | [Build a Reproducible PostgreSQL Operations Lab](chapters/004-build-a-reproducible-postgresql-operations-lab.md) | [Lab 004](labs/004-reproducible-postgresql-operations-lab.md) |
| 005 | [psql, System Catalogs and Safe Administrative SQL](chapters/005-psql-system-catalogs-and-safe-administrative-sql.md) | [Lab 005](labs/005-psql-catalogs-and-safe-sql-lab.md) |

## 02 — Installation and configuration

| Chapter | Tutorial | Exercise |
|---|---|---|
| 006 | [Installation, Packages and Directory Layout](chapters/006-installation-packages-and-directory-layout.md) | [Lab 006](labs/006-package-and-directory-inventory-lab.md) |
| 007 | [Initialization, Checksums, Locale and Encoding](chapters/007-initialization-checksums-locale-and-encoding.md) | [Lab 007](labs/007-initialization-checksums-locale-encoding-lab.md) |
| 008 | [Configuration Precedence, Reloads and Restarts](chapters/008-configuration-precedence-reloads-and-restarts.md) | [Lab 008](labs/008-configuration-precedence-reload-restart-lab.md) |
| 009 | [systemd, Startup, Shutdown and Crash Recovery](chapters/009-systemd-startup-shutdown-and-crash-recovery.md) | [Lab 009](labs/009-service-lifecycle-and-crash-recovery-lab.md) |
| 010 | [Configuration Drift and Baseline Acceptance](chapters/010-configuration-drift-and-baseline-acceptance.md) | [Lab 010](labs/010-configuration-drift-and-baseline-acceptance-lab.md) |

## 03 — Access and transport security

| Chapter | Tutorial | Exercise |
|---|---|---|
| 011 | [Roles, Ownership, Membership and Least Privilege](chapters/011-roles-ownership-membership-and-least-privilege.md) | [Lab 011](labs/011-roles-ownership-membership-least-privilege-lab.md) |
| 012 | [pg_hba.conf, Authentication and Connection Diagnosis](chapters/012-pg-hba-conf-authentication-and-connection-diagnosis.md) | [Lab 012](labs/012-hba-authentication-and-connection-diagnosis-lab.md) |
| 013 | [TLS Certificates, Verification and Rotation](chapters/013-tls-certificates-verification-and-rotation.md) | [Lab 013](labs/013-tls-certificates-verification-and-rotation-lab.md) |
| 014 | [Secrets Rotation and Service Account Lifecycle](chapters/014-secrets-rotation-and-service-account-lifecycle.md) | [Lab 014](labs/014-secrets-rotation-and-service-account-lifecycle-lab.md) |
| 015 | [Audit Logging, Network Isolation and Security Acceptance](chapters/015-audit-logging-network-isolation-and-security-acceptance.md) | [Lab 015](labs/015-audit-network-isolation-security-acceptance-lab.md) |

## 04 — Transactions and concurrency

| Chapter | Tutorial | Exercise |
|---|---|---|
| 016 | [MVCC, Snapshots and Tuple Visibility](chapters/016-mvcc-snapshots-and-tuple-visibility.md) | [Lab 016](labs/016-mvcc-snapshots-and-tuple-visibility-lab.md) |
| 017 | [Isolation Levels and Application Failure Patterns](chapters/017-isolation-levels-and-application-failure-patterns.md) | [Lab 017](labs/017-isolation-levels-and-failure-patterns-lab.md) |
| 018 | [Locks, Blocking Chains and Deadlocks](chapters/018-locks-blocking-chains-and-deadlocks.md) | [Lab 018](labs/018-locks-blocking-chains-and-deadlocks-lab.md) |
| 019 | [Long Transactions, Idle Sessions and Transaction Timeouts](chapters/019-long-transactions-idle-sessions-and-transaction-timeouts.md) | [Lab 019](labs/019-long-transactions-idle-sessions-and-timeouts-lab.md) |
| 020 | [Safe Cancellation, Termination and Concurrency Incident Lab](chapters/020-safe-cancellation-termination-and-concurrency-incident-lab.md) | [Lab 020](labs/020-safe-cancellation-termination-and-concurrency-incident-lab.md) |

## 05 — Observability and service objectives

| Chapter | Tutorial | Exercise |
|---|---|---|
| 021 | [Database SLIs, SLOs and Error Budgets](chapters/021-database-slis-slos-and-error-budgets.md) | [Lab 021](labs/021-database-slis-slos-and-error-budgets-lab.md) |
| 022 | [Statistics Views, Resets and Measurement Windows](chapters/022-statistics-views-resets-and-measurement-windows.md) | [Lab 022](labs/022-statistics-views-resets-and-measurement-windows-lab.md) |
| 023 | [Query Statistics with pg_stat_statements](chapters/023-query-statistics-with-pg-stat-statements.md) | [Lab 023](labs/023-query-statistics-with-pg-stat-statements-lab.md) |
| 024 | [Logs, Slow Statements and Correlation with Application Traces](chapters/024-logs-slow-statements-and-correlation-with-application-traces.md) | [Lab 024](labs/024-logs-slow-statements-and-application-traces-lab.md) |
| 025 | [Prometheus, Grafana and Actionable Alert Acceptance](chapters/025-prometheus-grafana-and-actionable-alert-acceptance.md) | [Lab 025](labs/025-prometheus-grafana-and-actionable-alert-acceptance-lab.md) |

## 06 — Performance diagnosis

| Chapter | Tutorial | Exercise |
|---|---|---|
| 026 | [Performance Triage and Evidence Collection](chapters/026-performance-triage-and-evidence-collection.md) | [Lab 026](labs/026-performance-triage-and-evidence-collection-lab.md) |
| 027 | [EXPLAIN and EXPLAIN ANALYZE Safely](chapters/027-explain-and-explain-analyze-safely.md) | [Lab 027](labs/027-explain-and-explain-analyze-safely-lab.md) |
| 028 | [Planner Estimates, Statistics and Extended Statistics](chapters/028-planner-estimates-statistics-and-extended-statistics.md) | [Lab 028](labs/028-planner-estimates-statistics-and-extended-statistics-lab.md) |
| 029 | [CPU, Memory, I/O and Wait Event Diagnosis](chapters/029-cpu-memory-io-and-wait-event-diagnosis.md) | [Lab 029](labs/029-cpu-memory-io-and-wait-event-diagnosis-lab.md) |
| 030 | [Production Slowness Investigation Project](chapters/030-production-slowness-investigation-project.md) | [Lab 030](labs/030-production-slowness-investigation-project-lab.md) |

## 07 — Index design and maintenance

| Chapter | Tutorial | Exercise |
|---|---|---|
| 031 | [B-tree and Other Index Types: Operational Tradeoffs](chapters/031-b-tree-and-other-index-types-operational-tradeoffs.md) | [Lab 031](labs/031-b-tree-and-other-index-types-operational-tradeoffs-lab.md) |
| 032 | [Composite, Partial, Expression and Covering Indexes](chapters/032-composite-partial-expression-and-covering-indexes.md) | [Lab 032](labs/032-composite-partial-expression-and-covering-indexes-lab.md) |
| 033 | [Index Build, Reindex and Concurrent Maintenance](chapters/033-index-build-reindex-and-concurrent-maintenance.md) | [Lab 033](labs/033-index-build-reindex-and-concurrent-maintenance-lab.md) |
| 034 | [Index Bloat, Usage and Lifecycle Decisions](chapters/034-index-bloat-usage-and-lifecycle-decisions.md) | [Lab 034](labs/034-index-bloat-usage-and-lifecycle-decisions-lab.md) |
| 035 | [VACUUM, Autovacuum and Index Cleanup](chapters/035-vacuum-autovacuum-and-index-cleanup.md) | [Lab 035](labs/035-vacuum-autovacuum-and-index-cleanup-lab.md) |

## 08 — Vacuum, partitioning and retention

| Chapter | Tutorial | Exercise |
|---|---|---|
| 036 | [Autovacuum Tuning, Freeze and Wraparound Incident Response](chapters/036-autovacuum-tuning-freeze-and-wraparound-incident-response.md) | [Lab 036](labs/036-autovacuum-tuning-freeze-and-wraparound-incident-response-lab.md) |
| 037 | [Table and Index Maintenance Strategy](chapters/037-table-and-index-maintenance-strategy.md) | [Lab 037](labs/037-table-and-index-maintenance-strategy-lab.md) |
| 038 | [Table Partitioning Fundamentals and Operational Tradeoffs](chapters/038-table-partitioning-fundamentals-and-operational-tradeoffs.md) | [Lab 038](labs/038-table-partitioning-fundamentals-and-operational-tradeoffs-lab.md) |
| 039 | [Partition Pruning, Indexes and Query Performance](chapters/039-partition-pruning-indexes-and-query-performance.md) | [Lab 039](labs/039-partition-pruning-indexes-and-query-performance-lab.md) |
| 040 | [Partition Lifecycle, Retention and Recovery Project](chapters/040-partition-lifecycle-retention-and-recovery-project.md) | [Lab 040](labs/040-partition-lifecycle-retention-and-recovery-project-lab.md) |

## 09 — Backups and recovery foundations

| Chapter | Tutorial | Exercise |
|---|---|---|
| 041 | [PostgreSQL Backup Architecture and Recovery Objectives](chapters/041-postgresql-backup-architecture-and-recovery-objectives.md) | [Lab 041](labs/041-postgresql-backup-architecture-and-recovery-objectives-lab.md) |
| 042 | [Logical Backups with pg_dump, pg_restore and pg_dumpall](chapters/042-logical-backups-with-pg_dump-pg_restore-and-pg_dumpall.md) | [Lab 042](labs/042-logical-backups-with-pg_dump-pg_restore-and-pg_dumpall-lab.md) |
| 043 | [Physical Backups with pg_basebackup and Backup Manifests](chapters/043-physical-backups-with-pg_basebackup-and-backup-manifests.md) | [Lab 043](labs/043-physical-backups-with-pg_basebackup-and-backup-manifests-lab.md) |
| 044 | [WAL Archiving, Restore Commands and PITR Foundations](chapters/044-wal-archiving-restore-commands-and-pitr-foundations.md) | [Lab 044](labs/044-wal-archiving-restore-commands-and-pitr-foundations-lab.md) |
| 045 | [Point-in-Time Recovery and Disaster Recovery Lab](chapters/045-point-in-time-recovery-and-disaster-recovery-lab.md) | [Lab 045](labs/045-point-in-time-recovery-and-disaster-recovery-lab.md) |

## 10 — Replication operations and failover

| Chapter | Tutorial | Exercise |
|---|---|---|
| 046 | [Backup Monitoring, Restore Validation and Recovery Automation](chapters/046-backup-monitoring-restore-validation-and-recovery-automation.md) | [Lab 046](labs/046-backup-monitoring-restore-validation-and-recovery-automation-lab.md) |
| 047 | [PostgreSQL Replication Slots, WAL Retention and Failure Modes](chapters/047-postgresql-replication-slots-wal-retention-and-failure-modes.md) | [Lab 047](labs/047-postgresql-replication-slots-wal-retention-and-failure-modes-lab.md) |
| 048 | [Replication Lag, Standby Conflicts and Recovery Operations](chapters/048-replication-lag-standby-conflicts-and-recovery-operations.md) | [Lab 048](labs/048-replication-lag-standby-conflicts-and-recovery-operations-lab.md) |
| 049 | [Replication Failover, Rejoin and Timeline Recovery](chapters/049-replication-failover-rejoin-and-timeline-recovery.md) | [Lab 049](labs/049-replication-failover-rejoin-and-timeline-recovery-lab.md) |
| 050 | [High Availability and Disaster Recovery Acceptance Project](chapters/050-high-availability-and-disaster-recovery-acceptance-project.md) | [Lab 050](labs/050-high-availability-and-disaster-recovery-acceptance-project-lab.md) |

## 11 — Security controls and auditing

| Chapter | Tutorial | Exercise |
|---|---|---|
| 051 | [PostgreSQL Security Architecture, Roles and Privilege Boundaries](chapters/051-postgresql-security-architecture-roles-and-privilege-boundaries.md) | [Lab 051](labs/051-postgresql-security-architecture-roles-and-privilege-boundaries-lab.md) |
| 052 | [PostgreSQL Authentication, pg_hba.conf and TLS Security](chapters/052-postgresql-authentication-pg-hba-conf-and-tls-security.md) | [Lab 052](labs/052-postgresql-authentication-pg-hba-conf-and-tls-security-lab.md) |
| 053 | [PostgreSQL Row-Level Security and Secure Application Access](chapters/053-postgresql-row-level-security-and-secure-application-access.md) | [Lab 053](labs/053-postgresql-row-level-security-and-secure-application-access-lab.md) |
| 054 | [PostgreSQL Auditing, Logging and Security Monitoring](chapters/054-postgresql-auditing-logging-and-security-monitoring.md) | [Lab 054](labs/054-postgresql-auditing-logging-and-security-monitoring-lab.md) |
| 055 | [PostgreSQL Security Hardening and Access Control Acceptance Lab](chapters/055-postgresql-security-hardening-and-access-control-acceptance-lab.md) | [Lab 055](labs/055-postgresql-security-hardening-and-access-control-acceptance-lab.md) |

## 12 — Connection pooling and availability

| Chapter | Tutorial | Exercise |
|---|---|---|
| 056 | [PostgreSQL Connection Management and PgBouncer Fundamentals](chapters/056-postgresql-connection-management-and-pgbouncer-fundamentals.md) | [Lab 056](labs/056-postgresql-connection-management-and-pgbouncer-fundamentals-lab.md) |
| 057 | [PgBouncer Pooling Modes, Sizing and Transaction Compatibility](chapters/057-pgbouncer-pooling-modes-sizing-and-transaction-compatibility.md) | [Lab 057](labs/057-pgbouncer-pooling-modes-sizing-and-transaction-compatibility-lab.md) |
| 058 | [PostgreSQL Connection Pool Saturation, Timeouts and Recovery](chapters/058-postgresql-connection-pool-saturation-timeouts-and-recovery.md) | [Lab 058](labs/058-postgresql-connection-pool-saturation-timeouts-and-recovery-lab.md) |
| 059 | [PostgreSQL Connection Pool Monitoring, Capacity and Alerting](chapters/059-postgresql-connection-pool-monitoring-capacity-and-alerting.md) | [Lab 059](labs/059-postgresql-connection-pool-monitoring-capacity-and-alerting-lab.md) |
| 060 | [PostgreSQL Connection Pooling and Availability Acceptance Project](chapters/060-postgresql-connection-pooling-and-availability-acceptance-project.md) | [Lab 060](labs/060-postgresql-connection-pooling-and-availability-acceptance-project-lab.md) |

## 13 — Backup strategy and verification

| Chapter | Tutorial | Exercise |
|---|---|---|
| 061 | [PostgreSQL Backup Strategy, RPO and RTO Fundamentals](chapters/061-postgresql-backup-strategy-rpo-and-rto-fundamentals.md) | [Lab 061](labs/061-postgresql-backup-strategy-rpo-and-rto-fundamentals-lab.md) |
| 062 | [PostgreSQL Logical Backups with pg_dump, pg_restore and pg_dumpall](chapters/062-postgresql-logical-backups-with-pg-dump-pg-restore-and-pg-dumpall.md) | [Lab 062](labs/062-postgresql-logical-backups-with-pg-dump-pg-restore-and-pg-dumpall-lab.md) |
| 063 | [PostgreSQL Physical Backups with pg_basebackup and Backup Verification](chapters/063-postgresql-physical-backups-with-pg-basebackup-and-backup-verification.md) | [Lab 063](labs/063-postgresql-physical-backups-with-pg-basebackup-and-backup-verification-lab.md) |
| 064 | [PostgreSQL WAL Archiving and Point-in-Time Recovery](chapters/064-postgresql-wal-archiving-and-point-in-time-recovery.md) | [Lab 064](labs/064-postgresql-wal-archiving-and-point-in-time-recovery-lab.md) |
| 065 | [PostgreSQL Backup Retention, Automation and Restore Testing](chapters/065-postgresql-backup-retention-automation-and-restore-testing.md) | [Lab 065](labs/065-postgresql-backup-retention-automation-and-restore-testing-lab.md) |

## 14 — Recovery acceptance and replication

| Chapter | Tutorial | Exercise |
|---|---|---|
| 066 | [PostgreSQL Backup and Disaster Recovery Acceptance Lab](chapters/066-postgresql-backup-and-disaster-recovery-acceptance-lab.md) | [Lab 066](labs/066-postgresql-backup-and-disaster-recovery-acceptance-lab.md) |
| 067 | [PostgreSQL Streaming Replication and High Availability Architecture](chapters/067-postgresql-streaming-replication-and-high-availability-architecture.md) | [Lab 067](labs/067-postgresql-streaming-replication-and-high-availability-architecture-lab.md) |
| 068 | [PostgreSQL Replication Slots, WAL Retention and Lag Management](chapters/068-postgresql-replication-slots-wal-retention-and-lag-management.md) | [Lab 068](labs/068-postgresql-replication-slots-wal-retention-and-lag-management-lab.md) |
| 069 | [PostgreSQL Synchronous Replication and Commit Durability](chapters/069-postgresql-synchronous-replication-and-commit-durability.md) | [Lab 069](labs/069-postgresql-synchronous-replication-and-commit-durability-lab.md) |
| 070 | [PostgreSQL Planned Switchover, Failover and Split-Brain Prevention](chapters/070-postgresql-planned-switchover-failover-and-split-brain-prevention.md) | [Lab 070](labs/070-postgresql-planned-switchover-failover-and-split-brain-prevention-lab.md) |

## 15 — High availability and disaster recovery

| Chapter | Tutorial | Exercise |
|---|---|---|
| 071 | [PostgreSQL HA Automation, Leader Election and Failover Orchestration](chapters/071-postgresql-ha-automation-leader-election-and-failover-orchestration.md) | [Lab 071](labs/071-postgresql-ha-automation-leader-election-and-failover-orchestration-lab.md) |
| 072 | [PostgreSQL High Availability Observability and Failure Recovery](chapters/072-postgresql-high-availability-observability-and-failure-recovery.md) | [Lab 072](labs/072-postgresql-high-availability-observability-and-failure-recovery-lab.md) |
| 073 | [PostgreSQL Multi-Zone High Availability and Disaster Recovery Design](chapters/073-postgresql-multi-zone-high-availability-and-disaster-recovery-design.md) | [Lab 073](labs/073-postgresql-multi-zone-high-availability-and-disaster-recovery-design-lab.md) |
| 074 | [PostgreSQL Cross-Region Replication, DR Cutover and Failback](chapters/074-postgresql-cross-region-replication-dr-cutover-and-failback.md) | [Lab 074](labs/074-postgresql-cross-region-replication-dr-cutover-and-failback-lab.md) |
| 075 | [PostgreSQL High Availability and Disaster Recovery Acceptance Project](chapters/075-postgresql-high-availability-and-disaster-recovery-acceptance-project.md) | [Lab 075](labs/075-postgresql-high-availability-and-disaster-recovery-acceptance-project-lab.md) |

## 16 — Enterprise security operations

| Chapter | Tutorial | Exercise |
|---|---|---|
| 076 | [PostgreSQL Security Architecture, Roles and Privileges](chapters/076-postgresql-security-architecture-roles-and-privileges.md) | [Lab 076](labs/076-postgresql-security-architecture-roles-and-privileges-lab.md) |
| 077 | [PostgreSQL Authentication, pg_hba.conf, TLS and Connection Security](chapters/077-postgresql-authentication-pg-hba-conf-tls-and-connection-security.md) | [Lab 077](labs/077-postgresql-authentication-pg-hba-conf-tls-and-connection-security-lab.md) |
| 078 | [PostgreSQL Row-Level Security, Data Protection and Audit Controls](chapters/078-postgresql-row-level-security-data-protection-and-audit-controls.md) | [Lab 078](labs/078-postgresql-row-level-security-data-protection-and-audit-controls-lab.md) |
| 079 | [PostgreSQL Encryption, Secrets Management and Security Hardening](chapters/079-postgresql-encryption-secrets-management-and-security-hardening.md) | [Lab 079](labs/079-postgresql-encryption-secrets-management-and-security-hardening-lab.md) |
| 080 | [PostgreSQL Security Operations, Incident Response and Compliance Acceptance Project](chapters/080-postgresql-security-operations-incident-response-and-compliance-acceptance-project.md) | [Lab 080](labs/080-postgresql-security-operations-incident-response-and-compliance-acceptance-project-lab.md) |

## 17 — Upgrades, automation and change control

| Chapter | Tutorial | Exercise |
|---|---|---|
| 081 | [PostgreSQL Extensions, Compatibility and Operational Lifecycle](chapters/081-postgresql-extensions-compatibility-and-operational-lifecycle.md) | [Lab 081](labs/081-postgresql-extensions-compatibility-and-operational-lifecycle-lab.md) |
| 082 | [PostgreSQL Version Upgrades, Compatibility Testing and Rollback Planning](chapters/082-postgresql-version-upgrades-compatibility-testing-and-rollback-planning.md) | [Lab 082](labs/082-postgresql-version-upgrades-compatibility-testing-and-rollback-planning-lab.md) |
| 083 | [PostgreSQL Configuration Management, Infrastructure as Code and Drift Detection](chapters/083-postgresql-configuration-management-infrastructure-as-code-and-drift-detection.md) | [Lab 083](labs/083-postgresql-configuration-management-infrastructure-as-code-and-drift-detection-lab.md) |
| 084 | [PostgreSQL Maintenance Automation, Scheduling and Operational Runbooks](chapters/084-postgresql-maintenance-automation-scheduling-and-operational-runbooks.md) | [Lab 084](labs/084-postgresql-maintenance-automation-scheduling-and-operational-runbooks-lab.md) |
| 085 | [PostgreSQL Production Operations, Change Management and Reliability Acceptance Project](chapters/085-postgresql-production-operations-change-management-and-reliability-acceptance-project.md) | [Lab 085](labs/085-postgresql-production-operations-change-management-and-reliability-acceptance-project-lab.md) |

## 18 — Capacity, FinOps and regional architecture

| Chapter | Tutorial | Exercise |
|---|---|---|
| 086 | [PostgreSQL Capacity Forecasting, Cost Optimization and FinOps](chapters/086-postgresql-capacity-forecasting-cost-optimization-and-finops.md) | [Lab 086](labs/086-postgresql-capacity-forecasting-cost-optimization-and-finops-lab.md) |
| 087 | [PostgreSQL Workload Forecasting, Performance Baselines and Capacity Stress Testing](chapters/087-postgresql-workload-forecasting-performance-baselines-and-capacity-stress-testing.md) | [Lab 087](labs/087-postgresql-workload-forecasting-performance-baselines-and-capacity-stress-testing-lab.md) |
| 088 | [PostgreSQL Storage Growth, Retention and Lifecycle Optimization](chapters/088-postgresql-storage-growth-retention-and-lifecycle-optimization.md) | [Lab 088](labs/088-postgresql-storage-growth-retention-and-lifecycle-optimization-lab.md) |
| 089 | [PostgreSQL Cloud Cost Governance, Rightsizing and FinOps Acceptance Project](chapters/089-postgresql-cloud-cost-governance-rightsizing-and-finops-acceptance-project.md) | [Lab 089](labs/089-postgresql-cloud-cost-governance-rightsizing-and-finops-acceptance-project-lab.md) |
| 090 | [PostgreSQL Multi-Region Architecture, Geo-Replication and Disaster Recovery Design](chapters/090-postgresql-multi-region-architecture-geo-replication-and-disaster-recovery-design.md) | [Lab 090](labs/090-postgresql-multi-region-architecture-geo-replication-and-disaster-recovery-design-lab.md) |

## 19 — Regional recovery and operational readiness

| Chapter | Tutorial | Exercise |
|---|---|---|
| 091 | [PostgreSQL Cross-Region Failover, Fencing and Split-Brain Prevention](chapters/091-postgresql-cross-region-failover-fencing-and-split-brain-prevention.md) | [Lab 091](labs/091-postgresql-cross-region-failover-fencing-and-split-brain-prevention-lab.md) |
| 092 | [PostgreSQL Cross-Region Backup, Restore and Disaster Recovery Automation](chapters/092-postgresql-cross-region-backup-restore-and-disaster-recovery-automation.md) | [Lab 092](labs/092-postgresql-cross-region-backup-restore-and-disaster-recovery-automation-lab.md) |
| 093 | [PostgreSQL Multi-Region Observability, DR Drills and Reliability Testing](chapters/093-postgresql-multi-region-observability-dr-drills-and-reliability-testing.md) | [Lab 093](labs/093-postgresql-multi-region-observability-dr-drills-and-reliability-testing-lab.md) |
| 094 | [PostgreSQL Multi-Region Disaster Recovery Simulation and Acceptance Project](chapters/094-postgresql-multi-region-disaster-recovery-simulation-and-acceptance-project.md) | [Lab 094](labs/094-postgresql-multi-region-disaster-recovery-simulation-and-acceptance-project-lab.md) |
| 095 | [PostgreSQL Enterprise Reliability and Operational Readiness Review](chapters/095-postgresql-enterprise-reliability-and-operational-readiness-review.md) | [Lab 095](labs/095-postgresql-enterprise-reliability-and-operational-readiness-review-lab.md) |

## 20 — Incident response and final acceptance

| Chapter | Tutorial | Exercise |
|---|---|---|
| 096 | [PostgreSQL Enterprise Incident Response, Escalation and Operational Command](chapters/096-postgresql-enterprise-incident-response-escalation-and-operational-command.md) | [Lab 096](labs/096-postgresql-enterprise-incident-response-escalation-and-operational-command-lab.md) |
| 097 | [PostgreSQL Production Incident Simulation, Root Cause Analysis and Corrective Actions](chapters/097-postgresql-production-incident-simulation-root-cause-analysis-and-corrective-actions.md) | [Lab 097](labs/097-postgresql-production-incident-simulation-root-cause-analysis-and-corrective-actions-lab.md) |
| 098 | [PostgreSQL Reliability Automation, Continuous Validation and Operational Excellence](chapters/098-postgresql-reliability-automation-continuous-validation-and-operational-excellence.md) | [Lab 098](labs/098-postgresql-reliability-automation-continuous-validation-and-operational-excellence-lab.md) |
| 099 | [PostgreSQL Enterprise Reliability Engineering and Operational Acceptance Project](chapters/099-postgresql-enterprise-reliability-engineering-and-operational-acceptance-project.md) | [Lab 099](labs/099-postgresql-enterprise-reliability-engineering-and-operational-acceptance-project-lab.md) |
| 100 | [PostgreSQL End-to-End Production Reliability and Recovery Final Capstone](chapters/100-postgresql-end-to-end-production-reliability-and-recovery-final-capstone.md) | [Lab 100](labs/100-postgresql-end-to-end-production-reliability-and-recovery-final-capstone-lab.md) |

## Required operational deliverables

- Architecture and dependency diagram; database, role, extension and configuration inventory.
- Service objectives, baseline workload results and a capacity forecast.
- Dashboard and actionable alerts with owners and linked runbooks.
- Backup policy, retention model, restore evidence and measured RPO/RTO.
- Failover, fencing, rejoin and client reconnection procedures.
- Security baseline, access review and credential/certificate rotation procedure.
- Upgrade and migration plans with explicit rollback boundaries.
- Incident evidence template, escalation map, RCA and tracked preventive actions.

## Capstone acceptance criteria

1. A representative workload runs with agreed latency, throughput and availability targets.
2. Blocking, connection exhaustion, replication interruption and controlled storage pressure are detected and diagnosed from evidence.
3. An isolated restore recovers the expected data and roles; achieved RPO/RTO are recorded.
4. A failover exercise demonstrates a single writable primary and successful client reconnection.
5. A rehearsed maintenance or upgrade change passes prechecks and post-change verification.
6. Dashboards, alerts, runbooks and handover material allow another operator to repeat the procedures.

## Evidence and maintenance

Use the [course index](README.md) for navigation. Review prerequisites, commands, interpretation, cleanup and evidence for each lab. Record the exact environment and remaining gaps in the [tracker](PROGRESS.md). Require every mandatory control in the [final capstone](chapters/100-postgresql-end-to-end-production-reliability-and-recovery-final-capstone.md) before technical acceptance. Publishing a lesson does not certify execution.
