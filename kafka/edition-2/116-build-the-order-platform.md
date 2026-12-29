# Chapter 116 — Build the order platform

[Previous · 115](115-business-requirements-and-architecture-decisions.md) · [Master contents](MASTER-TOC.md#part-20) · Part 20 · Enterprise architecture and final project

**60 minutes** · Professional · Bash · [Kafka manifest](orders-lab.yaml) · [Source migration](orders-source.sql) · [Replica check](orders-replicas.py)

## 1. Define the starting line · 10 minutes

Checkout asks when it can send the first order. Before answering, prove that the source can commit an order with its publication record and that Kafka has twelve healthy places to store events. Leave both systems empty for the capture exercise in Chapter 117.

Use a dedicated, disposable Kubernetes cluster with a fresh `orders-lab` namespace, a compatible Strimzi operator watching it, the Chapter 016 v1 APIs and a default storage class. Provide three schedulable workers and capacity for three 64 GiB claims plus system overhead. The combined broker/controller roles and internal, unauthenticated plaintext listener are for a private synthetic exercise only. Isolate the cluster from other users and networks. Access controls from Chapter 115 remain an open release requirement.

Provision a separate empty PostgreSQL 17 database named `orders_lab` with logical WAL, available replication slots and WAL senders, and an owner allowed to create a publication. Configure a private libpq service named `orders_lab` for that database. Keep credentials outside Git. Database provisioning and operator installation are prerequisites.

Set `LAB_CONTEXT` independently from the approved lab inventory. Compare the API server and namespace with that inventory before running the deployment block. From a clean checkout in `kafka/edition-2`, use one Bash session. Stop on any unexpected result. Review the displayed context, namespace, storage class and database endpoint against your lab inventory before applying changes.

```bash
set -euo pipefail
umask 077
export PYTHONDONTWRITEBYTECODE=1
changes=$(git status --porcelain)
test -z "$changes"
evidence=$(mktemp -d)
echo "$evidence"
git rev-parse HEAD | tee "$evidence/revision"
sha256sum orders-lab.yaml orders-source.sql order-brief.json orders-replicas.py > "$evidence/inputs"
ctx=$(kubectl config current-context)
test "$ctx" = "${LAB_CONTEXT:?Set LAB_CONTEXT from the approved disposable cluster inventory}"
echo "$ctx" | tee "$evidence/context"
k=(kubectl --context "$ctx" -n orders-lab)
"${k[@]}" version > "$evidence/kubernetes"
"${k[@]}" get storageclass
"${k[@]}" get kafka,kafkanodepool,kafkatopic,pvc,pods
db=(psql -X -v ON_ERROR_STOP=1 service=orders_lab)
"${db[@]}" -c '\conninfo' -c 'SHOW server_version' -c 'SHOW wal_level' \
  -c 'SHOW max_replication_slots' -c 'SHOW max_wal_senders' | tee "$evidence/source"
```

## 2. Deploy the Kafka resources · 15 minutes

The node pool creates three Kafka processes. The topic assigns three copies of every partition across those processes. On this cluster each broker therefore holds one copy of every partition. Three 64 GiB volumes give roughly 64 GiB of raw space per complete copy before overhead. Recalculate the [brief](order-brief.json) for your workload and reserve space for indexes, internal topics and growth. A storage request alone cannot establish the replay window.

```bash
"${k[@]}" apply --dry-run=server -f orders-lab.yaml
"${k[@]}" apply -f orders-lab.yaml
"${k[@]}" wait kafka/orders --for=condition=Ready --timeout=900s
"${k[@]}" wait kafkatopic/orders-accepted --for=condition=Ready --timeout=300s
"${k[@]}" get pods -o wide | tee "$evidence/placement"
"${k[@]}" get pvc | tee "$evidence/storage"
"${k[@]}" get kafka/orders kafkatopic/orders-accepted -o yaml > "$evidence/resources"
"${k[@]}" get pods -o jsonpath='{range .items[*]}{.metadata.name}{" "}{.status.containerStatuses[*].imageID}{"\n"}{end}' > "$evidence/images"
```

Check that each observed generation matches its resource generation. Verify Kafka 4.1.2, metadata level 4.1-IV1, three bound volumes and three distinct broker hosts. Scheduling can place multiple Pods on one worker. If that happened, correct placement before claiming worker fault tolerance. Record the operator release and running image ID from its installation namespace alongside the broker image IDs. If a wait expires, inspect events and resource conditions before retrying.

## 3. Inspect the running topic · 15 minutes

Use a running broker Pod from the dedicated pool. Compare the broker's view with the manifest. Keep diagnostics on stderr separate from the captured report.

```bash
pod=$("${k[@]}" get pods -l strimzi.io/pool-name=dual -o jsonpath='{.items[0].metadata.name}')
cli=("${k[@]}" exec "$pod" -c kafka --)
server=orders-kafka-bootstrap:9092
"${cli[@]}" /opt/kafka/bin/kafka-topics.sh --bootstrap-server "$server" \
  --describe --topic 'orders[.]accepted' > "$evidence/topic"
python3 orders-replicas.py < "$evidence/topic"
"${cli[@]}" /opt/kafka/bin/kafka-configs.sh --bootstrap-server "$server" \
  --entity-type topics --entity-name orders.accepted --describe --all | tee "$evidence/config"
```

Expect twelve distinct partition IDs from 0 through 11, each with a leader and three distinct replicas in sync. **ISR** means the replicas currently keeping up with the leader. Two in sync can still meet the minimum write threshold with a healthy leader and producer `acks=all`. Starting a failure drill in that state consumes the margin for another loss. For this three-broker lab, every partition must use the same three broker IDs, although replica order can vary. Compare those IDs with your broker inventory. The topic selector is a regular expression. The bracketed dot matches a literal period. The checker requires the topic summary and rejects inconsistent broker sets, duplicate fields and reassignment rows. Wait for a stable sample with full ISR before starting the drill. This specific placement rule would be inappropriate on a larger cluster with more brokers than replicas.

Run `python3 -m unittest test_orders_replicas` to try the [offline cases](test_orders_replicas.py). The parser follows the [Kafka 4.1.2 topic report format](https://github.com/apache/kafka/blob/4.1.2/tools/src/main/java/org/apache/kafka/tools/TopicCommand.java).

Save the topic ID and map each replica ID to its Pod, node and failure domain. Compare the mapping with the rack label configuration, if enabled. A replacement topic can have the same name and a full ISR with none of the original records. Stop a continuity drill on an unexpected topic ID change and reconcile the source before proceeding.

Separately verify `min.insync.replicas=2`, `cleanup.policy=delete`, `retention.ms=216000000` and `retention.bytes=-1`. The latter removes the topic's per-partition byte limit. Monitor free disk independently. Verify producer acknowledgments when configuring CDC in Chapter 117.

## 4. Test atomic acceptance · 15 minutes

Apply the migration once. The composite foreign key prevents an outbox row from changing the order's amount or currency. The function performs both inserts in the caller's transaction. A duplicate event ID fails the second insert and rolls back the first. Restrict application writes to an approved acceptance path before granting access. The function runs with caller privileges. An EXECUTE grant alone does not confer INSERT rights. Use the owner only in this isolated lab. Direct writes to the orders table could bypass the function. For deployment, design and test a restricted write service or separately reviewed privilege boundary.

```bash
"${db[@]}" -f orders-source.sql
"${db[@]}" <<'SQL' | tee "$evidence/acceptance"
BEGIN;
SELECT checkout.accept_order('ord-42', 'evt-42-1', 2599);
DO $$
BEGIN
  BEGIN
    PERFORM checkout.accept_order('ord-43', 'evt-42-1', 300);
    RAISE EXCEPTION 'Duplicate event accepted';
  EXCEPTION WHEN unique_violation THEN
    IF EXISTS (SELECT FROM checkout.orders WHERE order_id = 'ord-43') THEN
      RAISE EXCEPTION 'Partial order survived';
    END IF;
  END;
END $$;
SELECT * FROM checkout.orders JOIN checkout.outbox USING (order_id, amount_cents, currency);
ROLLBACK;
SELECT (SELECT count(*) FROM checkout.orders) AS orders,
       (SELECT count(*) FROM checkout.outbox) AS events;
SELECT pubname, schemaname, tablename FROM pg_publication_tables
WHERE pubname = 'orders_acceptance';
SQL
```

Expect one joined row worth 2,599 cents, then two zero counts and one publication entry for `checkout.outbox`. The outer rollback discards the practice order. A publication identifies changes eligible for capture. No connector has read them yet.

## 5. Make the handoff decision · 5 minutes

Record UTC time, owner, revision, runtime versions, placement, config comparison and SQL results in a private run log. Keep a redacted copy of the evidence outside the temporary directory. Mark missing checks pending. Proceed only with a clean source, healthy replicas and reviewed settings. A passing sample leaves sustained throughput, authenticated access, replay and regional recovery unproven.

Keep the isolated lab for Chapter 117 or retire it through the lab owner's cleanup process. The manifest retains volume claims. Inventory retained claims, backing disks and the separate database before closing the cost record.

**Lab observation.** On a reduced-size kind cluster, the checker confirmed twelve partitions with leaders and full ISR before and after replacing one broker pod. The topic ID and all three PVC identities remained unchanged. The empty topic test did not establish durability under host loss.

### Primary references

- [Strimzi deployment guide](https://strimzi.io/docs/operators/latest/deploying.html)
- [Kafka 4.1 topic configuration](https://kafka.apache.org/41/configuration/topic-configs/)
- [PostgreSQL 17 logical replication prerequisites](https://www.postgresql.org/docs/17/logical-replication-config.html)
- [PostgreSQL 17 publication definition](https://www.postgresql.org/docs/17/sql-createpublication.html)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 117, Integrate CDC and streaming analytics](117-integrate-cdc-and-streaming-analytics.md)
