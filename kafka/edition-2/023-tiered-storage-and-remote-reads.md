# Chapter 023 — Tiered storage and remote reads

[Previous · 022](022-compaction-tombstones-and-state-reconstruction.md) · [Master contents](MASTER-TOC.md#part-04) · Part 04 · Topics, replication and storage

**60 minutes** · Replay investigation · Paper or [Python 3.11+ worksheet](tiered-reads.py) · No cluster required

An order reconciliation job stalls at offset 167. A live dashboard reads offset 480 from the same partition without delay. An engineer checks the broker disk and finds that local data begins at 300. **Has Kafka lost offset 167?**

You will use three offset boundaries to choose a read path, check whether the deployment supports that path and decide whether resetting the reconciliation job would skip data.

## 1. Follow one segment through storage · 10 minutes

In [Chapter 021](021-log-segments-indexes-and-retention.md) we examined a local log. Now imagine a separate deployment of `orders.lifecycle.v1` using Apache Kafka 4.1.2 with tiered storage and `cleanup.policy=delete`. It has a short local retention period and a longer total replay window.

**Tiered storage** lets Kafka serve one partition’s history from two places. Brokers use local disk for recent writes. A storage plugin copies completed segments and associated files to an external system such as an object store. A consumer continues to request Kafka offsets from a broker.

| Stage | What happens to the segment containing 167? | Evidence to look for |
|---|---|---|
| Active | The leader appends batches locally and followers replicate them. | The segment is still open. |
| Rolled | A newer segment accepts writes. The old segment can be copied once eligible. | The segment has closed and the data is committed. |
| Copied | Kafka tracks the completed remote copy. The local copy can still exist. | Remote metadata confirms completion for the correct topic, partition and offset range. |
| Local copy removed | Local retention reclaims space after successful offload. | The local start advances beyond 167 while the overall start remains at or below 167. |
| History expires | Overall retention eventually removes the old range from Kafka’s readable history. | The overall start advances beyond 167. |

An acknowledged produce request confirms the configured Kafka write conditions. It cannot establish that the segment has already reached remote storage. Track upload progress separately. A prolonged copy failure can leave older data on broker disks and increase disk pressure.

## 2. Check whether the deployment supports tiering · 10 minutes

The course [lab manifest](kraft-lab.yaml) selects Kafka 4.1.2 and a persistent volume. It does not enable the broker tiering feature or configure a remote storage implementation. Leave the lab unchanged. A Kubernetes persistent volume alone provides no evidence that Kafka uploaded a segment.

Use this checklist when reviewing a proposed environment. Record the version, evidence and owner for each row. Treat missing evidence as unresolved.

| Check | Evidence needed for Apache Kafka 4.1 |
|---|---|
| Broker support | Verify `remote.log.storage.system.enable=true` on the brokers and check the distribution’s compatibility documentation. |
| Storage provider | Identify the installed `RemoteStorageManager` implementation, class name, dependency loading path and supported backend. Apache Kafka supplies the interface. A production provider must be selected separately. |
| Remote metadata | Identify the `RemoteLogMetadataManager`. Kafka’s default implementation stores metadata in an internal topic and requires `remote.log.metadata.manager.listener.name`. Check listener connectivity and metadata availability. |
| Topic | Verify `remote.storage.enable=true`, `remote.log.copy.disable=false`, active copying and a supported cleanup policy. Kafka 4.1 excludes compacted topics, including policies combining compaction and deletion. |
| Deployment | Verify operator and image compatibility, provider access from brokers, network reachability and storage lifecycle rules. Check for missing producer snapshots on legacy segments created before Kafka 2.8. |
| Acceptance test | In an isolated deployment, verify an identified record after its local segment has gone. Correlate the returned event ID and offset with broker remote fetch evidence. |

**Keep the compaction contract for Chapter 022’s customer topic.** The Apache Kafka 4.1 limitation rules out this tiering design for that topic. Changing it to delete-only could remove the only retained value for a customer.

## 3. Read the three boundaries · 15 minutes

Assume a stable snapshot of partition 1 with contiguous offsets, no open transactions and all records committed. The broker can serve all local data. The table describes evidence collected for the exercise.

| Offset range | Local copy | Completed remote copy |
|---|---|---|
| 100–199 | No | Yes |
| 200–299 | No | Yes |
| 300–399 | Yes | Yes |
| 400–499 | Yes, active | No |

The **overall log start** is 100, the earliest retained position. The **local log start** is 300, the earliest position on this broker’s local disk. The **log end** is 500, the next append position. In this exercise the consumer can read through 499.

```mermaid
flowchart TD
    A["Requested position"] --> B{"Below 100 or above 500?"}
    B -->|Yes| C["Outside retained range"]
    B -->|No| D{"Equal to 500?"}
    D -->|Yes| E["Wait for new records"]
    D -->|No| F{"Below 300?"}
    F -->|Yes| G["Locate remote segment and fetch"]
    F -->|No| H["Read locally"]
```

Trace position 167. It is above the overall start and below the local start. The broker needs remote segment metadata to locate the right copy. It can use cached or fetched indexes to find the batch, read remote data through the provider and return records to the consumer. The consumer needs no direct object-store client.

Position 300 is local even though another copy exists remotely. Position 500 is a valid place to wait. Position 501 is beyond this snapshot’s end. Do not use this simplified diagram to infer consumer visibility during open transactions or replication lag.

### Two retention windows

Consider a topic configured with the following illustrative values, with copying enabled.

| Topic property | Value | Meaning |
|---|---:|---|
| `local.retention.ms` | 86,400,000 | One day of local retention |
| `retention.ms` | 604,800,000 | Seven days of total retention |
| `local.retention.bytes` | -2 | Inherit the overall size limit |
| `retention.bytes` | -1 | No size limit in this example |

The seven days include the local day. A six-day-old event may require a remote read. Check actual offsets because segment boundaries, copy progress and cleanup scheduling affect what remains. A shorter size limit can also shorten history. The local limits must fit within their corresponding overall limits. With `remote.log.copy.disable=true`, new uploads stop and topic-wide retention governs expiration. Do not apply the one-day local estimate in that mode.

Estimate the storage footprint for 12 GiB of compressed log data per day across the topic. One local day at replication factor three gives roughly **36 GiB** across brokers. Seven days of completed segments at one logical remote copy gives roughly **84 GiB** before provider overhead. The tiers overlap. Allow additional space for active segments, indexes, delayed uploads and recovery. These estimates cannot size individual brokers without the partition distribution.

## 4. Reproduce a partial outage · 10 minutes

Run the commands in the Edition 2 directory. On Windows with the Python 3.13 launcher, substitute `py -3.13` for `python3`.

```bash
python3 tiered-reads.py 99 167 300 480 500 501
python3 tiered-reads.py 167 480 --fault metadata
python3 tiered-reads.py 167 480 --fault storage
```

Expected output, grouped by command, follows.

```text
99 | OUT OF RANGE
167 | REMOTE
300 | LOCAL
480 | LOCAL
500 | AT END
501 | OUT OF RANGE

167 | REMOTE METADATA UNAVAILABLE
480 | LOCAL

167 | REMOTE DATA UNAVAILABLE
480 | LOCAL
```

The worksheet classifies the **first requested position** using fixed boundaries. The two simulated faults assume that either the required mapping cannot be obtained or the mapped data cannot be fetched. The labels describe possible causes. They are not Kafka error codes. The worksheet never contacts a broker, reads an object or changes a consumer group.

Both faults produce the same user symptom. A successful read at 480 confirms that the local path works for that request. It cannot identify which remote dependency failed.

## 5. Decide how to recover · 10 minutes

**Keep the reconciliation job’s position at 167 while investigating.** Moving it to 300 would bypass 133 retained positions in this example. A reset cannot repair remote access.

1. **Confirm scope.** Capture the topic identity, partition, requested position, committed next offset, broker, timestamps and errors. Compare the overall earliest offset with the earliest local offset using supported administration tooling. Verify the end position and consumer isolation level.
2. **Check the mapping.** Look for completed segment metadata covering 167 and verify the metadata manager’s health. A list of object names alone cannot establish which segment Kafka should use.
3. **Check the provider.** Correlate broker fetch errors with provider timeouts, access denials, throttling or missing objects. Check whether a storage lifecycle policy removed files early. Preserve evidence without recording credentials or customer payloads.
4. **Separate slow from unavailable.** Compare remote fetch latency and throughput with local reads. Kafka 4.1 serves at most one remote partition per fetch request. This limit applies per request. It does not mean the application can subscribe to only one partition. Benchmark `max.partition.fetch.bytes` against memory and latency limits before tuning it. A larger fetch cannot resolve a denied request.
5. **Verify recovery.** Use a separate authorized reader with independent position tracking to fetch known records near 167, 299 and 300. Reconcile IDs and offsets across the boundary before resuming normal processing. Confirm the backlog drains without duplicate downstream effects.

If the overall start has already advanced beyond 167, investigate retention and an independent recovery source. Tiered data follows Kafka’s retention lifecycle. Do not disable tiering, remove objects or change storage lifecycle rules as a diagnostic shortcut. Some disablement options delete remote history.

## 6. Check your understanding · 5 minutes

1. The oldest local offset is 300. What other evidence do you need before declaring offset 167 expired?
2. The remote provider is healthy, but Kafka cannot locate the segment. Which component should you examine?
3. A test reads 350 successfully. Does this validate a remote-only replay?

**Answers**

1. Check the overall start. If 167 remains in range, verify the segment mapping and fetch path. Local absence alone cannot establish expiry.
2. Inspect the remote log metadata manager, its listener, internal topic when applicable and the mapping for the correct partition.
3. No. Position 350 still has a local copy. Use a remote-only position such as 167 and verify the broker’s remote fetch evidence.

## Primary references

- [Apache Kafka 4.1 · Tiered storage, implementation requirements and limitations](https://kafka.apache.org/41/operations/tiered-storage/)
- [Apache Kafka 4.1 · Broker storage manager settings](https://kafka.apache.org/41/configuration/broker-configs/)
- [Apache Kafka 4.1 · Local and overall retention settings](https://kafka.apache.org/41/configuration/topic-configs/)
- [Apache Kafka 4.1 · Consumer fetch limits](https://kafka.apache.org/41/configuration/consumer-configs/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 024, Investigate missing history](024-investigate-missing-history.md)
