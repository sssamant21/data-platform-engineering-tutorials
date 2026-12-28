# Apache Kafka engineering · Edition 2

**Master table of contents** · Draft edition · 20 parts · 120 drafted chapters

[Validation tracker](VALIDATION.md) · [Curriculum design](CURRICULUM.md) · [Edition 1 mapping](MIGRATION.md) · [Existing course](../README.md)

Follow an order from checkout to a live dashboard. Learn where a record goes, why a payment might appear twice, and how to establish what survived an outage. Finish by defending a deployment decision with evidence.

## From beginner to professional

Start with [001 · What is Apache Kafka?](001-what-is-apache-kafka.md) even if you have never worked with a server. The first twelve chapters can be completed without installing software.

| Level | Chapters | What you will be able to do |
|---|---|---|
| Beginner | 001–012 | Explain Kafka, draw a cluster and trace events on paper. |
| Guided practice | 013–036 | Build a lab, send and read records, and explain failures using supplied evidence. |
| Intermediate | 037–060 | Operate a cluster, control access, measure capacity and build alerts. |
| Advanced | 061–096 | Diagnose outages, rehearse recovery, integrate applications and automate changes. |
| Professional | 097–120 | Evaluate cloud options, operate a project under load and defend a release decision. |

Parts 17–19 are alternative cloud tracks for the final project. Choose one or study all three. Experienced operators can use the prerequisite column to find an entry point. Numbers in that column refer to parts. Each sixth chapter is a practical checkpoint. Chapter numbers belong to this edition and do not link to old lessons.

## Course map

| Part | Chapters | Subject | Prerequisites |
|---|---|---|---|
| [01](#part-01) | 001–006 | Kafka fundamentals and distributed systems | No Kafka experience |
| [02](#part-02) | 007–012 | Kafka architecture and internals | 01 |
| [03](#part-03) | 013–018 | Installation and first deployment | 02 |
| [04](#part-04) | 019–024 | Topics, replication and storage | 03 |
| [05](#part-05) | 025–030 | Producers, consumers and delivery semantics | 04 |
| [06](#part-06) | 031–036 | KRaft metadata and controller operations | 04 |
| [07](#part-07) | 037–042 | Kubernetes and Strimzi administration | 05, 06 |
| [08](#part-08) | 043–048 | Networking, security and governance | 07 |
| [09](#part-09) | 049–054 | Performance, capacity and cost | 08 |
| [10](#part-10) | 055–060 | Observability and service reliability | 08 |
| [11](#part-11) | 061–066 | Administration and maintenance | 09, 10 |
| [12](#part-12) | 067–072 | Troubleshooting and incident response | 11 |
| [13](#part-13) | 073–078 | High availability and disaster recovery | 12 |
| [14](#part-14) | 079–084 | Kafka Connect and change data capture | 10 |
| [15](#part-15) | 085–090 | Schemas and Kafka Streams | 14 |
| [16](#part-16) | 091–096 | Automation, Terraform and GitOps | 11 |
| [17](#part-17) | 097–102 | AWS and Amazon MSK | 13, 16 |
| [18](#part-18) | 103–108 | Azure, AKS and Event Hubs | 13, 16 |
| [19](#part-19) | 109–114 | Google Cloud and managed Kafka | 13, 16 |
| [20](#part-20) | 115–120 | Enterprise architecture and final project | 13, 15, 16 and one of 17–19 |

## Part 01

**Kafka fundamentals and distributed systems**

| Chapter | Lesson | What you will demonstrate |
|---|---|---|
| 001 | [What is Apache Kafka?](001-what-is-apache-kafka.md) | Explain event streaming, a distributed environment and the roles of brokers, producers and consumers. |
| 002 | [When a business event becomes a record](002-when-a-business-event-becomes-a-record.md) | Turn an order confirmation into an immutable event with an ID, key and timestamp. |
| 003 | [Requests, queues and replayable logs](003-requests-queues-and-replayable-logs.md) | Choose a transport for checkout, email and analytics and explain the trade-offs. |
| 004 | [Latency, throughput and backlog](004-latency-throughput-and-backlog.md) | Calculate how long a consumer takes to drain a backlog while new events arrive. |
| 005 | [Partial failures, time and event ordering](005-partial-failures-time-and-event-ordering.md) | Reconstruct two order histories and explain what remains uncertain after a lost acknowledgement. |
| 006 | **[Design an order event stream](006-design-an-order-event-stream.md)** | Submit a paper design with replay requirements and a duplicate-handling rule. |

[Course map](#course-map)

## Part 02

**Kafka architecture and internals**

| Chapter | Lesson | What you will demonstrate |
|---|---|---|
| 007 | [Clusters, brokers and client discovery](007-clusters-brokers-and-client-discovery.md) | Draw the path from bootstrap connection to partition leader. |
| 008 | [Topics, partitions and offsets](008-topics-partitions-and-offsets.md) | Locate a record using topic, partition and offset. |
| 009 | [Keys and partition selection](009-keys-and-partition-selection.md) | Predict which records must share a partition for a given ordering requirement. |
| 010 | [Partition leaders, followers and replication](010-partition-leaders-followers-and-replication.md) | Trace a write through three replicas. |
| 011 | [Consumer groups and independent replay](011-consumer-groups-and-independent-replay.md) | Assign six partitions to four consumers and explain idle capacity after scaling. |
| 012 | **[Read a Kafka metadata snapshot](012-read-a-kafka-metadata-snapshot.md)** | Use supplied metadata to identify leaders, replicas, groups and a failure risk. |

[Course map](#course-map)

## Part 03

**Installation and first deployment**

| Chapter | Lesson | What you will demonstrate |
|---|---|---|
| 013 | [Build a disposable Kubernetes workspace](013-build-a-disposable-kubernetes-workspace.md) | Verify context, permissions, storage class and available resources. |
| 014 | [Select compatible releases](014-select-compatible-releases.md) | Record a supported Kubernetes, Strimzi, Kafka and client combination. |
| 015 | [Install the Strimzi Cluster Operator](015-install-the-strimzi-cluster-operator.md) | Verify watched namespaces, CRDs and reconciliation events. |
| 016 | [Bootstrap a KRaft cluster](016-bootstrap-a-kraft-cluster.md) | Deploy node pools and inspect controller, broker, Service and PVC status. |
| 017 | [Create a topic and exchange keyed events](017-create-a-topic-and-exchange-keyed-events.md) | Read two synthetic orders and capture their partition and offset. |
| 018 | **[Rebuild the lab from a clean environment](018-rebuild-the-lab-from-a-clean-environment.md)** | Repeat the smoke test and inventory all resources before cleanup. |

[Course map](#course-map)

## Part 04

**Topics, replication and storage**

| Chapter | Lesson | What you will demonstrate |
|---|---|---|
| 019 | [Topic design and partition growth](019-topic-design-and-partition-growth.md) | Size a topic and show how expansion can change key placement. |
| 020 | [Replica placement and in-sync replicas](020-replica-placement-and-in-sync-replicas.md) | Predict write availability from ISR size, minimum ISR and acknowledgements. |
| 021 | [Log segments, indexes and retention](021-log-segments-indexes-and-retention.md) | Explain why a record can outlive its configured retention interval. |
| 022 | [Compaction, tombstones and state reconstruction](022-compaction-tombstones-and-state-reconstruction.md) | Rebuild a customer view from a compacted log example. |
| 023 | [Tiered storage and remote reads](023-tiered-storage-and-remote-reads.md) | Trace local and remote segment lifecycles and check implementation support. |
| 024 | **[Investigate missing history](024-investigate-missing-history.md)** | Use segment evidence to distinguish deletion, compaction and an offset error. |

[Course map](#course-map)

## Part 05

**Producers, consumers and delivery semantics**

| Chapter | Lesson | What you will demonstrate |
|---|---|---|
| 025 | [Producer buffers, batching and acknowledgements](025-producer-buffers-batching-and-acknowledgements.md) | Trace a record from serialization to broker response. |
| 026 | [Retries, idempotence and ordering](026-retries-idempotence-and-ordering.md) | Separate a transport retry from an application resubmission. |
| 027 | [Consumer polling and offset commits](027-consumer-polling-and-offset-commits.md) | Mark the crash windows that cause loss or replay. |
| 028 | [Group coordination and rebalancing](028-group-coordination-and-rebalancing.md) | Explain an assignment change from consumer logs and protocol settings. |
| 029 | [Transactions and external side effects](029-transactions-and-external-side-effects.md) | Define the atomic boundary of a Kafka read-process-write transaction. |
| 030 | **[Replay a failed payment workflow](030-replay-a-failed-payment-workflow.md)** | Reconcile input IDs with an idempotent mock payment ledger after restart. |

[Course map](#course-map)

## Part 06

**KRaft metadata and controller operations**

| Chapter | Lesson | What you will demonstrate |
|---|---|---|
| 031 | [Controller roles and quorum membership](031-controller-roles-and-quorum-membership.md) | Map node IDs to voters and identify the active controller. |
| 032 | [Metadata records, snapshots and epochs](032-metadata-records-snapshots-and-epochs.md) | Explain how a recovering controller catches up. |
| 033 | [Quorum elections and majority loss](033-quorum-elections-and-majority-loss.md) | Predict which operations can continue during a controller outage. |
| 034 | [Inspect quorum health](034-inspect-quorum-health.md) | Interpret leader epoch, voter status and replication lag from CLI output. |
| 035 | [Controller maintenance and membership changes](035-controller-maintenance-and-membership-changes.md) | Write a release-specific maintenance plan with stop conditions. |
| 036 | **[Diagnose a stalled metadata change](036-diagnose-a-stalled-metadata-change.md)** | Distinguish a quorum incident from an unavailable partition leader. |

[Course map](#course-map)

## Part 07

**Kubernetes and Strimzi administration**

| Chapter | Lesson | What you will demonstrate |
|---|---|---|
| 037 | [Reconciliation and resource ownership](037-reconciliation-and-resource-ownership.md) | Trace a desired configuration through operator status and generated resources. |
| 038 | [Node pools, scheduling and rack awareness](038-node-pools-scheduling-and-rack-awareness.md) | Verify replica placement against actual worker failure domains. |
| 039 | [Persistent volumes and reclaim policies](039-persistent-volumes-and-reclaim-policies.md) | Map each broker to its claims and predict the effect of deletion. |
| 040 | [Requests, limits and disruption budgets](040-requests-limits-and-disruption-budgets.md) | Identify why a planned node drain is blocked. |
| 041 | [Scaling and partition reassignment](041-scaling-and-partition-reassignment.md) | Plan a broker addition and estimate data movement before rebalancing. |
| 042 | **[Review a maintenance window](042-review-a-maintenance-window.md)** | Submit placement checks, a drain sequence and explicit abort thresholds. |

[Course map](#course-map)

## Part 08

**Networking, security and governance**

| Chapter | Lesson | What you will demonstrate |
|---|---|---|
| 043 | [Listeners, DNS and network policies](043-listeners-dns-and-network-policies.md) | Test bootstrap and advertised endpoints from the client network. |
| 044 | [TLS trust, identity and certificate rotation](044-tls-trust-identity-and-certificate-rotation.md) | Verify a certificate chain and plan a staged trust rollover. |
| 045 | [SASL, SCRAM and OAuth](045-sasl-scram-and-oauth.md) | Select an identity mechanism and document credential ownership. |
| 046 | [ACLs and tenant isolation](046-acls-and-tenant-isolation.md) | Demonstrate an allowed write and a denied cross-tenant read. |
| 047 | [Privacy, retention and audit evidence](047-privacy-retention-and-audit-evidence.md) | Map sensitive fields to access, disposal and evidence requirements. |
| 048 | **[Rotate a client identity](048-rotate-a-client-identity.md)** | Prove client continuity and revocation of the retired identity in isolation. |

[Course map](#course-map)

## Part 09

**Performance, capacity and cost**

| Chapter | Lesson | What you will demonstrate |
|---|---|---|
| 049 | [Workload profiles and benchmark design](049-workload-profiles-and-benchmark-design.md) | Define a repeatable workload with payload distribution and latency targets. |
| 050 | [Producer batching and compression](050-producer-batching-and-compression.md) | Compare throughput, CPU and tail latency across two configurations. |
| 051 | [Consumer fetch tuning and parallelism](051-consumer-fetch-tuning-and-parallelism.md) | Find the limit imposed by partition count and processing time. |
| 052 | [Broker CPU, JVM, network and disk](052-broker-cpu-jvm-network-and-disk.md) | Correlate saturation with request latency under controlled load. |
| 053 | [Storage forecasting and cloud cost](053-storage-forecasting-and-cloud-cost.md) | Calculate replicated bytes, headroom, recovery traffic and monthly cost. |
| 054 | **[Defend a capacity recommendation](054-defend-a-capacity-recommendation.md)** | Compare measured peak load with a failure scenario and state uncertainty. |

[Course map](#course-map)

## Part 10

**Observability and service reliability**

| Chapter | Lesson | What you will demonstrate |
|---|---|---|
| 055 | [JMX, Prometheus and metric collection](055-jmx-prometheus-and-metric-collection.md) | Verify a scrape target and distinguish missing samples from zero traffic. |
| 056 | [Broker and controller dashboards](056-broker-and-controller-dashboards.md) | Build Grafana panels for availability, replication and quorum health. |
| 057 | [Client lag and event freshness](057-client-lag-and-event-freshness.md) | Explain a stale pipeline whose committed lag is low. |
| 058 | [Logs, traces and OpenTelemetry](058-logs-traces-and-opentelemetry.md) | Correlate a synthetic event across producer and consumer without exposing payloads. |
| 059 | [Service objectives, error budgets and burn rates](059-service-objectives-error-budgets-and-burn-rates.md) | Calculate budget consumption and define an actionable page. |
| 060 | **[Detect a delayed order pipeline](060-detect-a-delayed-order-pipeline.md)** | Demonstrate alert firing, diagnosis and recovery using a timed scenario. |

[Course map](#course-map)

## Part 11

**Administration and maintenance**

| Chapter | Lesson | What you will demonstrate |
|---|---|---|
| 061 | [Configuration sources and dynamic changes](061-configuration-sources-and-dynamic-changes.md) | Identify the effective setting and its owner before proposing an edit. |
| 062 | [Topic and consumer group administration](062-topic-and-consumer-group-administration.md) | Preview a reset for an inactive lab group and preserve its original offsets. |
| 063 | [Rolling maintenance and broker recovery](063-rolling-maintenance-and-broker-recovery.md) | Sequence a restart with replication and client health checks. |
| 064 | [Version upgrades and feature levels](064-version-upgrades-and-feature-levels.md) | Document compatibility, upgrade order and the last reversible step. |
| 065 | [Backup scope and restore rehearsal](065-backup-scope-and-restore-rehearsal.md) | Restore configuration and sample data separately and verify both. |
| 066 | **[Execute a controlled change](066-execute-a-controlled-change.md)** | Compare service indicators before and after a lab change and exercise rollback. |

[Course map](#course-map)

## Part 12

**Troubleshooting and incident response**

| Chapter | Lesson | What you will demonstrate |
|---|---|---|
| 067 | [Triage, escalation and incident command](067-triage-escalation-and-incident-command.md) | Build an impact statement and timeline from a synthetic alert. |
| 068 | [Broker, quorum and storage failures](068-broker-quorum-and-storage-failures.md) | Separate disk pressure, unavailable replicas and controller instability. |
| 069 | [Producer errors and consumer stalls](069-producer-errors-and-consumer-stalls.md) | Trace a timeout to the failing stage with client metrics. |
| 070 | [DNS, TLS, authentication and authorization errors](070-dns-tls-authentication-and-authorization-errors.md) | Classify four client errors by connection stage. |
| 071 | [Recovery verification and blameless reviews](071-recovery-verification-and-blameless-reviews.md) | Define recovery evidence and assign preventive actions. |
| 072 | **[Run an on-call simulation](072-run-an-on-call-simulation.md)** | Deliver a status update, incident timeline and evidence-backed root cause. |

[Course map](#course-map)

## Part 13

**High availability and disaster recovery**

| Chapter | Lesson | What you will demonstrate |
|---|---|---|
| 073 | [Availability zones and correlated failures](073-availability-zones-and-correlated-failures.md) | Find shared dependencies in an apparently redundant topology. |
| 074 | [Recovery objectives and replication strategy](074-recovery-objectives-and-replication-strategy.md) | Translate a business tolerance into measurable RPO and RTO. |
| 075 | [MirrorMaker 2 and offset translation](075-mirrormaker-2-and-offset-translation.md) | Compare source and target positions and identify possible replay. |
| 076 | [Cutover, fencing and failback](076-cutover-fencing-and-failback.md) | Design a sequence that prevents simultaneous writers during recovery. |
| 077 | [Safe failure injection and game days](077-safe-failure-injection-and-game-days.md) | Define scope, abort signals, observers and restoration steps. |
| 078 | **[Rehearse a regional outage](078-rehearse-a-regional-outage.md)** | Measure recovery time and reconcile missing and duplicate event IDs. |

[Course map](#course-map)

## Part 14

**Kafka Connect and change data capture**

| Chapter | Lesson | What you will demonstrate |
|---|---|---|
| 079 | [Workers, tasks and internal topics](079-workers-tasks-and-internal-topics.md) | Trace connector state through a worker restart. |
| 080 | [Source and sink connector lifecycles](080-source-and-sink-connector-lifecycles.md) | Follow one database row through a connector pair using a fixed schema. |
| 081 | [Debezium snapshots and transaction logs](081-debezium-snapshots-and-transaction-logs.md) | Locate the transition from snapshot to ongoing changes. |
| 082 | [Backpressure, retries and dead-letter queues](082-backpressure-retries-and-dead-letter-queues.md) | Separate a malformed record from a transient sink outage. |
| 083 | [Database log retention and restart safety](083-database-log-retention-and-restart-safety.md) | Estimate the outage window before a source needs a new snapshot. |
| 084 | **[Recover a stalled CDC pipeline](084-recover-a-stalled-cdc-pipeline.md)** | Reconcile inserts, updates and deletes against a disposable source table. |

[Course map](#course-map)

## Part 15

**Schemas and Kafka Streams**

| Chapter | Lesson | What you will demonstrate |
|---|---|---|
| 085 | [Event contracts and schema registries](085-event-contracts-and-schema-registries.md) | Compare Avro, Protobuf and JSON Schema with one order contract. |
| 086 | [Compatibility and rollout order](086-compatibility-and-rollout-order.md) | Test old and new readers against both event versions. |
| 087 | [Streams topologies and repartitioning](087-streams-topologies-and-repartitioning.md) | Trace a key change through processor nodes and internal topics. |
| 088 | [Event time, windows and joins](088-event-time-windows-and-joins.md) | Predict how late events affect a windowed order total. |
| 089 | [State stores, changelogs and transactions](089-state-stores-changelogs-and-transactions.md) | Explain recovery and the scope of exactly-once processing. |
| 090 | **[Recover a stateful application](090-recover-a-stateful-application.md)** | Compare restored aggregates with an independent event replay. |

[Course map](#course-map)

## Part 16

**Automation, Terraform and GitOps**

| Chapter | Lesson | What you will demonstrate |
|---|---|---|
| 091 | [Operational toil and automation boundaries](091-operational-toil-and-automation-boundaries.md) | Choose a recurring task and define when automation must stop. |
| 092 | [Bash and Python health checks](092-bash-and-python-health-checks.md) | Test success, partial failure, timeout and wrong-context cases. |
| 093 | [Terraform state and infrastructure ownership](093-terraform-state-and-infrastructure-ownership.md) | Review a plan for destructive changes and overlapping ownership. |
| 094 | [Argo CD reconciliation and drift](094-argo-cd-reconciliation-and-drift.md) | Trace a Git change through Strimzi to the running cluster. |
| 095 | [CI policy checks and progressive delivery](095-ci-policy-checks-and-progressive-delivery.md) | Reject an unsafe manifest and justify the rollout sequence. |
| 096 | **[Recover from a failed release](096-recover-from-a-failed-release.md)** | Revert a change and verify service health and configuration convergence. |

[Course map](#course-map)

## Part 17

**AWS and Amazon MSK**

| Chapter | Lesson | What you will demonstrate |
|---|---|---|
| 097 | [EKS with Strimzi and Amazon MSK](097-eks-with-strimzi-and-amazon-msk.md) | Compare operational responsibilities and service models. |
| 098 | [VPC connectivity and client identity](098-vpc-connectivity-and-client-identity.md) | Map client paths, security groups and authentication requirements. |
| 099 | [Provisioning and configuration](099-provisioning-and-configuration.md) | Review an MSK plan with version, capacity and storage choices. |
| 100 | [CloudWatch, scaling and spend](100-cloudwatch-scaling-and-spend.md) | Explain a throughput change using service metrics and cost drivers. |
| 101 | [Maintenance and regional recovery](101-maintenance-and-regional-recovery.md) | Identify provider-managed actions and customer recovery responsibilities. |
| 102 | **[Review an AWS deployment](102-review-an-aws-deployment.md)** | Submit a connectivity test plan, incident response and cost estimate. |

[Course map](#course-map)

## Part 18

**Azure, AKS and Event Hubs**

| Chapter | Lesson | What you will demonstrate |
|---|---|---|
| 103 | [AKS with Strimzi and Azure Event Hubs](103-aks-with-strimzi-and-azure-event-hubs.md) | Choose between broker control and a managed Kafka protocol endpoint. |
| 104 | [AKS networking, storage and placement](104-aks-networking-storage-and-placement.md) | Review a zone-aware cluster plan and its disk dependencies. |
| 105 | [Microsoft Entra ID, TLS and authorization](105-microsoft-entra-id-tls-and-authorization.md) | Map client identities to the correct service permissions. |
| 106 | [Kafka client compatibility and migration](106-kafka-client-compatibility-and-migration.md) | Test required producer, consumer and administration APIs separately. |
| 107 | [Azure Monitor, capacity and resilience](107-azure-monitor-capacity-and-resilience.md) | Compare telemetry, quotas, cost and recovery options by platform. |
| 108 | **[Review an Azure migration](108-review-an-azure-migration.md)** | Document compatibility gaps, cutover criteria and a tested or simulated fallback. |

[Course map](#course-map)

## Part 19

**Google Cloud and managed Kafka**

| Chapter | Lesson | What you will demonstrate |
|---|---|---|
| 109 | [GKE with Strimzi and Managed Service for Apache Kafka](109-gke-with-strimzi-and-managed-service-for-apache-kafka.md) | Assign infrastructure, upgrade and client responsibilities. |
| 110 | [GKE placement and networking](110-gke-placement-and-networking.md) | Trace access from a workload to brokers across zones. |
| 111 | [IAM, TLS and Kafka permissions](111-iam-tls-and-kafka-permissions.md) | Determine the identity and permissions needed by a sample client. |
| 112 | [Managed provisioning and client compatibility](112-managed-provisioning-and-client-compatibility.md) | Check supported operations against the workload requirements. |
| 113 | [Cloud Monitoring, capacity and cost](113-cloud-monitoring-capacity-and-cost.md) | Use metrics to explain a quota or throughput constraint. |
| 114 | **[Review a Google Cloud deployment](114-review-a-google-cloud-deployment.md)** | Submit an incident drill, zonal failure analysis and cleanup evidence. |

[Course map](#course-map)

## Part 20

**Enterprise architecture and final project**

| Chapter | Lesson | What you will demonstrate |
|---|---|---|
| 115 | [Business requirements and architecture decisions](115-business-requirements-and-architecture-decisions.md) | Document owners, load, data classification and recovery targets. |
| 116 | [Build the order platform](116-build-the-order-platform.md) | Deploy the baseline from version-controlled manifests and record versions. |
| 117 | [Integrate CDC and streaming analytics](117-integrate-cdc-and-streaming-analytics.md) | Reconcile source rows, published events and aggregate results. |
| 118 | [Operate under peak load](118-operate-under-peak-load.md) | Measure latency and freshness while investigating a simulated incident. |
| 119 | [Upgrade and recover the platform](119-upgrade-and-recover-the-platform.md) | Compare recovery measurements with targets and explain residual risks. |
| 120 | **[Defend the production readiness decision](120-defend-the-production-readiness-decision.md)** | Present evidence, unresolved risks and a justified release or hold decision. |

[Course map](#course-map)
