# Chapter 030 — Replay a failed payment workflow

[Previous · 029](029-transactions-and-external-side-effects.md) · [Master contents](MASTER-TOC.md#part-05) · Part 05 · Producers, consumers and delivery semantics

**90 minutes** · Part 05 capstone · [Python 3.11+ replay lab](payment-replay.py) or paper · No Kafka cluster required

The receipts worker stopped after saving a payment. Its replacement is about to read the same event. The incident lead asks, **“If we restart now, will we charge anyone twice?”**

Your job is to predict the replay, prove which operations reached a mock ledger and recognize when a duplicate ID needs investigation. Submit a reconciliation table and a short incident decision. Try Sections 1–4 before reading the answer key.

This lab uses synthetic IDs and integer US cents. It starts local Python processes and writes a temporary SQLite database. The Kafka records and group checkpoint are simulated. There is no payment provider, network call or live group reset.

## 1. Reconstruct the input · 10 minutes

A single worker reads partition 0 of `payments.v1`. The group’s initial committed next position is 40. The end position is 44. All four records are available. The mock provider accepts one charge per **operation ID**. A repeat is valid only when the amount matches the saved amount. Currency and account are fixed for this exercise.

| Offset | Operation ID | Amount in cents | Origin |
|---:|---|---:|---|
| 40 | pay-A | 1,200 | Checkout |
| 41 | pay-B | 2,500 | Checkout |
| 42 | pay-A | 1,200 | Recovery job resubmits the same operation |
| 43 | pay-C | 800 | Checkout |

The independent checkout manifest lists three intended operations, pay-A for 1,200 cents, pay-B for 2,500 cents and pay-C for 800 cents. Use that manifest to verify the final ledger. Summing the input rows would count pay-A twice.

A successful producer callback exists for each offset. [Chapter 025](025-producer-buffers-batching-and-acknowledgements.md) explains which write the callback confirms. [Chapter 026](026-retries-idempotence-and-ordering.md) explains why a second application submission can produce another record with the same payload.

**Predict before running.** How many distinct offsets, operation IDs and intended ledger entries should you find? Which pair of offsets refers to the same operation?

## 2. Locate the failure window · 15 minutes

The worker processes one record at a time. Its mock ledger and simulated group checkpoint use separate SQLite transactions so that the first write can survive without the second.

| Step | Worker action | Durable state |
|---|---|---|
| 1 | Apply offset 40 and save the next position. | pay-A exists. Next position is 41. |
| 2 | Apply offset 41 and commit its ledger entry. | pay-A and pay-B exist. Next position is still 41. |
| 3 | Exit before saving the next position. | The ledger and checkpoint survive the worker. |
| 4 | A replacement opens the database. | It reads the saved position and starts there. |

Which ID will be processed at the same offset by both workers? Which ID appears at two different Kafka offsets? Write these down separately. They have different causes.

Before writing, the replacement checks for exactly one integer next position from 40 through 44. It verifies that every earlier input has a matching ledger entry. A checkpoint of 42 with only pay-A recorded would skip pay-B, so the worker stops before posting pay-C. This check requires the complete retained input and a single sequential worker. Only the operation at the checkpoint can have been saved ahead of progress in this isolated ledger. At 41, pay-B may already exist after a crash. Finding pay-C at that point is inconsistent with sequential execution. The worker holds before writing if it finds a later or unknown operation or a stored amount that differs from the checkout manifest. This rule assumes a dedicated ledger for this fixture. A shared provider ledger requires reconciliation scoped to the relevant operations and workers.

The replacement consults the ledger for each operation. The primary key prevents a second row under the same ID. After an insert conflicts, the worker compares the stored amount with the requested amount. A matching amount allows progress. A different amount stops the worker before it advances the checkpoint.

This follows the checkpoint rule in [Chapter 027](027-consumer-polling-and-offset-commits.md). A real consumer must also verify that it still owns the partition, as discussed in [Chapter 028](028-group-coordination-and-rebalancing.md). This exercise runs workers sequentially and does not model concurrent ownership.

## 3. Restart and reconcile · 25 minutes

Run from the Edition 2 directory. On Windows with the Python 3.13 launcher, substitute `py -3.13` for `python3`. Keep the script’s output for your assessment. Each invocation starts with a fresh temporary database and removes it on exit.

```bash
python3 payment-replay.py
```

Expected output follows.

```text
40 pay-A posted
41 pay-B posted
stopped | next=41 | {'pay-A': 1200, 'pay-B': 2500} | cents=3700
41 pay-B matched
42 pay-A matched
43 pay-C posted
restart | next=44 | {'pay-A': 1200, 'pay-B': 2500, 'pay-C': 800} | cents=4500
repeat | next=44 | {'pay-A': 1200, 'pay-B': 2500, 'pay-C': 800} | cents=4500
```

The first child process deliberately exits with code 75 after the ledger commit. The parent records the checkpoint and launches a new child. The parent then applies all four input records directly to the ledger a second time without changing the checkpoint. This final pass tests duplicate handling independently of consumer position.

- **posted** means the operation created a new ledger entry.
- **matched** means an existing operation had the expected amount.
- **restart** shows the ledger after the replacement reached the end.
- **repeat** shows the ledger after the independent duplicate check.

Fill in this table using the first two workers’ output. Exclude the final independent pass from the attempt counts.

| Operation | Source offsets | Worker attempts | New entries | Final cents |
|---|---|---:|---:|---:|
| pay-A | | | | |
| pay-B | | | | |
| pay-C | | | | |

**Change the failure point.** Run one command at a time. Predict the checkpoint at the stop and the first operation that the replacement will see.

```bash
python3 payment-replay.py --stop 40
python3 payment-replay.py --stop 42
python3 payment-replay.py --stop 43
```

The stop happens after the ledger transaction, even when the operation matched an existing row. In every successful trial, verify each ID and amount against the independent manifest, the final next position and the unchanged repeat result. A matching total alone could hide two incorrect amounts that cancel each other out.

## 4. Investigate a conflicting duplicate · 15 minutes

The recovery job now reuses pay-A at offset 42 with **1,500 cents**. The checkout manifest still says 1,200 cents. Before running, decide what should happen to pay-C.

```bash
python3 payment-replay.py --conflict
```

This negative test intentionally returns exit code 2. Look for the HOLD line to distinguish the business conflict from an invalid command-line argument. The parent verifies the held checkpoint and individual saved amounts before returning 2. With `--stop 42` or `--stop 43` plus `--conflict`, the first worker encounters the conflict before the planned stop. No restart occurs.

```text
40 pay-A posted
41 pay-B posted
stopped | next=41 | {'pay-A': 1200, 'pay-B': 2500} | cents=3700
41 pay-B matched
42 HOLD | pay-A has 1200 cents, received 1500
held | next=42 | {'pay-A': 1200, 'pay-B': 2500} | cents=3700
```

Answer three questions before continuing.

1. Why would ignoring all duplicate IDs hide a problem?
2. What would advancing the checkpoint to 43 do to the unresolved record?
3. What evidence would justify processing the remainder of the partition?

The example deliberately stops a sequential worker. A production system may have a reviewed policy for isolating a conflicting record and continuing. That design must preserve the event, ownership, ordering requirements and a way to reconcile it later.

## 5. Compare your findings and write the handoff · 20 minutes

### Successful restart

| Operation | Source offsets | Worker attempts | New entries | Final cents |
|---|---|---:|---:|---:|
| pay-A | 40, 42 | 2 | 1 | 1,200 |
| pay-B | 41 | 2 | 1 | 2,500 |
| pay-C | 43 | 1 | 1 | 800 |
| **Total** | **4 distinct offsets** | **5** | **3** | **4,500** |

Pay-A was resubmitted by the application. Pay-B was delivered again because its ledger write survived while the checkpoint remained at 41. Both duplicate attempts matched entries. No extra mock charge was created. The final position of 44 covers all four input records.

| Stop after offset | Saved next position | First operation on restart | Why it matches |
|---:|---:|---|---|
| 40 | 40 | pay-A | The initial insert survived. |
| 41 | 41 | pay-B | The second insert survived. |
| 42 | 42 | pay-A | The original entry came from 40. |
| 43 | 43 | pay-C | The final insert survived before the checkpoint advanced. |

### Conflicting restart

Hold at 42. The amount differs by 300 cents. Ignoring the conflict would conceal a changed request, and advancing to 43 would bypass it during normal recovery. The ledger still has 3,700 cents. Pay-C is pending behind the conflict. It has not failed a payment attempt.

Preserve both redacted requests, their operation ID, offsets, currency, source references and processing results. Ask the payment owner to verify the intended amount and the actual provider outcome. If another charge is genuinely required, it needs an independently authorized business operation. A new ID used merely to bypass a conflict risks an additional charge.

[Chapter 029](029-transactions-and-external-side-effects.md) explains why the lab cannot prove a real provider’s behavior. Here the local insert **is** the mock charge. With a remote provider, the provider could accept a request before a local receipt is written. Verify the provider’s operation reference and idempotency guarantees before resubmitting uncertain work.

### Example incident handoff

> The original replay reconciled three intended payments totaling 4,500 cents. In the conflict trial, the worker stopped at offset 42 because pay-A changed from 1,200 to 1,500 cents. The original entry is intact and pay-C remains pending. The payment owner will verify the source request and provider outcome before the worker resumes.

## 6. Score the assessment · 5 minutes

Award one point for each demonstrated criterion.

| Area | First point | Second point |
|---|---|---|
| Diagnosis | Distinguishes pay-A resubmission from pay-B redelivery | Explains why 41 is the restart position |
| Restart | Predicts all four stop positions | Verifies the final checkpoint of 44 |
| Reconciliation | Checks each ID and amount against the manifest | Proves the repeat pass leaves the ledger unchanged |
| Conflict | Preserves the original pay-A amount | Holds at 42 and explains why pay-C is pending |
| Communication | Names the recovery owner and evidence needed | Explains where the mock ledger differs from a real provider |

Aim for **8/10**. Rework any decision that bypasses the conflict or authorizes an unverified payment retry. Paper answers demonstrate reasoning. Record the command outputs separately if you completed the practical lab.

## Primary references

- [Apache Kafka 4.1 · Delivery semantics and external systems](https://kafka.apache.org/41/design/design/)
- [Apache Kafka 4.1 · Producer retry scope and application resubmission](https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/producer/KafkaProducer.html)
- [Apache Kafka 4.1 · Consumer positions and committed offsets](https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/consumer/KafkaConsumer.html)
- [SQLite · Unique constraints and conflict handling](https://www.sqlite.org/lang_upsert.html)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 031, Controller roles and quorum membership](031-controller-roles-and-quorum-membership.md)
