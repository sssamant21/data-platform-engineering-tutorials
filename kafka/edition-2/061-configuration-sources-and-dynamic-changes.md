# Chapter 061 — Configuration sources and dynamic changes

[Previous · 060](060-detect-a-delayed-order-pipeline.md) · [Master contents](MASTER-TOC.md#part-11) · Part 11 · Administration and maintenance

**60 minutes** · Read-only investigation · [Python 3.11+ worksheet](config-source.py) · No cluster required

## 1. Explain a configuration mismatch · 5 minutes

The startup file for broker 10 says `num.io.threads=8`. A colleague says the platform team increased the cluster default to 10. The broker reports 12. Another engineer suggests restarting it to restore the file value.

**Can all three observations be correct?** Determine where the running value came from, who owns the change and what would happen if an override disappeared.

The exercise uses a self-managed Kafka 4.1.2 KRaft cluster with brokers 10, 11 and 12. Section 4 explains how the change path differs under Strimzi 1.0.1. All values are teaching examples. No command in this lesson changes a broker.

## 2. Find the winning value · 15 minutes

A **configuration source** is the layer that supplied a setting. An **override** is a higher-priority value that takes precedence over a lower layer. The **effective value** is what Kafka resolves for that resource. The **owner** is the person or system responsible for maintaining the setting. Kafka can tell you the source. You still need deployment records to identify the owner.

For the broker setting `num.io.threads`, Kafka checks the following layers in order. Stop at the first defined value.

| Priority | Kafka Admin API source | Where to look | Broker 10 |
|---|---|---|---:|
| 1 | `DYNAMIC_BROKER_CONFIG` | Dynamic override for this broker ID | 12 |
| 2 | `DYNAMIC_DEFAULT_BROKER_CONFIG` | Dynamic default shared by brokers | 10 |
| 3 | `STATIC_BROKER_CONFIG` | Startup configuration loaded by this broker | 8 |
| 4 | `DEFAULT_CONFIG` | Kafka 4.1 built-in default | 8 |

Broker 10 resolves to **12**. Its override is stored in KRaft metadata. Restarting the same broker with the same configuration leaves the override in place. Editing the startup file can change a future fallback while the visible value remains 12.

### Check the update mode before proposing a change

| Kafka update mode | Administrative consequence |
|---|---|
| `read-only` | Kafka does not support a live update through the dynamic broker configuration API. Review the setting-specific procedure and restart requirements. |
| `per-broker` | A dynamic setting can be supplied for a specific broker. |
| `cluster-wide` | Kafka supports a dynamic cluster default and individual broker overrides. |

The update mode describes how Kafka accepts the setting. It does not establish that changing it is safe or that every managed platform permits it.

**Scope matters.** A topic override such as `min.insync.replicas` can supersede the broker default for that topic. The producer’s `acks` belongs to the producer configuration. Changing one does not edit the other. Listener-specific security properties can have additional precedence rules. Use the worksheet only for the broker property it models.

### Separate an observation from a diagnosis

`num.io.threads` controls request-processing threads that can perform disk I/O. The Kafka 4.1 default is 8 and the update mode is cluster-wide. For this pool Kafka 4.1.2 uses positive integers and integer division for the lower bound. The permitted range is `max(1, current // 2)` through `2 × current`. Starting from 10, the range is 5 through 20. Starting from 11, the lower bound is still 5. Check the reverse direction too. A change from 11 to 5 cannot return directly to 11 because twice 5 is 10. A valid number can still worsen disk contention. Review [Chapter 052](052-broker-cpu-jvm-network-and-disk.md) before attributing queue time to an undersized thread pool.

## 3. Reconstruct a change and its rollback · 20 minutes

### A. Read the inventory

The platform team manages startup configuration and the cluster-wide default. A previous performance trial left an individual override on broker 10. The trial record names the Kafka operations team as its owner. Broker 11 is the proposed target for a new trial. Broker 12 has no explicit startup value for this key.

| Broker | Individual override | Cluster default | Startup value | Built-in |
|---|---:|---:|---:|---:|
| 10 | 12 | 10 | 8 | 8 |
| 11 | — | 10 | 8 | 8 |
| 12 | — | 10 | — | 8 |

Predict each effective value. Then imagine that the cluster default is removed. Which two brokers would report the same number from different sources?

**Answer.** Broker 10 stays at 12. Broker 11 would use its startup value of 8. Broker 12 would use Kafka’s built-in 8. Equal numbers can conceal different dependencies. If the built-in default changes during an upgrade, the two brokers could diverge.

### B. Run the offline worksheet

Save [config-source.py](config-source.py) locally. The worksheet models a proposed override on broker 11 and calculates the inherited value after its removal.

```bash
python3 config-source.py
```

```text
broker 10: 12 from DYNAMIC_BROKER_CONFIG
broker 11: 10 from DYNAMIC_DEFAULT_BROKER_CONFIG
broker 12: 10 from DYNAMIC_DEFAULT_BROKER_CONFIG
broker 11 proposal: 10 -> 14
after removing proposed override: 10 from DYNAMIC_DEFAULT_BROKER_CONFIG
Original value and source would return
```

Try two independent scenarios.

```bash
python3 config-source.py --target 21
python3 config-source.py --later-default 16
```

The first proposal exceeds twice the starting value. The second models a concurrent cluster default change while the temporary override is in place. Broker 11 would inherit **16** after removal, even though it started at 10. The worksheet flags this for review. It checks the direct return from the proposed size to the new fallback. Try `--target 5 --later-default 16`. Inheritance changes and the direct return exceeds the model’s upper bound of 10. No live change, intermediate step or authorization is verified.

**Rollback decision.** If a temporary override was originally absent, removing it restores inheritance. Setting an explicit value of 10 instead would pin broker 11 to 10 and hide future cluster updates. When the underlying default has changed, pause and agree with its owner on the intended final state. Recheck the allowed transition from the current value. If an override already existed before the trial, restore that original override through its owner.

### C. Inspect a real lab without editing it

Use the Kafka 4.1 distribution and an approved configuration reviewer account. Confirm the cluster identity and the actual broker IDs in the lab inventory. Set `LAB_BOOTSTRAP` to its broker endpoint, `REVIEWER_CONFIG` to a protected client properties file and `BROKER_ID` to the selected broker. In the course’s original single-node lab, IDs can differ from this example.

```bash
bin/kafka-configs.sh --bootstrap-server "${LAB_BOOTSTRAP:?set lab endpoint}" \
  --command-config "${REVIEWER_CONFIG:?set reviewer file}" \
  --entity-type brokers --entity-default --describe &&
bin/kafka-configs.sh --bootstrap-server "${LAB_BOOTSTRAP:?set lab endpoint}" \
  --command-config "${REVIEWER_CONFIG:?set reviewer file}" \
  --entity-type brokers --entity-name "${BROKER_ID:?set broker ID}" --describe &&
bin/kafka-configs.sh --bootstrap-server "${LAB_BOOTSTRAP:?set lab endpoint}" \
  --command-config "${REVIEWER_CONFIG:?set reviewer file}" \
  --entity-type brokers --entity-name "${BROKER_ID:?set broker ID}" --describe --all
```

The first command lists dynamic defaults. The second lists dynamic overrides for the selected broker. The third requests the broader configuration view. Inspect `num.io.threads` and the reported source information. A key missing from the second output can still have an effective value. An authorization failure leaves the result unknown.

For an Admin API integration, request synonyms with `DescribeConfigsOptions.includeSynonyms(true)`. Inspect the entry’s source and available alternative values. A static source reflects the loaded configuration. A file edited afterward may differ. Keep the raw output restricted and copy only the reviewed property, source, time and resource identity into the change record.

## 4. Identify the owner and design a canary · 10 minutes

A **canary** is a limited trial on a small part of the system. Start by confirming that the deployment supports the proposed scope.

| Deployment | First place to check | Change path |
|---|---|---|
| Self-managed Kafka | Startup templates, metadata overrides, deployment history | Use the approved administration process for the chosen layer. |
| Strimzi-managed Kafka | Kafka resource, operator status and any Git-managed source | Review supported properties under `spec.kafka.config` and how the Cluster Operator applies them. |
| Managed cloud service | Service configuration revision, supported property list and maintenance policy | Use the provider’s supported configuration workflow. |

Strimzi validates and reconciles supported properties. Some settings are controlled directly by the operator. A shared Kafka resource may affect several brokers. Do not assume a broker-specific experiment is available through that resource. Use a disposable deployment if the intended scope cannot be isolated. See [Chapter 037](037-reconciliation-and-resource-ownership.md).

### Proposed trial record

| Field | Example |
|---|---|
| Target and owner | Self-managed lab, broker 11, Kafka operations team |
| Hypothesis | Request handlers are saturated while CPU and storage still have spare capacity. |
| Before | Effective 10, inherited dynamic cluster default, individual override absent |
| Proposal | Temporary individual override of 14. Leave brokers 10 and 12 unchanged. |
| Controls | Same leader assignment, payload mix, ingress rate, durability and client settings |
| Evidence | Compare request queue p99, handler idle fraction, CPU throttling, device latency, ISR and producer p99. |
| Acceptance | In three matched runs, queue p99 improves by at least 20% each time, producer p99 stays at or below 50 ms and replication remains healthy. |
| Stop | Abort on replication deterioration, rising storage contention, lost telemetry or an unexpected configuration change. |
| Rollback | Recheck all layers. Remove only the temporary override if the intended fallback remains valid. Verify reported source and workload recovery. |

The limits are exercise assumptions. If the baseline queue p99 is 25 ms, a 20% reduction requires 20 ms or less. A trial at 18 ms with producer p99 of 54 ms fails the combined acceptance rule. Prefer repeated measurements on the same broker over treating a differently loaded peer as an identical control.

## 5. Verify and hand off · 10 minutes

1. Record the target cluster, broker, property, effective value, source, change owner and previous presence or absence of an override.
2. Refresh the inventory immediately before the approved change. If it differs from the reviewed state, stop and recalculate both the forward and reverse paths.
3. After the change, inspect the effective source and value on every intended target and at least one unaffected peer. Verify operator reconciliation where applicable.
4. Compare client and broker symptoms under matched load. A successful configuration request alone cannot demonstrate improvement.
5. At trial expiry, confirm the permanent decision or rollback. Remove the disposable worksheet if desired. No Kafka configuration was changed by this lesson.

**Example handoff**

> Broker 10 runs with 12 request-processing threads because an earlier trial left an individual override. Broker 11 inherits 10. We paused the proposed trial after the default changed to 16. The platform owner will confirm the intended baseline before Kafka operations revises the rollback plan.

**Knowledge check**

1. If broker 10’s startup file changes to 16 while its individual override remains 12, what should you expect after restart?
2. Can a dynamic cluster-wide setting differ between brokers?
3. A broker originally had an individual override of 12. A test changed it to 14. The cluster default is 10. What restores its original state?

**Answers**

1. The broker still resolves to 12 if the higher-priority configuration remains unchanged.
2. Yes. Individual overrides can take precedence over the dynamic cluster default.
3. Restore the individual override of 12 after checking the current state and permitted transition. Removing it would expose 10.

**Deliverable.** Submit the three-broker source table, the owner of each change and a rollback decision for the concurrent-default scenario.

## Primary references and validation

The Linux worksheet passed 512 source combinations, 15 invalid layer values and four resize boundary checks. In a disposable Kafka 4.1.2 cluster, broker 11 inherited 10, accepted 14 and returned to the inherited 10 after override deletion. Removing the temporary cluster default exposed the same value of 8 from different sources on brokers 11 and 12. Operator reconciliation and workload impact remain separate checks.

- [Kafka 4.1.2 · Thread pool validation](https://github.com/apache/kafka/blob/4.1.2/server/src/main/java/org/apache/kafka/server/DynamicThreadPool.java)
- [Kafka 4.1 · Broker configuration, dynamic precedence and thread updates](https://kafka.apache.org/41/configuration/broker-configs/)
- [Kafka 4.1 · Topic defaults and overrides](https://kafka.apache.org/41/configuration/topic-configs/)
- [Kafka 4.1.2 · ConfigCommand inspection options](https://github.com/apache/kafka/blob/4.1.2/core/src/main/scala/kafka/admin/ConfigCommand.scala)
- [Kafka 4.1 · Admin configuration sources](https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/admin/ConfigEntry.ConfigSource.html)
- [Kafka 4.1 · Requesting configuration synonyms](https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/admin/DescribeConfigsOptions.html)
- [Strimzi 1.0.1 · Broker configuration and reconciliation](https://strimzi.io/docs/operators/1.0.1/deploying)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 062, Topic and consumer group administration](062-topic-and-consumer-group-administration.md)
