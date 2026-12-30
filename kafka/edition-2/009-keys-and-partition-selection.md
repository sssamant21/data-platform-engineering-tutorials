# Chapter 009 — Keys and partition selection

[Previous · 008](008-topics-partitions-and-offsets.md) · [Master contents](MASTER-TOC.md#part-02) · Part 02 · Kafka architecture and internals

**60 minutes** · Beginner · Paper and calculator · Optional Python 3.11+ exercise

The store wants every update for one order to appear in the same Kafka partition. A developer suggests using a unique event ID as the key. Another suggests using the same key for every order. Which choice gives the store room to grow?

By the end of this lesson you will be able to choose a key from a business requirement, predict a partition from a supplied number and explain how adding partitions can split an order’s history.

## 1. Decide which events belong together · 10 minutes

A **record key** is a value the producer can use to select a partition. The record’s **value** carries the event data. The key can appear in the value too, but Kafka’s built-in partitioner does not search the value for an order ID.

| Event ID | Order ID | Customer ID | Change |
|---|---|---|---|
| e1 | o42 | c7 | Created |
| e2 | o42 | c7 | Paid |
| e3 | o43 | c7 | Created |
| e4 | o42 | c7 | Shipped |

These IDs are local to this exercise. For example, `c7` here identifies a customer. Chapter 006 used that label for a capture. Assume a fixed partition count, identical serialized keys, built-in Java routing with keys honored and no explicit overrides unless a step changes those assumptions.

Ask which updates the application must compare in sequence.

- **Per order** — Use the order ID. The producer uses `o42` for e1, e2 and e4. Order o43 can be processed independently.
- **Per customer** — Use the customer ID if all purchases for one customer must share a partition. This also directs all four sample events to the same partition.
- **Per event** — A unique event ID helps identify a repeated fact. Using it as the key gives no guarantee that different events for one order stay together.
- **One constant key** — Every record follows the same route under the default keyed rule. Other partitions cannot share that load.

For the store’s requirement, choose **order ID**. Keep the event ID in the value for duplicate detection. A key can repeat many times. Kafka can store Created, Paid and Shipped as separate records with the same key.

## 2. Follow the producer’s decision · 10 minutes

A **serializer** converts a key into bytes. A **partitioner** chooses which partition receives the record. In this chapter the producer is the Apache Kafka 4.1.0 Java client. Other clients may use different rules.

```mermaid
flowchart TD
    A["Producer prepares a record"] --> B{"Valid explicit partition?"}
    B -->|"Yes"| C["Use that partition"]
    B -->|"No partition supplied"| D{"Custom partitioner installed?"}
    D -->|"Yes"| E["Apply its rule"]
    D -->|"No"| F{"Key bytes present and honored?"}
    F -->|"Yes"| G["Hash the key and select a partition"]
    F -->|"No"| H["Use sticky batch selection"]
```

The diagram assumes a valid record. An invalid explicit partition does not fall back to hashing. A **batch** is a group of records sent together. With the built-in Java producer, records without a key can stay on one partition while a batch fills. This is called **sticky partitioning**. Do not predict that consecutive keyless records will visit partitions 0, 1 and 2 in turn.

With the built-in rule, `partitioner.ignore.keys=true` bypasses key-based routing even when the record carries a key. The default is false. With the standard string serializer, a null key supplies no key bytes. An empty string serialized as a non-null byte array of length zero still supplies a key and can send every empty string to the same partition.

Once the producer selects the partition, it looks up that partition’s leader as described in [Chapter 007](007-clusters-brokers-and-client-discovery.md).

## 3. Calculate a destination by hand · 10 minutes

Use a separate practice topic, `orders.routing-lab`. Earlier lessons supplied stored offsets for investigation. Here we calculate new destinations for a specific producer configuration.

Assume UTF-8 string keys, no explicit partition, no custom partitioner and keys honored. A **hash** turns the key bytes into a number. The Java client computes a nonnegative number from the hash and divides it by the number of partitions. **The remainder is the partition number. For this client, the nonnegative conversion clears the sign bit with `hash & 0x7fffffff`. Taking the absolute value can produce a different partition.** With three partitions, the possible remainders are 0, 1 and 2.

For `o42`, the supplied number is 482,837,896. Divide by 3. The result is 160,945,965 with **1 left over**, so the record goes to partition 1.

| Key | Number from the Java client | Three partitions | Four partitions |
|---|---:|---:|---:|
| o42 | 482,837,896 | 1 | 0 |
| o43 | 2,039,326,823 | 2 | 3 |
| o44 | 1,636,714,536 | 0 | 0 |
| o45 | 560,425,057 | 1 | 1 |

Two different keys, o42 and o45, share partition 1 in the three-partition topic. That is normal. A partition can contain many orders. The key alone also cannot establish the business sequence if publishers send events out of order. See [Chapter 005](005-partial-failures-time-and-event-ordering.md).

**Optional implementation detail.** The Java client computes `Utils.toPositive(Utils.murmur2(serializedKey)) % numPartitions`. The symbol `%` means remainder. The table uses the exact bytes of the displayed strings, with no spaces or quotation marks. For example, a JSON-encoded string may include quotation marks in its bytes. Different bytes can change the destination even when two applications display the same order ID.

## 4. Paper lab · The store adds a partition · 15 minutes

The topic initially has three partitions. The producer sends Created and Paid for o42. The administrator then increases the partition count to four. After refreshing its metadata, the producer sends Shipped for o42.

1. Locate the two earlier events and the new event.
2. Will Kafka automatically move Created and Paid to the new destination?
3. Can a consumer assigned the new destination see Shipped before another consumer finishes Paid?
4. Which keys in the table keep their original destinations?
5. An engineer proposes adding partitions because one customer produces 70% of all records. If the key is customer ID, will that customer’s records automatically spread across the extra partitions?

<details>
<summary>Worked solution</summary>

1. Created and Paid both went to partition 1. Shipped goes to partition 0 under the four-partition mapping.
2. The original records remain in partition 1 until cleanup removes them. Increasing the partition count changes routing for some future writes.
3. Yes. Readers can progress independently across partitions. Offsets from different partitions do not establish the business sequence.
4. o44 remains on partition 0 and o45 remains on partition 1. The proportion that moved in this four-key sample does not predict a production workload.
5. No. One heavily used key, often called a **hot key**, maps to one partition for each fixed partition count under this rule. During expansion producers with different metadata can temporarily disagree. Order ID may distribute that customer’s work if ordering is only required per order. Changing the key requires a migration plan.

</details>

### Optional Python check

Save as `routing.py`. Run `python3 routing.py` or `py -3.13 routing.py` in Windows PowerShell with Python 3.13 installed. Keep assertions enabled.

This exercise supplies the Java client’s numbers for four order IDs and the empty string. It performs the remainder calculation locally. Only the listed strings have precomputed values. A different string stops this worksheet. The Kafka producer can still hash it. An explicit partition bypasses this lookup. Python’s built-in `hash()` uses a different algorithm. The model labels keyless routing without predicting a batch destination.

```python
# Precomputed nonnegative values for UTF-8 keys from Kafka Java 4.1.0.
values = {"o42": 482837896, "o43": 2039326823,
          "o44": 1636714536, "o45": 560425057, "": 275646681}


def route(key, count, explicit=None):
    if type(count) is not int or count < 1:
        raise ValueError("invalid count")
    if explicit is not None:
        if type(explicit) is not int or not 0 <= explicit < count:
            raise ValueError("invalid partition")
        return explicit
    if key is None:
        return "batch dependent"
    if not isinstance(key, str) or key not in values:
        raise ValueError("no precomputed value for that key")
    return values[key] % count


for key in ("o42", "o43", "o44", "o45"):
    print(key, route(key, 3), route(key, 4))

assert route("o42", 3) == 1
assert route("o42", 4) == 0
assert route("o43", 4) == 3
assert route("o44", 3) == route("o44", 4) == 0
assert route("o42", 3) == route("o45", 3)
assert route("o42", 3, explicit=0) == 0
assert route(None, 3) == "batch dependent"
assert route("", 3) == 0
for count, target in [(0, None), (3, 3)]:
    try:
        route("o42", count, target)
    except ValueError:
        pass
    else:
        raise AssertionError("expected invalid input")
print("10 checks passed")
```

Expected output, with columns for the key, three partitions and four partitions

```text
o42 1 0
o43 2 3
o44 0 0
o45 1 1
10 checks passed
```

## 5. Review a proposed production change · 10 minutes

Before changing partition count, key format or producer library, ask for the following evidence.

| Question | Evidence to collect |
|---|---|
| Which events must share a partition? | A written ordering requirement from the application owner |
| Do all producers agree? | The same sample keys, serialized bytes, partitioning settings and destinations from each client |
| Is traffic uneven? | Per-partition records per second, bytes per second and consumer lag during peak load |
| What changes after expansion? | Old and proposed destinations for representative keys, weighted by actual traffic |
| Can the application recover? | A tested way to detect gaps and duplicates, reconcile state and resume safely |

For strict per-order processing, one possible migration uses a new topic. Pause or fence old writers, record the final positions, let readers finish the old stream and verify the order state before resuming on the new topic. Plan for events received during the pause. If old writers are still active or reconciliation fails, stop the cutover. Once new writes have been accepted, account for those records before considering a switch back.

**Monitoring example.** If one partition receives 700 records per second and its reader can finish 500, the backlog grows by 200 records per second. After one minute, 12,000 additional records are waiting even if other readers are idle.

## 6. Knowledge check · 5 minutes

1. Two producers both display the key o42. What should you compare before assuming they use the same partition?
2. Why might an empty string create a traffic concentration?
3. **Interview question** — How can the same key appear in two partitions without violating Kafka’s ordering guarantee?

<details>
<summary>Answer key</summary>

1. Check the topic, partition count known to each producer, actual serialized bytes, partitioning algorithms, ignored-key settings and any explicit partition overrides.
2. A serializer that emits the same zero-length byte sequence for every empty string supplies identical input to the keyed rule.
3. A partition-count change, changed routing rule or explicit override can change the destination. Kafka preserves the partition’s own log order. It offers no single order across those two partitions.

</details>

**Takeaway** — Choose a key that matches the business sequence you need. Verify that every producer turns it into the same bytes and applies the same rule. Recheck those assumptions before changing the topic.

## Primary references

- [Kafka 4.1 producer configuration · partitioner.class and partitioner.ignore.keys](https://kafka.apache.org/41/configuration/producer-configs/)
- [Kafka operations · adding partitions to a topic](https://kafka.apache.org/41/operations/basic-kafka-operations/)
- [Kafka introduction · partition order](https://kafka.apache.org/41/getting-started/introduction/)
- [Java producer 4.1.0 · partition selection precedence](https://github.com/apache/kafka/blob/4.1.0/clients/src/main/java/org/apache/kafka/clients/producer/KafkaProducer.java)
- [Java producer 4.1.0 · keyed routing and sticky batches](https://github.com/apache/kafka/blob/4.1.0/clients/src/main/java/org/apache/kafka/clients/producer/internals/BuiltInPartitioner.java)
- [Kafka 4.1.0 · numeric conversion and Murmur2 implementation](https://github.com/apache/kafka/blob/4.1.0/clients/src/main/java/org/apache/kafka/common/utils/Utils.java)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 010, Partition leaders, followers and replication](010-partition-leaders-followers-and-replication.md)
