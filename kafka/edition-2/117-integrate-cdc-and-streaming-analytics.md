# Chapter 117 — Integrate CDC and streaming analytics

[Previous · 116](116-build-the-order-platform.md) · [Master contents](MASTER-TOC.md#part-20) · Part 20 · Enterprise architecture and final project

**60 minutes** · Professional · [Debezium template](orders-cdc.json) · [Python audit](orders_audit.py) · [Offline tests](test_orders_audit.py)

## 1. Predict the result · 10 minutes

Checkout accepts two orders for $25.99 each and one for $8.02. The captured file contains two deliveries of the first and none of the second. A dashboard that adds every delivery displays three orders worth $60.00. Both figures match Checkout. Which customer order disappeared?

An **event ID** identifies one acceptance. A **partition and offset** identify one stored Kafka record within this topic. The same acceptance can occupy two offsets after a publisher restart. Compare the identities before trusting the sums.

Run the local exercise from the edition directory with Python 3.11+ and SQLite support. No broker or extra Python package is needed for these tests.

```bash
python3 -m unittest -v test_orders_audit
```

Read `test_equal_total_gap`. The audit rejects the missing second event even though the raw sum matches. In `test_rollback`, an injected failure between recording an ID and updating the dashboard leaves neither change committed.

In `test_interrupted_file_replay`, the reader stops after committing the first effect. Reopening the SQLite file shows one order worth 2,599 cents. Replaying all three events counts one repeat and ends at 6,000 cents. This tests a local file restart. A live group still needs a crash test between sink success and offset commit.

## 2. Connect the empty outbox · 15 minutes

For the live path use only the isolated Chapter 116 lab. Start with an empty source and topic, a new slot name, fresh Connect offsets and no other writers. Use a lab host inside the cluster network with access to the files, PostgreSQL service, Kafka advertised listeners and a private authenticated Connect endpoint. Reuse the Chapter 116 Bash session, including `db`, `evidence` and `set -euo pipefail`. Run the Python client in a reviewed environment with `confluent-kafka` installed. Record the client, worker and Debezium plugin versions.

Prepare a Kafka Connect worker pointed at the orders cluster with the Debezium PostgreSQL plugin, source exactly-once mode disabled for this simple offset exercise, topic creation disabled and permission to override producer acknowledgments. Pre-create the compacted Connect internal topics with suitable replication, including one partition for the configuration topic. Verify the worker override policy accepts `producer.override.acks`. Enable the Kafka FileConfigProvider under the alias `file`. Mount the password properties file and trusted CA at the template paths on every worker. Give the dedicated source role login, replication, database connect, schema usage and SELECT on the outbox. Check PostgreSQL host access and TLS hostname verification. Keep publication management with the database owner.

Read the [connector configuration](orders-cdc.json) in order.

| Stage | Result for the first acceptance |
|---|---|
| pgoutput and the existing insert publication | A change envelope for checkout.outbox |
| unwrap | The four fields of the inserted row |
| key then scalar | A single order ID serialized as UTF-8 text |
| route | The record goes to orders.accepted |
| dropContext | Remove only the three Debezium context headers identified below |
| JSON converter with schemas disabled | A JSON object without the Connect schema wrapper |

The lab contract expects no Kafka headers. The tested Debezium worker added `__debezium.context.connectorLogicalName`, `__debezium.context.taskId` and `__debezium.context.connectorName`. The final DropHeaders transformation removes these three names. Any other header still fails the bounded audit. Review tracing and governance requirements before adapting this rule to another stream.

Copy the template into the private evidence directory as `connector.json`. Replace only the lab hostname placeholder. Leave the password reference intact. Set `CONNECT_URL` to the verified HTTPS lab endpoint and `CONNECT_AUTH` to a private curl configuration file containing the required authentication settings.

```bash
api=(curl -q --fail --silent --show-error --config "${CONNECT_AUTH:?}" --proto '=https')
"${api[@]}" -H 'Content-Type: application/json' --data-binary "@$evidence/connector.json" \
  "${CONNECT_URL:?}/connectors" > /dev/null
"${api[@]}" "$CONNECT_URL/connectors/orders-cdc/status"
```

If creation times out, inspect the connector by name and confirm ownership and configuration before any retry. A lost response can follow a successful creation. Stop if the connector already exists unexpectedly or validation fails. The status request can race startup. Repeat only the status GET for up to two minutes, keeping the last response privately. Stop on FAILED or timeout. Confirm the connector and its single task are RUNNING. Check the empty initial snapshot has completed, streaming is active and the slot is consuming WAL. A running task alone cannot establish any of these data checks.

## 3. Commit a closed cohort · 10 minutes

A cohort is the fixed set of orders under review. Keep all other writers stopped. Run this once. The full join exposes orphan rows on either side as null IDs, which the checker rejects. Freeze the source before capturing Kafka.

```bash
"${db[@]}" -qAt <<'SQL' > "$evidence/source.jsonl"
BEGIN;
DO $$
BEGIN
  PERFORM checkout.accept_order('ord-42','evt-42-1',2599);
  PERFORM checkout.accept_order('ord-43','evt-43-1',2599);
  PERFORM checkout.accept_order('ord-44','evt-44-1',802);
END $$;
COMMIT;
SELECT json_build_object('event_id', b.event_id, 'order_id', o.order_id,
                         'amount_cents', o.amount_cents, 'currency', o.currency)
FROM checkout.orders o FULL JOIN checkout.outbox b
USING (order_id, amount_cents, currency)
ORDER BY o.order_id;
SQL
test "$(wc -l < "$evidence/source.jsonl")" -eq 3
```

Wait for capture progress through the transaction and stable topic ends. Check the connector logs and source slot if progress stalls. Do not reset offsets or drop a slot to clear a discrepancy.

## 4. Reconcile the stream and replay it · 15 minutes

The audit reader directly assigns all twelve partitions. It records each starting offset and exclusive end, then consumes the bounded range. With explicit assignment the group ID does not establish group membership or test join permissions. For example, an end of 3 with a start of 0 covers offsets 0, 1 and 2. This lab assumes dense offsets starting at zero on a fresh, nontransactional topic. Compaction, truncation or transaction markers require a different range check.

```bash
python3 orders_audit.py capture orders-kafka-bootstrap.orders-lab.svc:9092 \
  > "$evidence/events.tmp" 2> "$evidence/bounds.log"
mv "$evidence/events.tmp" "$evidence/events.jsonl"
audit=(python3 orders_audit.py "$evidence/source.jsonl" "$evidence/events.jsonl")
"${audit[@]}" "$evidence/dashboard.db"
"${audit[@]}" "$evidence/dashboard.db"
"${audit[@]}" "$evidence/rebuild.db"
```

With three clean deliveries, expect the following results.

| Run | Deliveries | Already applied | Orders | USD cents |
|---|---:|---:|---:|---:|
| Fresh dashboard | 3 | 0 | 3 | 6000 |
| Restart with same ledger | 3 | 3 | 3 | 6000 |
| Independent rebuild | 3 | 0 | 3 | 6000 |

Keep the bounds log with the capture. The file audit checks event identities and payloads. Use one format per file. Synthetic input can omit positions throughout. For a positioned capture, the file audit expects each partition to start at zero and advance by one in file order. A repeated event at a new offset is valid evidence of redelivery. Reusing an offset or skipping one invalidates the capture. Only the live reader checks headers and compares the observed ranges with broker watermarks. The file alone cannot rule out a missing tail.

The exercise limits the combined total to a signed 64-bit integer. Reject larger cohorts before writes because SQLite can promote an overflowing sum to floating point. Each event updates the SQLite ID ledger and running total in one transaction. Exact repeats have no second effect. Investigate every unexpected repeat even if the ledger reconciles. A changed amount under an existing ID blocks the run. Earlier valid events may already be committed. Retain the failed sample and isolate its dashboard.

## 5. Decide whether to proceed · 10 minutes

Preserve source rows, partition bounds, decoded deliveries, task status, both dashboard results and UTC observation times privately. Inspect the actual key, value and headers against Chapter 115. Reject missing or extra IDs, changed content, unexpected fields and mismatched aggregates. If capture ran too early, keep the original evidence and repeat into a new directory against the same frozen source. Never use a partial capture after a nonzero exit.

This small audit processes records from a file and replays the entire range on restart. It makes no Kafka group commits. For continuous processing, use the approved analytics group, commit only the next contiguous position after durable sink success and test a crash before that commit. Keep the source comparison outside the timed processing path. Chapter 118 needs independent commit and visibility timestamps. The file replay cannot establish live latency or sustained throughput.

Monitor retained WAL while the slot exists. If ending the lab, coordinate connector removal and retirement of the inactive lab slot with the database owner after confirming no restart needs its position.

**Lab observation.** The initial connector run emitted headers outside the audit contract. After the connector correction, two bounded captures of the same three committed events produced three dashboard entries totaling 6,000 cents. The second pass counted three repeats and added no effects. The test ran with a single loopback broker and a disposable PostgreSQL database.

### Primary references

- [Debezium PostgreSQL connector](https://debezium.io/documentation/reference/stable/connectors/postgresql.html)
- [Kafka Connect transformations and converters](https://kafka.apache.org/41/kafka-connect/user-guide/)
- [Python consumer assignment and watermarks](https://docs.confluent.io/platform/current/clients/confluent-kafka-python/html/index.html)
- [PostgreSQL replication slot monitoring](https://www.postgresql.org/docs/17/view-pg-replication-slots.html)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 118, Operate under peak load](118-operate-under-peak-load.md)
