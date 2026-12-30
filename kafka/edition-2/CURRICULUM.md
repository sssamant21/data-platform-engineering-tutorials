# Curriculum design · Apache Kafka engineering

[Master contents](MASTER-TOC.md) · [Source mapping](MIGRATION.md) · [Course home](index.md)

**Published curriculum design** · December 24, 2026 · See the [validation tracker](VALIDATION.md) for chapter progress and execution evidence.

## From beginner to professional

| Level | Chapters | What you will be able to do |
|---|---|---|
| Beginner | 001–012 | Explain Kafka, draw a cluster and trace events on paper. |
| Guided practice | 013–036 | Build a lab, send and read records, and explain failures using supplied evidence. |
| Intermediate | 037–060 | Operate a cluster, control access, measure capacity and build alerts. |
| Advanced | 061–096 | Diagnose outages, rehearse recovery, integrate applications and automate changes. |
| Professional | 097–120 | Evaluate cloud options, operate a project under load and defend a release decision. |

### How teaching changes as learners progress

Use one recurring question at every level. What happens when a broker stops?

1. **Beginner** — Label a picture, cross out one broker and identify the surviving copies. Define each new term before asking learners to use it. Offer a paper route for every exercise.
2. **Guided practice** — Supply setup commands, sample output and a worked diagnosis. Introduce the shell, YAML, Kubernetes contexts and namespaces before the first deployment. Ask learners to explain each check before running it.
3. **Intermediate** — Provide the workload and targets. Ask learners to choose metrics, establish a baseline and identify the affected partitions. Show a worked solution after the attempt.
4. **Advanced** — Provide incomplete incident evidence. Learners test competing explanations, decide when to stop a change and demonstrate safe recovery. Use isolated drills or explicitly labelled simulations.
5. **Professional** — Provide business constraints and a budget. Learners justify the topology, measure recovery, communicate impact and defend a release or hold decision. Assess the evidence and the limits of the claim.

At each transition, use the preceding checkpoint as a readiness check. If learners cannot explain a result, point back to the worked example and offer a new scenario to try. Keep optional implementation detail separate from required beginner knowledge. The professional level describes the intended assessment standard. Completing written lessons alone does not establish production experience.

## The central problem

A customer places one order. Checkout reports success, the dashboard is stale, and a payment worker has received the same event twice. Which facts can the team prove?

Learners build a synthetic order platform in stages. They preserve event IDs across retries, group events by order ID, and compare a source ledger, Kafka records and a downstream view. A retry of the same event keeps its event ID. A new state transition gets a new ID. This distinction gives learners a way to test whether a duplicate became a second business action.

| Stage | Parts | Evidence to carry forward |
|---|---|---|
| Explain and deploy | 01–03 | Event contract, architecture sketch, version record and first keyed round trip |
| Understand behavior | 04–06 | Retention analysis, duplicate reconciliation and quorum diagnosis |
| Operate the cluster | 07–10 | Placement plan, access tests, capacity calculation and an alert with a runbook |
| Respond and recover | 11–13 | Reversible change, incident report and recovery measurements |
| Integrate and automate | 14–16 | CDC reconciliation, recovered stream state and reproducible deployment |
| Choose a provider | 17, 18 or 19 | Responsibility matrix, constraints, cost assumptions and exit plan |
| Defend the design | 20 | Working system, measured results, limitations and release decision |

## Learning paths

- **New to Kafka** — Complete Parts 01–03 in order. The first twelve lessons use worked examples and supplied data. Chapter 013 begins with a guided introduction to the tools needed for the lab.
- **DBRE or SRE** — Complete Parts 01–13 and 16. Prioritize outage diagnosis, storage budgets and maintenance. Add 14–15 and a cloud part for the final project.
- **Data or application engineer** — Complete Parts 01–08, 10 and 14–15. Focus on key selection, commit boundaries, CDC correctness and state recovery.
- **Cloud platform engineer** — Complete Parts 01–13 and 16 before choosing a provider. Use the same workload and recovery targets for comparisons. Complete Parts 14–15 before Part 20 if you skipped them on this path.
- **Full course** — Study all 120 chapters. The minimum final-project path covers 108 chapters including Part 20 and one cloud track. Experienced learners may demonstrate prerequisites by passing the corresponding checkpoints.

The full course lists 123 hours 30 minutes before setup and independent practice. Standard lessons and thirteen checkpoints take 60 minutes each. Chapters 006, 012, 018, 024, 030, 036 and 120 take 90 minutes each. Choosing one cloud track reduces the scheduled time to 111 hours 30 minutes. Reserve additional time for the final deployment and recovery exercises. These are planning estimates.

## Chapter writing standard

Each part has five teaching chapters and one assessed exercise. Organize a typical hour as follows.

| Minutes | Content |
|---|---|
| 0–5 | Learning objectives, prerequisites and an operational question |
| 5–20 | Definitions, architecture diagram, internal behavior and a worked example |
| 20–40 | Step-by-step implementation or guided analysis, expected output and validation |
| 40–50 | Failure case, common mistakes, monitoring, performance and production trade-offs |
| 50–60 | Recovery or rollback, cleanup, knowledge check, interview question and summary |

End with primary references, versions, validation status and navigation. Provide an answer key with reasoning. Use a worked decision or trace in conceptual lessons. Include a runbook with trigger, evidence, action, stop conditions, verification and escalation whenever a chapter changes system state.

### Example checkpoint for Chapter 006

Supply three input rows in arrival order.

| Event ID | Order ID | State | Business time (UTC) |
|---|---|---|---|
| e1 | o42 | created | 12:00 |
| e2 | o42 | paid | 12:01 |
| e2 | o42 | paid | 12:01 |

Ask learners to select a partition key, identify the repeated event without assuming its cause, sketch two independent consumers and explain what happens after a crash between payment and offset commit. A strong answer keys by order, uses a durable idempotency mechanism at the payment boundary, and shows how replay can rebuild the dashboard without charging again. Supply a separate provider ledger showing one successful capture. The expected reconciliation is three arrivals, two distinct events and one confirmed payment effect.

## Lab and version policy

| Environment | Intended use | Required evidence |
|---|---|---|
| Offline | Paper exercises, logs, mocked commands and configuration review | Fixture, expected result and limitations |
| Local Kubernetes | kind or minikube with Strimzi, KRaft and synthetic data | Context, resource budget, readiness and cleanup |
| Multi-worker lab | Separate broker and controller pools, persistent storage and verified placement | Failure domains, healthy baseline, abort criteria and recovery |
| Cloud sandbox | EKS or MSK, AKS or Event Hubs, GKE or managed Kafka | Region, identity, supported capabilities, cost ceiling and verified teardown |

Use Kafka 4.x with KRaft as the design baseline. Chapter 013 pins the tools and node image used to build the empty Kubernetes workspace. In Chapter 014, select and pin Kafka, Strimzi, served CRD API, Kubernetes, JDK, client versions and image digests together before deploying the operator or Kafka. Verify the combination against operator support and record the exact tested environment. Keep provider compatibility records separate. Kafka 4.1 references below provide initial reading only.

Use Bash for short checks, Python for reconciliation and automation, and Java for Kafka Streams and client internals. Introduce Prometheus and Grafana in Part 10, Terraform and Argo CD in Part 16. State which system owns each resource before changing it.

Use synthetic data and disposable resources. Verify the target context before writes. Keep credentials out of examples and evidence. Require isolated targets, impact limits, recovery steps and explicit stop conditions for disruption drills. Never infer zone resilience from multiple Pods on one worker. A recorded cloud walkthrough can satisfy a design exercise only. Label live operation separately.

## Assessment and review

Score checkpoints out of ten. Award two points each for causal explanation, correct execution or analysis, reproducible evidence, failure handling and clear communication. Require eight points and no unresolved unsafe action. A learner who detects an unsafe change and stops should receive credit for that decision.

For the final project, declare load, freshness, recovery point and recovery time targets before testing. Compare observed values with targets and reconcile missing and duplicate IDs. A well-supported hold decision can pass. Record any untested claim as open.

Track chapter drafting, source review, static checks, live execution, security review and publication independently. Record commit, versions, commands, outputs, reviewer and outstanding issues. Do not carry Edition 1 pass counts forward. Review the first six chapters together before expanding the template across later parts.

## Primary sources for authors

- [Apache Kafka KRaft operations](https://kafka.apache.org/41/operations/kraft/)
- [Strimzi release compatibility](https://strimzi.io/downloads/)
- [Amazon MSK developer guide](https://docs.aws.amazon.com/msk/latest/developerguide/what-is-msk.html)
- [Azure Event Hubs Kafka protocol support](https://learn.microsoft.com/en-us/azure/event-hubs/azure-event-hubs-apache-kafka-overview)
- [Google Cloud Managed Service for Apache Kafka overview](https://docs.cloud.google.com/managed-service-for-apache-kafka/docs/overview)
- [Apache Kafka introduction](https://kafka.apache.org/41/getting-started/introduction/)
