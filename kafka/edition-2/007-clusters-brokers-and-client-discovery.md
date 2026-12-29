# Chapter 007 — Clusters, brokers and client discovery

[Previous · 006](006-design-an-order-event-stream.md) · [Master contents](MASTER-TOC.md#part-02) · Part 02 · Kafka architecture and internals

**60 minutes** · Beginner · Paper exercise with optional Python 3.11+ · No cluster required

Your order application lists two Kafka servers in its configuration. A few minutes later, it reports a connection error for a **third** server. Where did that address come from? Why do some orders still get through?

By the end of this lesson you will be able to draw the path from the first connection to a partition leader, read a simple cluster map and identify which connection failed.

## 1. Meet the cluster · 10 minutes

A **cluster** is a set of Kafka servers working together. A **broker** stores partition replicas and handles requests from applications. A **client** is an application using Kafka, such as the store’s producer. The producer writes records to a named topic. The topic is split into ordered partitions.

Each partition has its own **leader** when healthy. The leader accepts writes for that partition. A broker can lead one partition and hold a follower copy of another.

| Role | Question it answers |
|---|---|
| Producer | Which partition should receive this order, and where do I send it? |
| Broker | Which partitions do I serve, and which broker leads each one? |
| Active KRaft controller | Which brokers and partition leaders should the cluster record in its metadata? |

**Metadata** means information about the cluster, including broker addresses and partition leadership. The controller manages this information. The producer asks a broker for the information it needs. A controller-only server has no role in receiving the producer’s order records.

## 2. Trace the first write · 15 minutes

**Bootstrapping** means using a small amount of initial information to discover the rest. Imagine calling a store’s reception desk to ask which department handles your order. Once you have the department’s number, you call it directly.

Here is one setting from a producer configuration. The addresses are fictional. This fragment illustrates discovery and omits security settings. Port 9093 alone does not select TLS. Match the client’s `security.protocol` and credentials to the intended listener. The sequence assumes `acks=all` and successful replication.

```properties
bootstrap.servers=b1.example:9093,b2.example:9093
```

Each entry combines a **hostname** identifying a server with a **port** identifying a network service. These starting addresses are often called seeds. Multiple seeds give a new client another way to start if one broker is down. The list can contain just a subset of the brokers.

Assume the producer connects to broker 1 and requests information about `orders.events`. The response contains the following information, simplified into two tables.

| Broker ID | Address returned to this client |
|---:|---|
| 1 | `b1.example:9093` |
| 2 | `b2.example:9093` |
| 3 | `b3.example:9093` |

| Partition | Leader ID | Other replica |
|---:|---:|---:|
| 0 | 2 | 1 |
| 1 | 3 | 2 |
| 2 | 1 | 3 |

The producer has selected **partition 1** for this order. We will study how keys influence that choice in Chapter 009.

```mermaid
sequenceDiagram
    participant P as Order producer
    participant B1 as Broker 1
    participant B3 as Broker 3
    P->>B1: Ask for topic metadata
    B1-->>P: Partition 1 leader is broker 3
    P->>B3: Send order to partition 1
    B3-->>P: Acknowledge after write conditions are met
```

Read the partition table first. Partition 1 points to broker ID 3. Look up ID 3 in the address table. The producer sends the write directly to `b3.example:9093`. Broker 1 provided directions. It did not forward this order.

The producer keeps a local copy of metadata and can reuse connections. The initial lookup does not happen before every record. If the first broker also leads the selected partition, that broker can handle both requests.

**Try it.** For partition 2, the lookup ends at broker 1. Which broker handles partition 0?

## 3. Why discovery can succeed while writes fail · 10 minutes

A **listener** is a network endpoint where a broker accepts connections. An **advertised address** is the endpoint Kafka tells clients to use. Brokers can serve applications on different networks, so the address a broker listens on locally may differ from the address an application needs.

| Setting | Configured on | Purpose |
|---|---|---|
| `bootstrap.servers` | Producer | Supplies initial contact addresses. |
| `listeners` | Broker | Specifies where the broker accepts connections. |
| `advertised.listeners` | Broker | Specifies addresses published for clients and other brokers to use. |

Suppose the producer reaches broker 1, receives the tables above and then fails to resolve `b3.example`. **DNS** is the service that translates a hostname into a network address. If the producer cannot resolve that name, it cannot open a new connection to broker 3 by that name.

In this case, writes to partitions 0 and 2 can still succeed if their leaders are reachable and their write conditions are met. Partition 1 is affected even though the initial connection worked. Adding another reachable seed does not correct an unusable address for broker 3.

### What if leadership changes?

Imagine a separate incident where broker 3 stops. The controller elects an eligible replica on broker 2 to lead partition 1. The producer may temporarily have the old address cached. A metadata refresh can reveal the new leader, allowing the producer to direct subsequent writes to broker 2.

A network problem affecting one application does not by itself imply that the cluster changed leaders. Check the current metadata before assuming a follower can accept writes. A timed-out write still needs the investigation described in [Chapter 005](005-partial-failures-time-and-event-ordering.md).

## 4. Paper lab · Find the broken connection · 15 minutes

Use the original tables and start each case with a fresh producer. Assume a reachable seed returns the supplied metadata. The last case uses an updated leadership map.

| Case | Addresses reachable by the application | Target partition | Additional evidence |
|---|---|---:|---|
| A | Brokers 2 and 3 | 1 | The application cannot reach broker 1. The broker itself remains healthy. |
| B | Broker 3 only | 1 | The configuration still lists brokers 1 and 2. |
| C | Brokers 1 and 2 | 1 | The broker 3 hostname cannot be resolved. |
| D | Brokers 1 and 2 | 0 | Same network as C. |
| E | Brokers 1 and 2 | 1 | Fresh metadata now lists broker 2 as leader of partition 1. |

For each case, draw the connection to a seed, the metadata response and the connection to the leader. Try alternate configured seeds if the first fails. Stop when no seed can supply metadata or when the route to the selected leader fails. A reachable route establishes only that the client can contact the destination. The exercise does not establish that a write was acknowledged.

<details>
<summary>Check your routes</summary>

| Case | Explanation |
|---|---|
| A | Broker 2 supplies metadata. The destination is broker 3. |
| B | Neither configured seed is reachable. The new producer cannot discover the route even though the target leader is reachable. |
| C | Metadata is available. The connection to the advertised leader fails at name resolution. |
| D | Broker 2 leads partition 0 and is reachable. |
| E | Broker 2 is now the destination for partition 1. The new metadata is the evidence that permits this change. |

</details>

### Optional Python check

Save the block as `discovery.py`. Run `python3 discovery.py` or `py -3.13 discovery.py` on Windows with Python 3.13 installed. Keep assertions enabled. The dictionaries represent the two tables. The function checks whether any seed and the selected leader are reachable. It makes no network requests and does not implement Kafka’s retry or election logic.

```python
brokers = {
    1: "b1.example:9093",
    2: "b2.example:9093",
    3: "b3.example:9093",
}
leaders = {0: 2, 1: 3, 2: 1}
seeds = [brokers[1], brokers[2]]


def trace(partition, reachable, snapshot):
    if type(partition) is not int or partition < 0:
        raise ValueError("invalid partition")
    if any(type(p) is not int or p < 0 for p in snapshot):
        raise ValueError("invalid partition in snapshot")
    if not any(address in reachable for address in seeds):
        return "bootstrap unavailable"
    if partition not in snapshot:
        return "partition absent"
    leader = snapshot[partition]
    if leader is None:
        return "no leader"
    if type(leader) is not int or leader < 0:
        raise ValueError("invalid leader ID")
    if leader not in brokers:
        return "broker address missing"
    address = brokers[leader]
    if address not in reachable:
        return "leader unreachable"
    return address


all_up = set(brokers.values())
without_b3 = all_up - {brokers[3]}
refreshed = {0: 2, 1: 2, 2: 1}

print("Initial:", trace(1, all_up, leaders))
print("Network fault:", trace(1, without_b3, leaders))
print("New leadership:", trace(1, without_b3, refreshed))

assert trace(1, all_up, leaders) == "b3.example:9093"
assert trace(0, all_up, leaders) == "b2.example:9093"
assert trace(2, all_up, leaders) == "b1.example:9093"
assert trace(1, all_up - {brokers[1]}, leaders) == "b3.example:9093"
assert trace(1, {brokers[3]}, leaders) == "bootstrap unavailable"
assert trace(1, without_b3, leaders) == "leader unreachable"
assert trace(1, without_b3, refreshed) == "b2.example:9093"
assert trace(9, all_up, leaders) == "partition absent"
assert trace(1, all_up, {1: None}) == "no leader"
assert trace(1, all_up, {1: 99}) == "broker address missing"
print("10 checks passed")
```

Expected output

```text
Initial: b3.example:9093
Network fault: leader unreachable
New leadership: b2.example:9093
10 checks passed
```

The exercise uses `None` for a missing leader. Normalize any client-specific sentinel before using the model. A malformed ID stops the check before it can be mistaken for a valid broker address.

## 5. First response to a discovery incident · 5 minutes

1. **Locate the failure.** Record which application, network, topic and partitions are affected. Identify the last successful step, such as receiving metadata.
2. **Compare addresses.** Distinguish the configured seeds from the broker addresses returned to the application. Verify the current leader for each affected partition.
3. **Check from the application’s network.** Verify name resolution and network access to the advertised host and port. A successful connection from an administrator’s laptop may follow a different route.
4. **Separate connection failures from permission failures.** If the address is reachable, check certificate trust, client identity and permission to write. Preserve the original errors and keep credentials out of the incident record.
5. **Confirm recovery.** Use observed application traffic or an approved test partition led by the affected broker through the same listener. Verify successful acknowledgements. A test write routed to a different broker leaves the failed route untested. Check that any accumulated backlog is falling.

**Practice update for Case C** — “The order producer receives cluster metadata. It cannot resolve the hostname returned for the leader of partition 1. We are checking name resolution from the application network and verifying whether other partitions are affected.”

## 6. Knowledge check · 5 minutes

1. Why might a broker absent from `bootstrap.servers` appear in a client error?
2. Does a three-broker cluster have one leader that receives every order?
3. **Interview question** — An existing client can still write, but a newly started client cannot discover the cluster. Give one explanation.

<details>
<summary>Answer key</summary>

1. A seed supplied the broker address in cluster metadata.
2. Leadership is per partition. In the example, three partitions have three different leaders.
3. The existing client may have a usable connection and cached metadata while the new client cannot reach any configured seed. Check the network and configuration of both clients before drawing a conclusion.

</details>

**Takeaway** — Start with a seed, use metadata to find the partition leader, then connect to that broker. Test each step from the application’s network.

## Primary references

- [Apache Kafka 4.1 · Producer bootstrap servers and metadata refresh](https://kafka.apache.org/41/configuration/producer-configs/)
- [Apache Kafka 4.1 · Broker listener and advertised address configuration](https://kafka.apache.org/41/configuration/broker-configs/)
- [Apache Kafka 4.1 · Producer routing and partition leadership](https://kafka.apache.org/41/design/design/)
- [Apache Kafka 4.1 · KRaft controller roles](https://kafka.apache.org/41/operations/kraft/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 008, Topics, partitions and offsets](008-topics-partitions-and-offsets.md)
