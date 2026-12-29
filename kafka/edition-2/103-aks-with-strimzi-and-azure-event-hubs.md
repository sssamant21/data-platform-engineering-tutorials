# Chapter 103 — AKS with Strimzi and Azure Event Hubs

[Previous · 102](102-review-an-aws-deployment.md) · [Master contents](MASTER-TOC.md#part-18) · Part 18 · Azure, AKS and Event Hubs

**60 minutes** · Professional · [Python 3.11+ offline lab](azure-choice.py) · No Azure account required

## 1. Read the Azure proposal · 5 minutes

The orders team wants to run its dashboard on Azure Kubernetes Service (AKS). The application already uses a Kafka producer and a group consumer. It needs twelve partitions and 60 hours of history, including the recovery margin from Chapter 102. The team can support application incidents around the clock. Nobody owns an overnight Kafka broker rotation.

An architect asks, “If the consumer already speaks Kafka, can we point it at Azure Event Hubs and move on?”

First separate two decisions. Where will the application run? Who will operate the system that stores its events? The same application can run on AKS in both designs. Your task is to recommend the first design to test and name a requirement that would reverse your recommendation.

## 2. Identify the operating boundary · 10 minutes

**AKS Standard with Strimzi.** Azure manages the Kubernetes control plane. Your platform team installs Strimzi, an operator that reconciles declared Kubernetes resources with running Apache Kafka workloads. Your team chooses supported Kafka versions, plans broker placement and persistent storage, and owns recovery when a broker cannot start. The operator automates work while your team remains accountable for the result.

**Event Hubs Standard with the Kafka endpoint.** Microsoft operates the event streaming service. A namespace provides the service endpoint. An event hub inside the namespace holds a partitioned stream. Kafka clients can communicate with it through the Kafka protocol. Microsoft implements that protocol in Event Hubs. Your team has no Kafka broker pods or broker configuration files to administer there.

The two uses of *Standard* refer to different Azure products. This lesson compares one AKS operating mode with one Event Hubs pricing tier. Recheck capabilities if you change either choice.

| Decision | AKS with Strimzi | Event Hubs Standard |
|---|---|---|
| Where do orders go? | Topic `orders` on the Kafka cluster | Event hub `orders` in an Event Hubs namespace |
| How does the client connect? | A configured Kafka listener and reachable advertised broker addresses | The namespace's Kafka endpoint |
| Who handles infrastructure faults? | Platform team investigates Kafka pods, nodes and volumes, escalating Azure faults as needed | Microsoft operates the service. Your team checks service health, quotas, application behavior and support escalation |
| What controls capacity? | Broker resources, disks, partition layout and replication | Namespace throughput units, shared traffic and service limits |
| Who verifies recovery? | Application and data owners | Application and data owners |

A namespace plays a similar role to a cluster in the client connection model. That analogy ends when an operator asks for a broker ID, a specific replica assignment or a disk replacement.

## 3. Translate requirements before comparing products · 15 minutes

The AWS review specified three replicas and a minimum of two in-sync replicas. Ask the service owner what those settings were intended to achieve.

- If the requirement is **direct control** of Kafka replica assignments and broker settings, evaluate Apache Kafka on AKS. Verify the exact controls against the intended Strimzi and Kafka versions.
- If the requirement is **continued order processing during a fault**, define acceptable write interruption, maximum data exposure and the evidence needed to prove recovery. Evaluate each service against those outcomes. Do not claim that a managed service has reproduced the prior Kafka settings.

For the orders workload, record the following checks before selecting a platform.

| Requirement | First review | Evidence still needed |
|---|---|---|
| Twelve partitions | Within the documented Event Hubs Standard limit of 32 per event hub | Key distribution, ordering and consumer parallelism under load |
| 60 hours of retained history | Within the Standard maximum of seven days, or 168 hours | Configured retention, sufficient storage and a timed replay near the required age |
| Existing Kafka clients | Inventory the producer, consumer and administrative calls separately | Test exact client versions, configuration, error handling and restart behavior |
| No Kafka on-call rotation | The current team cannot cover the proposed self-operated Kafka deployment | A staffed ownership plan or a design with provider-operated infrastructure |
| Regional recovery | The prior drill set a 60-second RPO and 15-minute RTO | Azure-specific replication and recovery evidence, including downstream reconciliation |

The two quota comparisons eliminate obvious mismatches. Standard fixes the partition count when the event hub is created. An existing six-partition hub cannot expand in place to twelve. Provision a separate target and verify ordering, routing and replay boundaries before considering cutover. Quota comparisons cannot predict sustained performance. In particular, twelve partitions do not grant twelve throughput units. Other event hubs in the namespace may compete for the same capacity. Record the tier, Region and date when checking Microsoft's current limits.

**Practice question.** An engineer demonstrates one successful produce and fetch. Which tasks remain unproven? Start with group rebalancing, offset recovery, duplicate handling, administration operations and whether the oldest required order can be replayed before the recovery deadline.

## 4. Run the platform selection exercise · 20 minutes

Save [azure-choice.py](azure-choice.py) and open the `Requirements` class. Its defaults describe the orders team. The `staffed` field means an accountable team can operate Kafka on AKS. The `client_test` field represents evidence for the Event Hubs endpoint only.

Predict cases A, D and E. Then run the script from its directory.

```bash
python3 azure-choice.py
```

Read each output line as case, AKS with Strimzi, then Event Hubs Standard.

```text
A | HOLD staffing | TEST clients
B | HOLD staffing | EVALUATE
C | EVALUATE | EVALUATE
D | EVALUATE | EXCLUDE control
E | HOLD staffing | EXCLUDE control
F | EVALUATE | HOLD compatibility
G | EVALUATE | EVALUATE
H | EVALUATE | EXCLUDE limits
I | EVALUATE | EXCLUDE limits
J | UNKNOWN | UNKNOWN
PASS 10 scenarios and 6 invalid inputs
```

| Case | Interpretation |
|---|---|
| A | The team lacks broker coverage. Start with an isolated Event Hubs client test. |
| B–C | Passing the client test permits further Event Hubs evaluation. Adding Kafka staffing opens a second option. |
| D–E | Direct broker control rules out the managed endpoint. Without staffing, neither design is ready for the next step. |
| F | Investigate the failed client operation. Record its business purpose and whether a supported alternative exists. |
| G–I | The exact limits pass this narrow check. Either 33 partitions or 169 hours exceeds the selected tier's limit. Reassess the tier or design. |
| J | A missing retention requirement prevents a decision. Obtain the recovery owner's answer. |

**EVALUATE** means the candidate remains eligible for further work. The partition test assumes a new event hub. It does not verify the layout of an existing one. The script does not test Azure, measure capacity, compare costs or certify a migration. It reports the first applicable Event Hubs constraint. Record all constraints in the written review.

**Challenge.** In a scratch copy, change H from 33 partitions to 32. The original expectation should fail. Change H's expected Event Hubs result to `EVALUATE` and rerun. Explain why this change clears the quota check while the original workload still needs a throughput test.

**Test an existing destination.** In the worksheet, `existing_partitions=None` represents a new hub. For an existing Standard hub, supply its verified count. With twelve required partitions and six existing partitions, a successful client trial still yields `HOLD fixed partitions`. If inventory is unavailable, pause the review until you can distinguish a new destination from an existing one.

## 5. Defend the recommendation · 10 minutes

Submit a short decision record containing the selected experiment, the condition that would change it and a measurable acceptance test.

> Test Event Hubs Standard first. The orders team has no Kafka broker rotation, and the required partition count and history fit the published limits. The application owner will run the actual producer, group consumer and administration calls in an isolated namespace. The data owner will compare accepted order IDs with sink effects after a consumer restart and a 60-hour replay. If direct replica placement is mandatory, the platform owner must present a staffed Strimzi design before we proceed.

For the replay, start with known orders across all twelve partitions and an independently recorded acceptance ledger. Confirm that the oldest required records remain available, measure completion time and reconcile IDs and counts per key. Keep the existing source authoritative during evaluation and isolate the test sink from production side effects.

**Exit check.** Why can one producer send records successfully while the migration remains blocked? Explain which control belongs to the provider, which capability still needs a client test and which team owns the recovery result.

**Lab observation.** Two local Kafka clusters handled a twelve-partition migration with two active keys. The six test events matched. Keep the Event Hubs client test pending until the same clients and startup operations have run against the intended namespace.

### Primary references

- [Microsoft Learn — Standard partition limits](https://learn.microsoft.com/en-us/azure/event-hubs/event-hubs-faq)
- [Microsoft Learn — AKS control plane and operating modes](https://learn.microsoft.com/en-us/azure/aks/core-aks-concepts)
- [Strimzi — Deploying and managing Kafka on Kubernetes](https://strimzi.io/docs/operators/latest/deploying.html)
- [Microsoft Learn — Event Hubs Kafka protocol and concept mapping](https://learn.microsoft.com/en-us/azure/event-hubs/azure-event-hubs-apache-kafka-overview)
- [Microsoft Learn — Event Hubs Kafka compatibility FAQ](https://learn.microsoft.com/en-us/azure/event-hubs/apache-kafka-frequently-asked-questions)
- [Microsoft Learn — Tier quotas, partition counts and retention limits](https://learn.microsoft.com/en-us/azure/event-hubs/event-hubs-quotas)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 104, AKS networking, storage and placement](104-aks-networking-storage-and-placement.md)
