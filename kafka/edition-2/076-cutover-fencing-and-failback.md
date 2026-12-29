# Chapter 076 — Cutover, fencing and failback

[Previous · 075](075-mirrormaker-2-and-offset-translation.md) · [Master contents](MASTER-TOC.md#part-13) · Part 13 · High availability and disaster recovery

**60 minutes** · [Python 3.11+ ownership exercise](regional-ownership.py) · No cluster required

## 1. Who can accept the next order? · 5 minutes

East normally accepts orders. West receives copies through MirrorMaker 2. The east checkout endpoint stops responding to the operations team. West is healthy. An engineer proposes updating DNS immediately.

A warehouse worker still has an open connection to east. A scheduled importer also sends orders directly to the old service. If west opens for writes while those paths remain usable, both regions could accept conflicting updates to the same order. This is a **split-brain** risk.

- **Cutover** moves responsibility for a workload to a different environment.
- **Fencing** prevents a former owner from continuing to perform protected operations, even if it restarts or reconnects.
- **Failback** returns responsibility to the original environment after reconciling work completed elsewhere.

The design goal for this exercise is **at most one region authorized to accept new business writes at any time**. A short interval with no authorized writer is deliberate. Multiple application instances within the authorized region can still serve requests.

## 2. Define the ownership rule · 10 minutes

Use a single authoritative order acceptance ledger for this example. Every path that creates an order must use it. The ledger records a region and an increasing ownership number called an **epoch**. The number identifies one period of ownership. It is local to this design and separate from Kafka's leader and producer epochs.

| Phase | Authorized region | Epoch | What happens to an old east worker using epoch 1? |
| --- | --- | ---: | --- |
| Normal operation | East | 1 | May submit a new order |
| East paused | None | 2 | Rejected |
| West active | West | 2 | Rejected |
| West paused | None | 3 | Rejected |
| East active again | East | 3 | Rejected even though the region matches |

Treat the paused state as an absence of authority. Accept only authenticated identities for east or west. A request claiming to be the paused state must fail even if it supplies the current epoch. During a rehearsal, check that all three probes (old owner, prospective owner and invalid identity) leave the acceptance ledger unchanged.

In this architecture the ledger must check ownership and record acceptance in one atomic operation. A worker that checks its permission, pauses and later writes without another check can race with cutover. The protected resource must reject stale authority when the write takes effect. If the authority cannot be reached or its state is uncertain, the design stops accepting new orders.

The ledger must itself survive the failure being tested. A separate editable flag in each region would allow the two copies to disagree. Production design also needs authenticated callers, durable ownership changes and controlled issuance of the new authority. An epoch number by itself is not a credential.

### Where Kafka fits

Kafka can fence an older transactional producer when a new producer initializes with the same `transactional.id` under the same cluster's transaction coordinator. Two independent clusters have separate coordinators. Reusing a transactional ID across east and west cannot enforce this regional ownership rule.

In the lab architecture, approved publishers send orders from the ledger to Kafka. Replication traffic may continue while new business submissions are paused. Inventory direct producers and consumers that trigger external effects such as charges or shipments. Any path that bypasses the ledger needs its own enforceable protection before this design can be accepted.

## 3. Plan the move to west · 15 minutes

Use a planned handover first. Write down the evidence required to proceed at each step.

| Step | Owner | Evidence required |
| --- | --- | --- |
| 1. Prepare west | Platform owner | Target capacity, credentials, schemas, broker endpoints and downstream services verified with isolated test traffic |
| 2. Pause east | Service owner | New intake stopped across APIs, jobs and retry workers. Existing requests tracked by event ID |
| 3. Fence east | Authority owner | The authoritative state permits no writer. A stale east request is rejected through each protected path |
| 4. Reconcile | Data owner | Accepted events tied to durable outcomes or a controlled recovery plan. Final source positions and target coverage recorded |
| 5. Review starts | Consumer owner | Source commits, translated checkpoints, actual target commits and replay risks compared for each partition |
| 6. Activate west | Incident commander and operator | Authorization recorded, ownership transferred once, west probe succeeds and stale east probes still fail |
| 7. Route and observe | Service owner | Clients reconnect, acknowledged orders become visible, duplicate checks pass and service indicators remain within agreed limits |

A negative probe needs an explicit rejection attributable to the fence. A timeout could mean the probe never reached the protected resource. Preserve its event ID and verify that it created no order. Use dedicated synthetic identities and destinations in an authorized rehearsal.

### What changes during an unplanned outage?

If east is unreachable, a graceful drain may be impossible. Determine whether the independent authority can block east even if its workers remain alive. Use the acceptance ledger to identify in-flight work and the latest reliable recovery point. Check that recovery meets the [agreed objectives](074-recovery-objectives-and-replication-strategy.md).

If exclusive ownership cannot be established, hold west activation and escalate the availability impact. A missed recovery deadline does not prove the old writer stopped. If activation itself times out, read the authoritative state before attempting another transition.

### Name the point where the plan changes

Before west accepts any work, abandoning the transfer still requires proof that west cannot write and a controlled grant back to east. Once west accepts even one new order, that order becomes part of the history east must recover. A DNS reversal alone can leave accepted orders invisible.

## 4. Test the handover · 15 minutes

Download [regional-ownership.py](regional-ownership.py) and run it from its directory. On Windows with the Python 3.11 launcher use `py -3.11 regional-ownership.py`.

```bash
python3 regional-ownership.py
```

Expected output

```text
east e1 ACCEPTED
west without proof HOLD
west ACTIVE
old east DENIED
west e2 ACCEPTED
west retry DUPLICATE
east missing e2 HOLD
east ACTIVE
old east after return DENIED
current east ACCEPTED
```

The script represents an authority with one Python object. The four evidence flags stand for blocked old write paths, reconciled outcomes, target readiness and reviewed consumer starts. The person running the exercise supplies these judgments. The script cannot verify them against a real system.

Trace e2 through the output. East's old request is denied. West accepts e2 and recognizes the retry by its stable event ID. During failback, the first attempt to activate east is held because the exercise declares e2 unreconciled. The second attempt assumes independent evidence now confirms it. No record transfer occurs inside the script.

**Predict the result** before adding these lines at the end of the file, inside the existing main block.

```python
    print(drill.admit("west", 2, "e4"))
    print(drill.admit("east", 3, "e2"))
    print(drill.activate("west", 2, ready))
```

1. The former west owner receives `DENIED`.
2. The current east owner receives `DUPLICATE` because e2 was already accepted in west.
3. The attempted activation returns `HOLD` because east still owns the workload and the request uses an older epoch.

The simulation uses a string to represent content. Immediately after west accepts e2, `drill.admit("west", 2, "e2", "changed")` returns `CONFLICT` and preserves the first entry. Once west pauses, neither site can accept orders until activation succeeds. In a real service, detect conflicting content under the same ID and investigate it. The in-memory dictionary disappears when the program exits. This exercise tests a sequential decision rule. It provides no distributed coordination, concurrency control, durable deduplication or Kafka fencing.

## 5. Reconcile and return to east · 15 minutes

East has recovered. West is serving customers. The original east topic contains e1 and the shared ledger records e2 under west ownership. East must remain blocked from new submissions during preparation.

1. **Rebuild the missing history.** Identify the authoritative transitions accepted during west ownership. Compare them with the recovered east state by event ID, business version and durable outcome.
2. **Verify the replication path.** With default MirrorMaker naming, east's `orders` can appear on west as `east.orders`. New local writes to west's `orders` can appear on east as `west.orders` if reverse replication is configured. A consumer subscribed only to east's local `orders` will not automatically read that remote topic. Document how it will obtain west's history without double processing.
3. **Prepare east while west serves.** Validate schemas, permissions, capacity and application behavior. Review [offset translation](075-mirrormaker-2-and-offset-translation.md) for the actual topic and group. Avoid copying numeric offsets between clusters.
4. **Establish a final boundary.** Pause west, fence its writers, resolve uncertain requests and reconcile the last changes since the initial comparison. If e2 remains unaccounted for, hold activation.
5. **Grant east fresh ownership.** Use the new epoch. Verify rejection of both the original east worker and the former west worker. Run a new east order through the full customer path, then restore routing and monitor.
6. **Restore standby protection.** Confirm the intended replication direction, validate coverage and check that the next recovery can meet its objectives. Keep the incident open if unexpected conflicting orders remain.

**Submit a handoff** with the current owner, epoch, last reconciled event, proof of stale-writer rejection and the condition that would stop the next change.

Send this update during the initial comparison, before pausing west. The script demonstrates a later hold after the pause.

> West owns order intake at epoch 2. East is reachable again, but we have not confirmed e2 in the recovered state. Keep west serving while the data owner reconciles e2. Before returning traffic, pause and fence west, verify the final changes and grant east a new epoch. Stop if either former writer can still accept an order.

**Self-check** — Why test the original east process after returning to east? Its region matches again. Rejecting epoch 1 proves the system distinguishes a stale process from the new owner in this exercise.

**Lab observation.** A shared SQLite transaction checked the current owner and epoch before accepting each ID. After west paused, the test copied 12 west records back to a fresh east topic. It checked the ordered offsets, keys and values and the full retained range `[0,12)` on both sides before enabling epoch 3. Checking only the first 12 records would miss an extra write at offset 12. Equal numeric bounds are specific to these two fresh, dense test partitions. For a real failback, compare each partition with its own approved boundaries and reconcile event identities across clusters. The original east writer at epoch 1 was still denied. The lab checked admission and Kafka publication separately. A crash between them requires its own recovery design.

### Primary references

- [Kafka cross-cluster mirroring and remote topic names](https://kafka.apache.org/41/operations/geo-replication-cross-cluster-data-mirroring/)
- [KafkaProducer transaction lifecycle](https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/producer/KafkaProducer.html) and [ProducerFencedException](https://kafka.apache.org/41/javadoc/org/apache/kafka/common/errors/ProducerFencedException.html)
- [Kafka producer configuration](https://kafka.apache.org/41/configuration/producer-configs/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 077, Safe failure injection and game days](077-safe-failure-injection-and-game-days.md)
