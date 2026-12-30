# Chapter 106 — Kafka client compatibility and migration

[Previous · 105](105-microsoft-entra-id-tls-and-authorization.md) · [Master contents](MASTER-TOC.md#part-18) · Part 18 · Azure, AKS and Event Hubs

**60 minutes** · Professional · [Python 3.11+ offline migration lab](kafka-migration.py) · No credentials required

## 1. Challenge the migration claim · 5 minutes

Checkout sends an order to an Azure Event Hubs Standard test namespace. The dashboard reads it. The deployment team declares the migration ready. Then its startup job tries to update topic retention through the Kafka administration client.

Who tested that job?

The source is Apache Kafka running on AKS with Strimzi. The proposed target is an event hub named `orders` with twelve partitions. The business requires 60 hours of replay history, ordered state transitions for each order and one downstream effect per accepted event. Your assignment is to decide which evidence would justify a migration rehearsal.

## 2. Inventory the clients · 10 minutes

A client contract lists the operations and behaviors an application relies on. Build it from the deployed application, its startup scripts and its operational tools. A dependency can be hidden in a framework that initializes topics before processing starts.

Record the exact client library and version, serializer, schema version, partition key, compression, acknowledgment mode, retry settings, group ID and authentication method. For each required call, identify an owner and a way to observe success. Record the Azure tier and test date alongside the results.

| Owner | Source behavior to inventory | Target question |
|---|---|---|
| Checkout | Keyed sends, headers, asynchronous acknowledgments and retries | Does every accepted event retain the intended key and content? |
| Dashboard | Group join, fetch, durable processing, commit and restart | Does processing resume without unexplained gaps or repeated business effects? |
| Deployment job | Describe the topic, verify partition count and configure retention | Which calls work through Kafka, and which require an Azure management workflow? |
| Data owner | Replay historical records and reconcile applied effects | Can the target reproduce the required history within the recovery deadline? |

For this Standard-tier exercise start with `compression.type=none`. Microsoft's Kafka overview limits Kafka compression support to Premium and Dedicated tiers. If the source uses compression, benchmark the changed traffic and message sizes. Revisit the capacity estimate before using the source's compressed rate in the target plan.

## 3. Test each interface separately · 15 minutes

Run the following as a test plan in an authorized isolated environment. Use a dedicated target event hub, test identities and an isolated sink. Keep the source authoritative. The Python exercise in section 4 evaluates supplied evidence without executing these APIs.

**Test an idle connection.** For Java producers and consumers, Microsoft recommends `metadata.max.age.ms=180000` and `connections.max.idle.ms=180000` for Event Hubs. Both are below the documented 240,000 ms idle boundary. Leave the test workload idle beyond four minutes, then send and read a uniquely identified record. Capture reconnect behavior, latency and any duplicate effect. Use the corresponding client-specific guidance for librdkafka.

### Producer

1. Publish a bounded batch with stable event IDs, order IDs as keys, sequence numbers, headers and representative payload sizes.
2. For Java `KafkaProducer.send()`, collect each callback or future result under the application's acknowledgment policy. A successful return from an asynchronous call can mean the record is still buffered.
3. Compare decoded target keys, values and headers against the accepted source ledger. Record rejected and uncertain sends separately. Exercise a controlled retry and inspect both raw deliveries and applied effects.

**Separate retries from transactions.** For an idempotent producer, test retries with the exact client settings and check for duplicate business effects at the sink. A successful send does not establish transactional support.

**If Kafka transactions are required, hold this Standard migration.** Microsoft documents Kafka transactions in public preview for Premium and Dedicated. Check current availability and the team's preview policy before evaluating either tier. On an eligible test namespace, verify commit, abort and visibility to a `read_committed` consumer, including recovery after interruption.

### Consumer

1. Join an isolated Kafka group, subscribe to `orders`, poll and record assignments. Check that the group collectively covers all twelve partitions.
2. With automatic commits disabled, persist the processed result and commit the next position for each completed partition. For a partial batch, commit only through the completed prefix for each partition. Use the next unprocessed position from the actual records, since offsets can have gaps. An unqualified commit of the whole poll can skip unfinished work on restart.
3. Restart the group and repeat with a second consumer joining or leaving. Test a failure after the sink write but before the commit. A repeated delivery must not cause a second payment or shipment.
4. Compare event IDs and state transitions. A matching numeric offset on two independently populated systems cannot establish that they contain the same event.

Kafka consumer groups on Event Hubs are distinct from the native Event Hubs consumer groups. Record the Kafka group ID and target positions explicitly. For a historical copy, map each source partition boundary to verified target records before enabling the new consumer.

### Administration

Test the exact Kafka Admin calls made by the application. For example, await the result of `describeTopics` and compare the returned partition count with the expected twelve. Preserve the error category when a call fails. A timeout leaves support unresolved.

Microsoft directs partition count and retention configuration to the Azure portal or management APIs. Select twelve partitions at creation. The Standard tier cannot increase that count in place. Move the retention change out of the Kafka startup job into a reviewed provisioning workflow. For a delete-policy event hub, check the management API version and units. For example, `retentionDescription.retentionTimeInHours` takes hours. Request 60 for this drill. A workflow restricted to whole days would need at least three days. Recalculate storage for the actual setting, read it back and demonstrate a timed replay. Remove the old startup dependency and run a cold start with the application's ordinary permissions.

Passing the replacement workflow demonstrates that the deployment requirement can be met. Record the original Kafka configuration operation as replaced. Keep its status separate from the Kafka describe test.

## 4. Reconcile a shadow run · 20 minutes

A **shadow run** feeds an isolated target from a bounded source interval while production continues to use the source. Close the interval at an agreed boundary, allow the target to catch up and compare against an independent ledger. The lab has two independent keys and six accepted events.

| Order key | First | Second | Third |
|---|---|---|---|
| A | A1 placed | A2 paid | A3 shipped |
| B | B1 placed | B2 paid | B3 shipped |

Assume each key retains its partition and each order's transitions must remain in sequence. The business permits interleaving between orders. For example, B1, A1, A2, B2, B3, A3 is valid. Shipping A before its payment is invalid even if every ID occurs once.

Save [kafka-migration.py](kafka-migration.py) and run it from its directory.

```bash
python3 kafka-migration.py
```

Expected output

```text
A PASS sample
B HOLD producer=fail
C HOLD consumer=pending
D HOLD describe=unknown
E HOLD retention_workflow=fail
F HOLD effects=missing
G HOLD effects=duplicate
H HOLD effects=missing,duplicate
I HOLD effects=order
J HOLD effects=changed
K HOLD effects=unexpected
L HOLD describe=pending effects=missing
PASS 12 scenarios and 720 permutations (20 valid)
```

The five status fields are synthetic evidence for the producer, consumer, Kafka describe operation, target retention workflow and idle reconnect. The baseline assumes all five succeeded. The script independently checks the final applied effects. Missing or malformed evidence returns `HOLD effects=unknown`. A confirmed empty export instead means all expected effects are missing. It compares ID multiplicities, keys, states and per-key order. A raw delivery retry that the sink safely deduplicates can still produce one correct business effect.

| Cases | What the result tells you |
|---|---|
| A–E | Even with a matching sink, a failed, pending or unknown required operation blocks the decision. |
| F–H | Missing or duplicate IDs matter. H repeats A1 and loses B3 while retaining six rows. |
| I–K | Reversed transitions, changed content and an unexpected order each need investigation. |
| L | The report preserves both missing administration evidence and a missing business event. |

**Why 20 valid arrangements?** Choose any three of the six positions for A's events. Their order is fixed. B fills the other three in order. There are 6 × 5 × 4 ÷ (3 × 2 × 1) = 20 choices out of 720 permutations. The script checks each arrangement against an independent position comparison.

**Challenge.** In a scratch copy replace case H's `SOURCE[:-1] + SOURCE[:1]` with `SOURCE[:-1] + SOURCE[-1:]`. The old expectation should fail. Change H's expected result to `PASS sample` and rerun. Explain why the original count looked correct and how the ledger exposed the problem.

**Challenge the reconnect result.** Change only `idle_reconnect` to `"pending"` in the baseline. A correct six-row sink still yields `HOLD idle_reconnect=pending`. On the real endpoint, wait for the post-idle producer result and verify the matching read, committed position and downstream effect. A successful asynchronous send submission alone cannot settle the test.

## 5. Decide whether to proceed · 10 minutes

Assume both client paths passed, the describe operation timed out and retention is still configured by the old job. The sink has six rows but contains A1 twice and no B3. Write a decision and assign the follow-up work.

> Hold the migration. The platform owner will isolate the describe timeout and verify the Azure retention workflow with a cold start. The data owner will trace A1 and B3 through the source ledger, target records and sink writes. Keep the source serving orders until a repeat run reconciles every required effect and all mandatory operations have evidence.

For the next rehearsal, record the final source boundary, stop competing writers, confirm target catch-up and verify the target's starting positions. Define who can stop the switch. If the target has accepted new orders, account for those writes before directing traffic back to the source. A bootstrap address change alone cannot recover them.

**Exit check.** Submit one result each for producer, consumer, idle reconnect and administration behavior, plus a reconciliation report. Mark each result as simulated, live-tested or pending. Include the deployment dependency that changed and the evidence still needed before a production switch.

**Lab observation.** The two-cluster test copied six events and reconciled each order independently. Repeating one exported event triggered the duplicate check. Both endpoints ran Apache Kafka. Test the startup administration calls on Event Hubs before approving the migration.

### Primary references

- [Microsoft Learn — Event hub retention properties](https://learn.microsoft.com/en-us/azure/templates/microsoft.eventhub/namespaces/eventhubs)
- [Microsoft Learn — Standard partition counts](https://learn.microsoft.com/en-us/azure/event-hubs/event-hubs-faq)
- [Microsoft Learn — Event Hubs Kafka protocol and tier constraints](https://learn.microsoft.com/en-us/azure/event-hubs/azure-event-hubs-apache-kafka-overview)
- [Microsoft Learn — Kafka consumer groups and stored offsets](https://learn.microsoft.com/en-us/azure/event-hubs/apache-kafka-frequently-asked-questions)
- [Microsoft Learn — Kafka client settings and topic management](https://learn.microsoft.com/en-us/azure/event-hubs/apache-kafka-configurations)
- [Apache Kafka — Producer callbacks](https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/producer/KafkaProducer.html) · [Consumer commits and rebalances](https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/consumer/KafkaConsumer.html) · [Admin operations](https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/admin/Admin.html)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 107, Azure Monitor, capacity and resilience](107-azure-monitor-capacity-and-resilience.md)
