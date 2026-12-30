# Chapter 087 — Streams topologies and repartitioning

[Previous · 086](086-compatibility-and-rollout-order.md) · [Master contents](MASTER-TOC.md#part-15) · Part 15 · Schemas and Kafka Streams

**60 minutes** · [Python 3.11+ partition trace](streams-partition-trace.py) · No Kafka cluster required

## 1. Why does one customer have two counts? · 5 minutes

Ada places three orders. Two land on partition 0 and one on partition 1 because the producer uses the order ID as the Kafka key. A dashboard needs one running count per customer. If each partition counts its own records, which task can report Ada's total?

**Kafka Streams** is a Java library for processing records from Kafka. A **topology** describes the path records follow through an application. A **processor** performs one step on that path. A **task** runs a portion of the topology for assigned partitions and owns its local state.

The key that works for looking up an order can be the wrong key for a customer total. This lesson follows one key change through a topology and shows where Kafka needs to move records between tasks.

## 2. Trace the processing path · 15 minutes

Use a separate teaching topic, `orders.by-id`. Its key is an order ID and its value is a customer identifier such as Ada. Both are strings. The topic deliberately uses a smaller contract than the JSON events in [Chapter 086](086-compatibility-and-rollout-order.md). Assume two input partitions, two repartition partitions and one accepted record per order until the duplicate exercise.

```mermaid
flowchart TD
  P0["Input p0 · o1, o2, o5"] --> K0["Select customer key"]
  P1["Input p1 · o3, o4"] --> K1["Select customer key"]
  K0 -->|Bo| R0["Repartition p0"]
  K0 -->|Ada| R1["Repartition p1"]
  K1 -->|Ada and Cy| R1
  R0 --> S0["Count task 0 · Bo"]
  R1 --> S1["Count task 1 · Ada and Cy"]
  S0 --> O["Customer count updates"]
  S1 --> O
```

1. **Read.** Source nodes read the two input partitions. Order IDs identify the incoming records.
2. **Change the key.** `selectKey()` chooses the customer identifier from the value. The record is still on its original processing path at this point.
3. **Repartition.** A sink node writes records using the new key to an internal Kafka topic. A source node reads that topic in the downstream part of the topology. Records with the same serialized customer key must use consistent routing for the same partition count.
4. **Count.** Each downstream task updates its local part of a state store. All three Ada records reach one owner.
5. **Publish.** The result is a `KTable`, a changing view keyed by customer. Converting it to a stream lets an application publish count updates to an output topic.

A single application instance can run several tasks. Different instances can also share the work. The logical boundary between the upstream and downstream parts exists even if both run on one machine.

### Three topics with different jobs

| Topic | What travels through it | Why it exists |
| --- | --- | --- |
| Repartition topic | Records keyed by customer | Route each customer's records to the same downstream task |
| State store changelog | Updates to a logged state store | Rebuild local state after a failure or task move |
| Application output | Customer count updates | Serve downstream consumers through an agreed contract |

An internal changelog can contain similar values to the application output. Their ownership and recovery purposes differ. Keep external consumers on the published output topic.

## 3. Read the Java topology · 15 minutes

This Kafka Streams 4.1.2 fragment assumes a configured `StreamsBuilder builder` and imports from the Streams DSL and Kafka serialization packages. It describes the processing logic. The runnable exercise in Section 4 is Python.

```java
KStream<String, String> orders = builder.stream(
    "orders.by-id", Consumed.with(Serdes.String(), Serdes.String()));

KTable<String, Long> counts = orders
    .selectKey((orderId, customerId) -> customerId)
    .groupByKey(Grouped.with("by-customer", Serdes.String(), Serdes.String()))
    .count();

counts.toStream().to(
    "orders.counts", Produced.with(Serdes.String(), Serdes.Long()));

Topology topology = builder.build();
System.out.println(topology.describe());
```

A **Serde** combines serialization and deserialization. In this example the grouped key and value are strings, while the output value is a long integer. Verify the types on both sides of an internal topic, especially if a new key has a different type.

**Why does a topic appear without a call to repartition?** The DSL tracks operations that can change keys. Here `selectKey()` precedes a grouping and count that require records to be partitioned by the new key. Kafka Streams can insert the repartition step automatically. A key change followed only by a stateless filter does not by itself require an internal shuffle.

| Operation | What to expect |
| --- | --- |
| `mapValues()` | Preserves the key. A value-only change does not by itself require repartitioning |
| `selectKey()` | Changes the logical key. A later key-dependent operation can require redistribution |
| `groupByKey().count()` | Uses the existing key. The DSL considers whether earlier operations changed it |
| `repartition()` | Explicitly creates a repartition boundary. Useful when a custom processor requires a particular partitioning |

A source already partitioned incorrectly for its stated key can still produce split aggregates. The DSL cannot infer every external producer's routing behavior. Inspect the producer's serialization, partition count and partitioner.

### Read the topology description

Locate the source for `orders.by-id`, the key selection processor and the sink for the repartition topic. Find the matching source in the next subtopology. Follow it to the count processor, its attached store and the output sink. Generated node names can vary. Confirm the actual topic partition count with broker metadata.

The description shows the processing graph. It does not report current broker traffic, application instance placement or actual counts. Caching can combine intermediate updates before forwarding. Verify the final value for each customer rather than expecting one output message per input.

## 4. Run the partition trace · 15 minutes

Download [streams-partition-trace.py](streams-partition-trace.py). Run it from its directory. On Windows with the Python 3.11 launcher, substitute `py -3.11` for `python3`.

```bash
python3 streams-partition-trace.py --case routed
```

The worksheet fixes the routing table so you can work through it by hand. Bo goes to task 0. Ada and Cy go to task 1. These choices illustrate co-location and do not predict Kafka's default partition numbers. The Java fragment may place the same customers on different partition numbers.

```text
p0@10 o1 -> Ada | task 1 count=1
p0@11 o2 -> Bo | task 0 count=1
p1@20 o3 -> Ada | task 1 count=2
p1@21 o4 -> Cy | task 1 count=1
p0@12 o5 -> Ada | task 1 count=3
store 0: {'Bo': 1}
store 1: {'Ada': 3, 'Cy': 1}
```

Read the first line as input partition 0, offset 10, order o1, customer Ada. The downstream task increments Ada's count to one. The trace preserves input coordinates for teaching. A Kafka repartition topic assigns its own offsets. Records from different input partitions can arrive in another order.

### Compare two failure cases

```bash
python3 streams-partition-trace.py --case local
python3 streams-partition-trace.py --case duplicate
```

| Case | Ada's result | Interpretation |
| --- | --- | --- |
| routed | 3 on task 1 | All three records contribute to one aggregate |
| local | 2 on task 0 and 1 on task 1 | The model deliberately keeps records on their input partitions after changing keys |
| duplicate | 4 on task 1 | A second copy of order o1 arrives on the original partition at p0 offset 13 and contributes again |

The local case is a deliberately incorrect design. It illustrates the problem the automatic repartition step prevents. Adding the two partial counts by hand gives three, but a downstream table that replaces Ada's value on each update would keep only the last partial count it received.

**Try a skewed workload.** In a local copy, change Bo and Cy in the `ORDERS` rows to Ada. Leave the routing table alone. Run the routed case. Store 0 is empty and store 1 holds a single entry for Ada with count five. More application instances cannot split a single key's ordinary count across several tasks. A hot key needs its own design review.

**Count by key at a fixed boundary.** The Java lab disables the state store cache. With caching enabled, consecutive updates to one key can be combined before forwarding. Compare the latest count for each customer after processing the same input positions. Counting output records can understate how many input orders were processed.

## 5. Make the deployment decision · 10 minutes

Repartitioning introduces Kafka writes, reads, serialization and broker storage. Compare records and bytes per partition, task processing latency and lag on both sides of the boundary. One overloaded task alongside mostly idle peers suggests uneven routing or a hot key. Inspect key frequencies before adding instances.

Submit the processor path, final counts and answers to these questions.

- **Can we remove the shuffle?** Only when the upstream layout already provides the required customer grouping and the topology preserves it, or when a redesigned aggregation explicitly combines partial results.
- **Do the counts represent unique orders?** The count uses the selected customer key and ignores null grouped keys or values. A null original order ID could still yield a valid customer key. The worksheet rejects missing order IDs, so enforce the same input contract before key selection in a real application. Distinct orders require a separate identity and deduplication policy. A second business event at a different offset is still another input.
- **What does the Python trace omit?** It models routing and state ownership. In a live check, validate the compiled topology, actual partition assignments, internal topics, state restoration and output values.

**Example handoff**

> The original order key spreads Ada's records across two input partitions. The customer-keyed aggregation brings all three to one task. The duplicate exercise raises the count to four, so the dashboard must describe this metric as accepted records until the team implements and verifies unique-order handling.

**Lab observation.** The Kafka Streams application consumed two input partitions and created the by-customer repartition topic. Ada’s records from both inputs produced one sequence of counts through 3. Sending o5 again raised the count to 4. These are record counts. A distinct-order metric needs an explicit identity and deduplication rule.

### Primary references

- [Apache Kafka Streams architecture, tasks and partitioning](https://kafka.apache.org/41/streams/architecture/)
- [Managing Kafka Streams internal topics](https://kafka.apache.org/41/streams/developer-guide/manage-topics/)
- Kafka 4.1.2 API source for [KStream key selection and repartitioning](https://github.com/apache/kafka/blob/4.1.2/streams/src/main/java/org/apache/kafka/streams/kstream/KStream.java), [Grouped serialization and naming](https://github.com/apache/kafka/blob/4.1.2/streams/src/main/java/org/apache/kafka/streams/kstream/Grouped.java) and [KGroupedStream counts and state](https://github.com/apache/kafka/blob/4.1.2/streams/src/main/java/org/apache/kafka/streams/kstream/KGroupedStream.java)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 088, Event time, windows and joins](088-event-time-windows-and-joins.md)
