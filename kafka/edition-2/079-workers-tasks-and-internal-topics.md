# Chapter 079 — Workers, tasks and internal topics

[Previous · 078](078-rehearse-a-regional-outage.md) · [Master contents](MASTER-TOC.md#part-14) · Part 14 · Kafka Connect and change data capture

**60 minutes** · [Python 3.11+ restart exercise](connect-worker-restart.py) · No cluster required

## 1. Where did the data stop? · 5 minutes

An order dashboard receives updates from two source systems, A and B. After one server restarts, orders from A keep arriving. Orders from B stop. The connector status still says RUNNING.

**Kafka Connect** is a framework for moving data between Kafka and other systems. A **source connector** brings data into Kafka. A **sink connector** takes data from Kafka to an external destination. Change data capture (CDC) is one use of a source connector. It records changes such as inserts, updates and deletes so other systems can respond to them.

In this lesson you will locate the work that stopped, find the saved restart position and predict which events might appear twice.

## 2. Map the running components · 10 minutes

| Component | Responsibility | Example |
| --- | --- | --- |
| Broker | Stores Kafka topic partitions and serves client requests | Holds the orders topic and Connect's internal topics |
| Worker | Runs the Kafka Connect framework and installed plugins | Processes w1 and w2 |
| Connector | Describes an integration and generates task configurations | A source named `orders-source` |
| Task | Performs a share of the integration's data movement | Task 0 reads A and task 1 reads B |

A connector and its tasks can run on different workers. In our example, w1 coordinates the connector and runs task 0. Worker w2 runs task 1. If w2 disappears, the connector instance on w1 may still be running while B is unserved.

```mermaid
flowchart TD
  A["Source A"] --> T0
  B["Source B"] --> T1
  subgraph W1["Worker w1"]
    C["orders-source connector"]
    T0["Task 0"]
  end
  subgraph W2["Worker w2"]
    T1["Task 1"]
  end
  T0 --> K["Kafka orders topic"]
  T1 --> K
  W1 <--> S["Connect internal topics"]
  W2 <--> S
```

The arrows from the tasks show the business data path through the worker runtime. The internal topics carry operational state. The diagram shows one possible assignment. After a rebalance a task may move.

The connector setting `tasks.max=2` allows up to two tasks. The plugin decides how to split the available work. A plugin that reads one ordered source log may create only one task. Adding workers cannot manufacture independent input streams.

**Standalone mode** runs a single worker and typically stores source offsets in a local file. **Distributed mode** lets workers coordinate assignments and store shared state in Kafka. This chapter uses distributed mode throughout the restart exercise.

## 3. Find the durable state · 15 minutes

Consider this partial distributed worker configuration. Both workers use the same Kafka cluster, group ID and three internal topic names. The names are examples. This excerpt omits connectivity, converters, security and plugin settings.

```properties
group.id=orders-connect-lab
config.storage.topic=orders-connect-configs
offset.storage.topic=orders-connect-offsets
status.storage.topic=orders-connect-status
```

| Setting | What survives a worker restart | Topic design |
| --- | --- | --- |
| `config.storage.topic` | Connector and task configurations | One partition, replicated and compacted |
| `offset.storage.topic` | Source progress in the default distributed setup used here | Multiple partitions, replicated and compacted |
| `status.storage.topic` | Reported connector and task states, including worker assignments in status records | May have multiple partitions, replicated and compacted |

**Log compaction** lets Kafka retain the latest value for a key while older versions become eligible for removal. Cleanup takes time. These topics support state recovery. Keep a separate audit history if you need a complete timeline of changes.

Use a distinct worker group and internal topic set for each independent Connect cluster sharing the same Kafka cluster. Verify the actual topic partition counts, replication and cleanup policy. Make the required plugin version and external dependencies available to every worker that can receive the task. A task can recover its configuration and still fail to start if its new worker lacks the plugin.

### Three different meanings of position

1. A **source partition** identifies an input stream in the external system. Here the streams are A and B.
2. A **source offset** is the connector's description of progress within that stream. Our fictional connector saves the last completed sequence number. A real database connector might use a log position with several fields.
3. A **Kafka offset** identifies a position in a Kafka topic partition. A sink task normally tracks its Kafka input with consumer group commits. That progress is separate from the source connector's external cursor.

The number 3 in B's source checkpoint does not identify Kafka partition 3 or a Kafka record at offset 3. Inspect the connector's documented offset format before interpreting it.

### Inspect status and progress

For an authorized Kafka Connect 4.1.2 lab, these are read-only REST requests relative to the worker's configured API endpoint. The offline simulation needs neither request.

```http
GET /connectors/orders-source/status
GET /connectors/orders-source/offsets
```

Check the connector state, each expected task ID, its state and its worker ID. Compare offset observations with source activity and actual output IDs. Status updates propagate asynchronously, so a response can briefly describe a previous assignment. A stationary cursor can be normal on an idle source. Compare the source partition and the units of its cursor before calculating a gap. For the file task below, 9 and 24 are byte positions. Subtracting them gives 15 bytes, which cannot tell you the number of records without knowing their encoding and lengths.

Read the cursor in the connector's own units. The file lab uses three bytes per line (two ASCII characters and a newline). A saved position of 9 therefore points just past B3. Starting there after publishing B5 repeats B4 and B5. A database log position or a file with variable-length lines needs its own interpretation. The worker's `offset.flush.interval.ms` controls how often it tries to commit offsets. It cannot tell you how many rows will repeat.

## 4. Trace the restart · 20 minutes

Assume an at-least-once source with contiguous event numbers starting at 1 in each stream. The business identity combines stream and sequence, so A4 and B4 are distinct. Worker w2 exits unexpectedly after Kafka acknowledges B5 but before the next source offset flush. Its last durable checkpoint is B3.

| Time | Observation | Interpretation |
| --- | --- | --- |
| Before exit | B1 through B5 are in Kafka. The saved position is 3 | Two published events lie beyond the checkpoint |
| 0 seconds | w2 exits | Task 1 loses its worker |
| 10 seconds | Task 0 runs on w1. Task 1 is unassigned | Source A can progress independently |
| 40 seconds | w2 rejoins and receives task 1 in this scenario | The worker reads B's saved position and resumes at 4 |
| 45 seconds | B4 through B8 are published | B4 and B5 appear again |
| 50 seconds | The source position reaches 8 | Check downstream effects before declaring recovery |

Kafka Connect's incremental cooperative rebalancing can leave work unassigned temporarily when a worker departs. The Kafka 4.1 default for `scheduled.rebalance.max.delay.ms` is 300,000 milliseconds, or five minutes. This allows a departing worker time to return. The 40-second return and assignment above are supplied observations. Actual timing and placement depend on group membership, protocol and configuration.

Download [connect-worker-restart.py](connect-worker-restart.py) and run it from its directory. On Windows with the Python 3.11 launcher, use `py -3.11` in place of `python3`.

```bash
python3 connect-worker-restart.py
```

Expected output

```text
t=0   w2 stops | B saved=3 published=5
t=10  w1 task 0 RUNNING | task 1 UNASSIGNED | A reaches 8
t=40  w2 rejoins | task 1 assigned to w2 | B source reaches 8
t=45  B emitted: 4 5 6 7 8
B repeated IDs: 4 5
t=50  B saved=8 | verify downstream effects
```

The script computes the IDs emitted after restart and compares their occurrences with the original publication history. The worker states and timestamps are synthetic. UNASSIGNED describes actual placement here. After an abrupt exit, asynchronous REST status may still show RUNNING. Confirm assignment and progress independently. The worker group coordinates Connect tasks and is separate from a sink consumer group. The script does not run Kafka Connect, force a rebalance or measure real offset flush timing.

### Change the evidence

```bash
python3 connect-worker-restart.py --case flushed
python3 connect-worker-restart.py --case expired
```

| Case | Last saved ID | Earliest retained ID | Expected result |
| --- | ---: | ---: | --- |
| replay | 3 | 1 | Publish 4–8. IDs 4 and 5 repeat |
| flushed | 5 | 1 | Publish 6–8. No repeated IDs |
| expired | 3 | 5 | Hold because the required restart sequence begins at 4 |

In the expired case B4 already appears in the synthetic Kafka output. Its absence from the source prevents the modeled reader from resuming at the requested boundary. It does not establish permanent business data loss. Preserve both histories and consult the connector's supported recovery procedure before deciding whether a new snapshot is needed.

For the replay case, B contributes five original records and five records after restart. There are ten publications for eight unique event IDs. Check whether the destination applied B4 and B5 twice. A repeated Kafka record can still result in one correct business effect if the destination recognizes repeated event IDs.

## 5. Diagnose the original alert · 10 minutes

Use this sequence when the connector says RUNNING but the dashboard is stale.

1. **Confirm demand.** Ask the source owner for the latest accepted change ID and time for each stream.
2. **Locate the affected task.** Compare expected task IDs with the status response. Distinguish an unassigned task from a failed task. For a failure, inspect the sanitized error and worker logs.
3. **Check the worker group.** Confirm membership, recent rebalances and the actual reassignment delay. Verify that eligible workers can load the plugin and access the source.
4. **Compare progress.** Follow the source checkpoint, published event IDs and destination outcomes. Check internal topic availability and permissions if state cannot be read or saved.
5. **Verify recovery.** Confirm new events arrive from both streams. Reconcile duplicates and missing effects. Preserve the checkpoint evidence before considering any offset change.

**Example handoff**

> Worker w2 exited while task 1 was reading source B. The saved cursor was B3, although Kafka already held B4 and B5. The task resumed and published through B8. The application owner will verify that B4 and B5 each caused one status change. Source A continued processing.

**Self-check** — Would increasing `tasks.max` prevent the two repeats? No. The replay window comes from the difference between acknowledged output and durable source progress. More tasks do not close that window.

**Lab observation.** A single FileStream task saved a byte position of 9 after B3. The worker exited after B5 reached Kafka. A replacement resumed from the saved position and published B4 through B8. The final byte position was 24. Ten records represented eight IDs. This byte cursor belongs to the file connector and is distinct from Kafka offsets.

### Primary references

- [Kafka 4.1.2 · Distributed worker settings](https://github.com/apache/kafka/blob/4.1.2/connect/runtime/src/main/java/org/apache/kafka/connect/runtime/distributed/DistributedConfig.java)
- [Kafka Connect user guide, worker modes and internal topics](https://kafka.apache.org/41/kafka-connect/user-guide/)
- [Kafka Connect administration, rebalancing and task status](https://kafka.apache.org/41/kafka-connect/administration/)
- [Kafka Connect configuration reference](https://kafka.apache.org/41/configuration/kafka-connect-configs/)
- Kafka 4.1.2 source for [source partition and offset semantics](https://github.com/apache/kafka/blob/4.1.2/connect/api/src/main/java/org/apache/kafka/connect/source/SourceRecord.java) and [connector REST endpoints](https://github.com/apache/kafka/blob/4.1.2/connect/runtime/src/main/java/org/apache/kafka/connect/runtime/rest/resources/ConnectorsResource.java)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 080, Source and sink connector lifecycles](080-source-and-sink-connector-lifecycles.md)
