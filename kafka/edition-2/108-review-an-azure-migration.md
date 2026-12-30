# Chapter 108 — Review an Azure migration

[Previous · 107](107-azure-monitor-capacity-and-resilience.md) · [Master contents](MASTER-TOC.md#part-18) · Part 18 · Azure, AKS and Event Hubs

**60 minutes** · Part 18 practical assessment · [Python 3.11+ fallback simulation](azure-fallback.py) · No cloud access required

## 1. Take the release request · 5 minutes

The orders team proposes moving from Apache Kafka on AKS with Strimzi to the Kafka endpoint of Azure Event Hubs Standard. The applications stay on AKS. Twelve partitions carry orders keyed by order ID. Each order must progress in sequence, and a retry must never issue a second refund.

Prepare a one-page review with three deliverables. Identify compatibility gaps, specify measurable cutover criteria and show how to fall back after the target accepts writes. Label each item as observed, simulated or pending. All supplied evidence is fictional.

| Evidence from the rehearsal | Observation |
|---|---|
| Client tests | A keyed send and fetch succeeded. A group restart test is pending. |
| Deployment | The startup job still attempts to set retention through Kafka AdminClient. |
| Identity | The dashboard can read orders. A test send by the dashboard timed out. |
| Capacity | The namespace has four TUs. Concurrent reads need 10.5 MB/s and 12,600 events/s. |
| Recovery | The team configured metadata geo-disaster recovery. It has no verified secondary event history. |
| Fallback | The source remains available. The proposed procedure changes the client endpoint back to Kafka. |

Record a provisional decision before reading the worked review. A successful send and fetch demonstrate only the operations actually exercised.

## 2. Submit the compatibility register · 15 minutes

For each row, write the gap, its owner, the next test and the evidence needed to close it. Use the following prompts.

| Area | Review question | Earlier lesson |
|---|---|---|
| Service model | Does any operational procedure require direct broker or replica control? | [103 · Platform choice](103-aks-with-strimzi-and-azure-event-hubs.md) |
| Source readiness | Can the original brokers recover on eligible nodes with their existing disks, and can clients reach every advertised endpoint? | [104 · Placement](104-aks-networking-storage-and-placement.md) |
| Access | Can the intended reader consume orders while a forbidden send receives an explicit authorization denial? | [105 · Client identity](105-microsoft-entra-id-tls-and-authorization.md) |
| Compatibility | Can a cold start, group rebalance, restart and controlled retry complete with the approved deployment workflow? | [106 · Client migration](106-kafka-client-compatibility-and-migration.md) |
| Capacity and recovery | Can replay and live traffic meet their deadlines together, and what data survives loss of a Region? | [107 · Resilience](107-azure-monitor-capacity-and-resilience.md) |

The dashboard freshness objective for this exercise is 30 seconds or less throughout a one-hour replay of 32,400 MB. The team also requires 60 hours of retained history. Regional recovery must restore service within 15 minutes with no more than 60 seconds of potential data exposure.

**Calculate the minimum.** Assume total ingress of 1.5 MB/s and 1,800 events/s. Use Chapter 107's four rate limits to calculate the minimum TU count for the proposed reads and writes. Explain why a capacity calculation cannot substitute for the concurrent replay test.

## 3. Define a cutover the team can stop · 15 minutes

A **cutover boundary** identifies the last source events the target must contain before accepting new production orders. For each partition, record its source identity, the agreed end position and the accepted event IDs at the boundary. Track target positions independently. Equal offset numbers across systems do not establish matching histories.

| Stage | Who acts | Evidence or stop condition |
|---|---|---|
| Shadow run | Data owner | Keep Kafka authoritative. Copy a bounded interval to an isolated target sink. Reconcile keys, contents, counts and per-order sequence. Stop on an unexplained difference. |
| Readiness | Platform and application owners | Verify all twelve partitions, effective retention, identity tests, restart behavior, concurrent load and a viable source recovery path. Hold if evidence is missing. |
| Freeze | Incident lead | Prevent source producers from accepting more orders, drain in-flight requests and resolve uncertain acknowledgments against the ledger. Avoid two active writers. |
| Catch-up | Data owner | Check each final source boundary on the target. Record sink progress and target consumer starting positions. Stop the shadow copy at the agreed boundary. |
| Switch | Release owner | Transfer write authority once. Use one production processing path. Trace a unique order through the new path and verify exactly one business effect. |
| Observe | On-call team | Monitor freshness, errors, lag and order reconciliation. Keep the source recoverable for the agreed fallback period. |

**Decide where the failure occurred.** Before the target accepts any writes, verify that no target-only accepts or effects exist and that the target is fenced before restoring source authority. After even one target acceptance, account for those events first. If the final boundary is unknown, keep writes paused under this exercise's single-writer policy and escalate to the incident lead.

## 4. Run a fallback after new writes · 15 minutes

Use a separate hypothetical rehearsal in which the earlier gates have been cleared. The six events from Chapter 106 are already present on both sides. An independent acceptance ledger records three additional target-only events before the dashboard exceeds its freshness objective.

| Event ID | Order | State | Already applied to the production sink? |
|---|---|---|---|
| A4 | A | delivered | Yes |
| B4 | B | delivered | Yes |
| B5 | B | returned | No |

The target export arrives as B4, A4, B5. This interleaving preserves the required order for B. Predict how many events must be restored to the source and how many new business effects the sink should apply.

Save [azure-fallback.py](azure-fallback.py) and run it from its directory. It needs only the Python standard library.

```bash
python3 azure-fallback.py
```

Expected output

```text
A REVIEW restored=3 new_effects=1
B HOLD writers
C HOLD boundary
D HOLD source
E HOLD evidence
F HOLD missing
G HOLD duplicate
H HOLD identity or content
I HOLD sequence
J HOLD sink prefix
K REVIEW restored=3 new_effects=3
L REVIEW restored=3 new_effects=0
M REVIEW restored=1 new_effects=1
N REVIEW restored=0 new_effects=3
O HOLD source prefix
P HOLD evidence
PASS 16 scenarios and 48 replay combinations
```

**Read case A carefully.** The recovered source needs all three events. Writing only B5 would leave its history incomplete. The sink has already applied A4 and B4, so only B5 should cause a new effect. In K the sink has no receipts for this interval and needs all three effects. A fully reconciled sink needs zero additional effects in L.

Cases B–E stop on missing control or evidence. Cases F–I catch a missing event, a duplicate, altered content and reversed order. J shows a sink that already applied B5 without B4. Investigate that business inconsistency before replaying anything.

**Retry after partial restoration.** In M, source readback already shows B4 and A4. Restore only B5. In N the source already has all three events but the sink still needs all three effects. Checking only newly restored records would skip that work. In O the source shows B5 without B4, so an append would violate the required order. In P there is no source readback. Hold both cases.

The script also checks all six export orders against eight subsets of prior sink effects with an initially empty source interval. It models restoration in memory. `source_prior=()` means a verified empty interval. Use `None` for missing evidence. It cannot fence writers or guarantee atomic updates. A real retry must inspect what the source already contains, preserve event IDs and use durable deduplication tied to the business update. A process-local set cannot protect a refund across a crash.

**Fallback handoff.** Fence both production write paths and pause competing sink workers. Preserve the final target ledger. Verify source readiness and restore missing history through an authorized recovery path. Read it back before resuming one consumer path from a verified boundary. Reconcile durable effects, transfer write authority back to Kafka and verify new orders. Keep the target fenced until the incident lead closes the recovery review.

**Distinguish retries from conflicts.** A second B4 with the same order and state is a retry. A second B4 with changed state is a conflict. In the SQLite rehearsal, the transaction inserts B5 and then encounters a conflicting B4. It must roll back B5 as well. Recheck durable effects against the independent ledger before retrying the interval.

## 5. Defend the decision · 10 minutes

### Worked review

**Hold the original request.** The fallback exercise shows a possible recovery strategy, while the release evidence still has gaps.

- **Application owner.** Exercise a group restart and retry after a sink write. Verify all accepted event IDs and one effect per event. Move retention configuration to the Azure management workflow and confirm the application starts without the old AdminClient update.
- **Identity owner.** Repeat the forbidden send in an isolated environment. Require an explicit denial from the intended service and a successful authorized read. The timeout is inconclusive.
- **Platform owner.** The four TU requirements round up to 2, 2, 6 and 4. Start the benchmark at six TUs. Demonstrate the one-hour replay, dashboard freshness within 30 seconds and the full retention window.
- **Recovery owner.** Metadata geo-disaster recovery does not replicate event data. Verify an independent data recovery path or evaluate a service tier with data replication. Confirm access on the recovery namespace separately. Entity role assignments do not follow the metadata pairing. Rehearse the regional targets separately from migration fallback.
- **Incident lead.** Prove the source can take traffic again after target-only writes. Obtain evidence of writer control, boundary reconciliation, actual restoration time and downstream correctness.

### Score the submission

Award two points per area for a correct decision with evidence and an owner, one for an incomplete explanation and zero for an omission.

| Area | Full-credit evidence |
|---|---|
| Compatibility | Separates data operations from deployment and restart dependencies |
| Identity | Distinguishes a denial from a failed connection |
| Capacity | Computes the limiting rate and states both workload deadlines |
| Cutover | Names the writer, stop conditions and per-partition evidence |
| Fallback | Restores three events, applies one new effect and identifies what remains untested |

A full score demonstrates a complete tabletop review. Production approval still requires live evidence for the proposed deployment.

**Lab observation.** The fallback drill started with B4 already restored to Kafka and A4 and B4 already applied in SQLite. The restart restored two missing source records and added one sink effect. A second application added zero effects. The single test writer stopped before the export. Distributed fencing remains a separate requirement.

### Primary references

- [Microsoft Learn — Kafka client configuration and administration limits](https://learn.microsoft.com/en-us/azure/event-hubs/apache-kafka-configurations)
- [Microsoft Learn — Microsoft Entra roles and scope](https://learn.microsoft.com/en-us/azure/event-hubs/authorize-access-azure-active-directory)
- [Microsoft Learn — Event Hubs throughput quotas](https://learn.microsoft.com/en-us/azure/event-hubs/event-hubs-quotas)
- [Microsoft Learn — Regional recovery and metadata replication](https://learn.microsoft.com/en-us/azure/reliability/reliability-event-hubs)

If this is your chosen cloud track, continue to [Chapter 115 and the final project](115-business-requirements-and-architecture-decisions.md). To compare providers, follow the numbered sequence.

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 109, GKE with Strimzi and Managed Service for Apache Kafka](109-gke-with-strimzi-and-managed-service-for-apache-kafka.md)
