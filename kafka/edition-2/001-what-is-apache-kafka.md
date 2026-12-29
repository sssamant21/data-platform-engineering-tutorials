# Chapter 001 — What is Apache Kafka?

[Master contents](MASTER-TOC.md#part-01) · Part 01 · Kafka fundamentals and distributed systems

**60 minutes** · First lesson · No programming, installation or prior Kafka knowledge required.

**Apache Kafka is an open-source platform that lets applications write, store and read streams of events.** An event is a fact about something that happened. “The store accepted order 42” is one event. As the store accepts more orders, those events form a stream.

Kafka is often described as a *distributed event streaming platform*. By the end of this lesson, you should be able to explain all three ideas in your own words, trace an order through Kafka and predict what happens when a computer stops working.

## 1. Why would a store use Kafka? · 10 minutes

Imagine you run a small online store. Every time a customer places an order, the warehouse needs a packing request and the sales dashboard needs a new total.

At first, the order application calls both systems directly. That can work well. Then the dashboard goes offline for an hour. Where will it find the orders it missed? What happens when a third team wants to build a report from yesterday’s orders?

One design is to save each accepted order in the store’s database and publish an event to Kafka. Publishing means writing a record that describes the event. The warehouse application and dashboard can each read the stream at their own pace.

```mermaid
flowchart TD
    A["Customer places order 42"] --> B["Order application"]
    B -->|"Saves the order"| C["Order database"]
    B -->|"Publishes OrderCreated"| D["Kafka · orders topic"]
    D -->|"Reads the event"| E["Warehouse application"]
    D -->|"Reads the same event"| F["Sales dashboard"]
```

The arrows show the direction of the data. The readers ask Kafka for records. If the dashboard stops, the warehouse can continue reading. When the dashboard returns, it can catch up if Kafka still holds the missing records and the dashboard knows where to resume.

**Where does the database fit?** In this design the order database answers “What is the current status of order 42?” Kafka lets other applications follow “Which order events have occurred?” Saving an order and publishing its event are separate operations. Chapter 002 looks at what happens if the application stops between them.

## 2. What is a distributed environment? · 10 minutes

A **server** is a program that provides a service to other programs. People also use the word for the computer running that program. A **network** lets programs on different computers exchange information.

In a **distributed environment**, several computers communicate over a network and cooperate to provide a service. Each participating machine or process is often called a **node**. A **cluster** is a group of nodes managed together. In Kafka, a node is a Kafka server process with its own identity.

| Question | One computer | Several computers working together |
|---|---|---|
| Where does the work run? | On one machine | Work can be divided among machines. |
| How can capacity grow? | Add resources to that machine. | Add machines and redistribute work. |
| What happens when a machine stops? | Its local service stops. | Other machines may continue if they have the data and authority to take over. |
| What can complicate diagnosis? | A full disk or a stopped process | The same issues, plus broken network links and delayed communication |

A **partial failure** occurs when one part of the system fails while others still work. Suppose the dashboard loses its network connection to Kafka while the warehouse keeps reading. The dashboard is stale, yet Kafka is still serving the warehouse. A useful first question is “Which applications can still read or write?”

**Pause and predict.** A learner starts three Kafka processes on one laptop. How many survive if the laptop loses power? Zero. Three processes are useful for studying communication, but they share the same physical failure.

## 3. What does streaming mean? · 10 minutes

A **batch** job might collect all orders and update a report at midnight. A **streaming** application keeps looking for new events and updates its results as they arrive. Streaming still takes time. Networks, processing and a slow reader can all introduce delay.

Suppose the following records are available in one ordered sequence.

| Time | Event | Order | Dashboard count of orders created |
|---|---|---|---:|
| 09:00 | OrderCreated | 42 | 1 |
| 09:01 | OrderCreated | 43 | 2 |
| 09:02 | PaymentCaptured | 42 | 2 |

Why does the count stay at two? The third event tells us something new about an existing order. Counting every event as a new order would give the wrong answer.

**Replay** means reading earlier records again. A new report can replay the available records. **Retention** determines how long or how much history Kafka keeps under the configured policy. A reader finishing its work does not by itself erase the record.

## 4. Learn the Kafka vocabulary · 15 minutes

Follow order 42 through the system. Start with the first three terms.

| Term | Meaning | Store example |
|---|---|---|
| Producer | An application that writes records to Kafka | Order application |
| Topic | A named stream of related records | `orders` |
| Consumer | An application that reads records from Kafka | Warehouse or dashboard |

Now look inside the Kafka cluster.

- A **broker** is a Kafka server that stores records and handles client requests.
- A **partition** is one ordered part of a topic. Kafka can spread partitions across brokers to share work. There is no single guaranteed order across all partitions of a topic.
- An **offset** is a numbered position in one partition. Identify the cluster, topic instance, partition and offset together. A recreated topic can reuse a name.
- A **replica** is a copy of a partition. When the partition is available for writes, one copy acts as the **leader** and accepts writes. Other copies, called **followers**, copy its records.
- A **controller** helps manage information about the cluster, such as which broker leads each partition. Modern Kafka uses a coordination system called **KRaft** for this work. A server can have a broker role, a controller role or both.

### Worked example · Three brokers and two partitions

The `orders` topic is divided into two partitions. Each partition has two copies. For simplicity, the table shows only broker roles.

| Partition | Broker A | Broker B | Broker C |
|---|---|---|---|
| 0 | Leader | Follower | — |
| 1 | — | Leader | Follower |

A dash means the broker holds no copy of that partition. There are **two partitions and four copies** in total. Dividing the topic into partitions spreads work. Keeping extra copies provides recovery options and uses extra storage.

If Broker A stops, Broker B already has a copy of partition 0. It can take over if its copy is eligible and the controllers can elect it. Whether clients can resume writing also depends on the configured write requirements. A copy on disk alone cannot guarantee uninterrupted service. Count the available copies per partition before deciding whether a write can succeed. For example, with two assigned copies, a minimum of two in sync and all acknowledgements required, one surviving leader cannot accept a new write under those settings. Chapter 010 walks through the acknowledgement rule.

## 5. Paper lab · Investigate an outage · 10 minutes

Use the placement table above. Assume each broker runs on a different computer, all followers are caught up and the controllers remain available. Treat each scenario independently.

1. Mark the broker that receives a new write for partition 1.
2. Cross out Broker B. Which brokers still have copies of partitions 0 and 1? Which partition needs a new leader?
3. Restore Broker B. Now disconnect only the dashboard for an hour. The warehouse continues reading. What must you verify before promising a complete catch-up?
4. The team adds a third reader for yesterday’s report. Which existing application must stop reading to let it start?

<details>
<summary>Check your reasoning</summary>

1. Broker B leads partition 1.
2. A still leads partition 0. C holds the remaining copy of partition 1 and is the candidate for leadership. Both partitions temporarily have only one available copy.
3. Check the dashboard’s saved position, whether all required records still exist in each partition, and whether the dashboard can reconnect and process faster than new work arrives. A low starting offset alone cannot prove completeness because cleanup can remove intermediate events. If the missing history has expired, another source is needed.
4. Neither. Give the report its own reading position in each partition and check that the extra reads fit within the available capacity. Kafka applications commonly use separate consumer groups for this purpose.

</details>

## 6. Decide when Kafka helps · 5 minutes

Kafka is worth considering when several applications need the same ongoing stream, readers run at different speeds or teams need to replay history. It also introduces work such as monitoring storage, maintaining the cluster and handling repeat deliveries.

For a small application that only saves an order and displays it to the same user, a database and a direct request may be enough. Start by asking who needs the events and how far back they must be able to read.

**Interview practice** — Explain Kafka in 30 seconds without using the word “distributed” until you can explain what it means.

> Kafka lets applications publish a stream of events that other applications can read independently. For example, a store can publish an order once and let the warehouse and sales dashboard each read it. Kafka can distribute the work across several computers and keep additional copies of the data for recovery.

## Primary references

- [Apache Kafka · Event streaming, producers, consumers and topics](https://kafka.apache.org/41/getting-started/introduction/)
- [AWS · Distributed computing fundamentals](https://aws.amazon.com/what-is/distributed-computing/)
- [Apache Kafka · KRaft server roles](https://kafka.apache.org/41/operations/kraft/)
- [Apache Kafka · Partition replication and leadership](https://kafka.apache.org/41/design/design/)

[Validation evidence](VALIDATION.md) · [Next · 002, When a business event becomes a record](002-when-a-business-event-becomes-a-record.md)
