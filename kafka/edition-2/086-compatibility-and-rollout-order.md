# Chapter 086 — Compatibility and rollout order

[Previous · 085](085-event-contracts-and-schema-registries.md) · [Master contents](MASTER-TOC.md#part-15) · Part 15 · Schemas and Kafka Streams

**60 minutes** · [Python 3.11+ reader matrix](reader-matrix.py) · [Version 1](order-accepted.schema.json) · [Version 2](order-accepted-v2.schema.json)

## 1. Can checkout deploy first? · 5 minutes

Checkout wants to include a coupon code on `orders.accepted`. Only discounted orders will have the new field. The release owner expects older consumers to ignore it because it is optional. Billing, however, validates every value against the closed JSON Schema from [Chapter 085](085-event-contracts-and-schema-registries.md).

You own the release decision. Determine which consumer versions can read the new records, whether the new reader can replay history and which software can safely be rolled back after publication.

Use **writer** for the software that produces an event and **reader** for the software that interprets it. A service can play both roles on different topics. Assess each boundary separately.

## 2. Read compatibility in both directions · 10 minutes

Start with two versions. The old writer produces v1. The proposed writer produces v2. The rows below describe the cross-version checks.

| Policy | Question | Operational concern |
| --- | --- | --- |
| BACKWARD | Can the new reader consume old data? | Replay and rolling out consumers first |
| FORWARD | Can the old reader consume new data? | Existing consumers during a producer upgrade |
| FULL | Do both directions work? | Mixed deployments and rollback |
| NONE | Is the registry compatibility check disabled? | The application owner must provide separate safeguards |

Confluent Schema Registry's nontransitive policies compare a proposed version with the latest registered version. The corresponding `_TRANSITIVE` policies check the relevant direction against all prior versions under that subject. For example, BACKWARD_TRANSITIVE asks whether the proposed reader can process data from every previous registered version.

A topic might retain data from v1 after the subject reaches v5. Inventory replay sources such as archives, disaster recovery clusters and dead-letter queues too. A check against v4 alone does not demonstrate that a v5 consumer can replay v1.

**Deployment rule.** When only backward compatibility holds, update every affected reader before allowing the new writer to emit its new shape. When only forward compatibility holds, existing readers can accept new output, but switching producers first leaves old records in storage. Provide a reader that handles both shapes or a reviewed migration before deploying a reader that rejects history.

## 3. Review the proposed change · 10 minutes

The lab keeps the same topic, Kafka key and meaning of `amount_cents`. The amount already reflects any discount. A downstream service must never apply the discount a second time.

Version 1 requires `event_id`, `order_id`, `amount_cents` and `currency`. Both versions set `additionalProperties` to false. Version 2 adds the following entry inside `properties` and leaves the required list unchanged.

```json
{
  "coupon": {
    "type": "string",
    "minLength": 1
  }
}
```

A v2 writer may omit the coupon. The schema cannot tell whether the order was discounted. For example, a single space passes `minLength: 1`. Check the approved code and discount against checkout’s ledger in the application. When supplied, it must be a nonempty string. JSON null and an absent property have different meanings. The schema rejects null. The v1 reader rejects any supplied coupon because its allowed property list is closed.

| Reader | Old event without coupon | New event with coupon |
| --- | --- | --- |
| v1 | Accept | Reject |
| v2 | Accept | Accept |

To reproduce the inclusion check, remove only the coupon definition from a copy of v2. The result must equal v1, including the required list and all existing field constraints. For these specific schemas, every valid v1 value also satisfies v2. A single valid v2 event containing a coupon disproves the reverse direction. The example is backward compatible at the JSON instance level. A v2 producer that sends only undiscounted orders during a canary could conceal the incompatibility.

**What if v1 had allowed extra properties?** An old producer could have emitted `"coupon": 42`. The proposed v2 reader would reject that number. Inspect the original schema before classifying a change as safe.

## 4. Run the reader matrix · 20 minutes

Save [reader-matrix.py](reader-matrix.py), [order-accepted.schema.json](order-accepted.schema.json) and [order-accepted-v2.schema.json](order-accepted-v2.schema.json) in one directory. The lab uses Python 3.11 or later and the same JSON Schema validator as Chapter 085. If the package is already installed, skip the installation command. Otherwise use a lab virtual environment.

```bash
python3 -m pip install "jsonschema==4.26.0"
python3 reader-matrix.py
```

On Windows, use `py -3.11` instead of `python3` when targeting that interpreter, or `python` in an activated virtual environment.

```text
reader=v1 writer=v1 | PASS
reader=v1 writer=v2 | REJECT additionalProperties
reader=v2 writer=v1 | PASS
reader=v2 writer=v2 | PASS
replay reader=v1 | rejected offsets=[101]
replay reader=v2 | rejected offsets=[]
```

The script verifies each fixture against its own writer schema before testing both readers. The replay portion then examines one synthetic partition.

| Offset | Event ID | Value shape |
| ---: | --- | --- |
| 100 | evt-42-1 | v1 without coupon |
| 101 | evt-43-1 | v2 with coupon SAVE5 |
| 102 | evt-44-1 | v1 after the producer rolls back |

**Predict a restart.** The v1 billing consumer resumes at 100. It accepts the first record and rejects 101. Reverting checkout at 102 cannot change the bytes already stored at 101. A consumer configured to stop on validation failure might never reach 102. The worksheet deliberately validates every record independently to show all incompatible positions.

### Make the coupon mandatory

```bash
python3 reader-matrix.py --required
```

The script adds `coupon` to v2's required list in memory. Neither schema file changes.

```text
reader=v1 writer=v1 | PASS
reader=v1 writer=v2 | REJECT additionalProperties
reader=v2 writer=v1 | REJECT required
reader=v2 writer=v2 | PASS
replay reader=v1 | rejected offsets=[101]
replay reader=v2 | rejected offsets=[100, 102]
```

Now the proposed reader rejects both historical v1 records. The old reader still rejects the coupon-bearing record. Neither deployment order alone can handle this mixture. Keep the reader permissive about absence until a legitimate business rule exists for historical records. In this design, making coupons mandatory would also exclude full-price orders.

### Separate three kinds of evidence

1. **Instance validation** checks actual payloads against the selected schema. The Python exercise performs this step.
2. **Registry compatibility** checks a proposed schema against the configured subject history. For Confluent Schema Registry, inspect the effective subject policy and use the compatibility test endpoint before registration.
3. **Application behavior** includes deserialization, key checks, business calculations and side effects. Test the actual consumers with retained and proposed records. Verify that billing uses the final amount exactly once.

With the default topic-based subject naming used in Chapter 085, the Confluent API path for a policy-based compatibility test is shown below. It is a reference for an authorized test registry. For this candidate, use `schemaType` set to `JSON` and `schema` set to the serialized schema string. Inspect the response field `is_compatible` even on HTTP 200. A successful request can return false.

```http
POST /compatibility/subjects/orders.accepted-value/versions
```

The worksheet does not call this endpoint. A local pass cannot establish that the candidate passed the deployed registry's policy, schema dialect support or serializer checks.

**Challenge a latest-only test.** Consider a separate subject whose history spans a policy change. The earliest closed schema allowed an optional string coupon. The current closed schema omits that property. A candidate adds an optional integer coupon. Every current payload still fits, but a retained record containing `"coupon": "SAVE5"` fails the candidate reader. This reader test assumes the earlier removal was permitted under the policy then in effect.

## 5. Plan rollout and rollback · 15 minutes

Use the optional-coupon design. Assume the registry owner has verified the actual subject and policy. If the policy requires forward compatibility, stop and redesign the change before registration. Avoid weakening a shared policy to force the release through.

| Step | Owner | Evidence before proceeding |
| --- | --- | --- |
| Inventory readers | Service owner | Billing, analytics, connectors, replay jobs and standby readers identified |
| Test the contract | Registry owner | Candidate passes the effective policy. Required historical payloads are included in testing |
| Upgrade readers | Consumer owners | All active instances and restart images can handle both shapes. Coupon and full-price cases produce correct receipts |
| Enable a small writer canary | Checkout owner | At least one real test fixture contains the coupon. Check validation errors, lag, skipped records and billed amounts |
| Expand or stop | Release owner | Expand only if all affected paths pass. Stop new coupon emission on unexplained rejection or amount mismatch |

### Rollback decision

Before the first coupon-bearing record is published, check whether any test or alternate producer has already introduced the new shape. Once a coupon-bearing record exists, keep a compatible reader available wherever that record can reappear. A producer rollback limits new exposure. A reader rollback to v1 can break live processing or replay.

If billing fails at 101, pause expansion, preserve the failed record identity and determine whether any payment effect occurred. Restore the compatible reader and verify processing from a reviewed position. Skipping offset 101 to clear lag could omit a valid order.

**Example release handoff**

> Approve the reader-first rollout only after the registry and consumer checks pass. Billing v1 rejects the coupon at offset 101. Billing v2 accepts both shapes when the coupon is optional. If errors rise, disable new coupon emission and keep v2 readers available for existing records. Billing owns reconciliation of any affected orders.

**Self-check** — Which test would catch a billing service that accepts both schemas but subtracts the discount twice? Compare the resulting receipt with the authoritative order amount for a discounted order. Structural compatibility cannot establish the correctness of the calculation.

**Lab observation.** With the supplied closed JSON schemas on Schema Registry 8.1.0, the optional coupon passed BACKWARD_TRANSITIVE and failed FORWARD_TRANSITIVE and FULL_TRANSITIVE. A required coupon failed all three. The v1 validator rejected offset 101 after the producer returned to v1 at 102. Keep the upgraded reader available for historical replay.

### Primary references

- [Confluent schema compatibility modes and upgrade order](https://docs.confluent.io/platform/current/schema-registry/fundamentals/schema-evolution.html)
- [JSON Schema compatibility and content models](https://docs.confluent.io/platform/current/schema-registry/fundamentals/serdes-develop/serdes-json.html)
- [JSON Schema required and additional properties](https://json-schema.org/understanding-json-schema/reference/object)
- [Confluent Schema Registry compatibility API](https://docs.confluent.io/platform/current/schema-registry/develop/api.html)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 087, Streams topologies and repartitioning](087-streams-topologies-and-repartitioning.md)
