# Chapter 085 — Event contracts and schema registries

[Previous · 084](084-recover-a-stalled-cdc-pipeline.md) · [Master contents](MASTER-TOC.md#part-15) · Part 15 · Schemas and Kafka Streams

**60 minutes** · [Python 3.11+ lab](order-contract.py) · [JSON Schema](order-accepted.schema.json) · [Avro](order-accepted.avsc) · [Protobuf](order-accepted.proto)

## 1. Agree on what the event means · 5 minutes

Checkout accepts an order for $25.99. Billing reads an integer called `amount` and charges $2,599.00. Both services decoded the message successfully. What agreement was missing?

An **event contract** states what happened, how the record is represented and what a consumer may assume. A **schema** describes the structure and can enforce some of the rules. A **schema registry** stores and identifies schemas, tracks versions and can check proposed changes against a compatibility policy.

This lesson compares three ways to express the same event. You will test the JSON Schema version locally and decide what else a producer must verify before publishing.

## 2. Write the contract first · 10 minutes

The topic is `orders.accepted`. Checkout publishes an event after it durably accepts an order. The event does not authorize a new payment. The consumer may see the event more than once.

| Element | Agreement | Example |
| --- | --- | --- |
| Kafka key | UTF-8 order ID matching the value's order ID | `ord-42` |
| `event_id` | Nonblank identity of this acceptance, stable across retries | `evt-42-1` |
| `order_id` | Nonblank identity of the order | `ord-42` |
| `amount_cents` | Whole US cents from 0 through 9,223,372,036,854,775,807 | 2599 |
| `currency` | Exactly USD for this event version | `USD` |

Use the order ID to group related records by key. Use the event ID to recognize repeated delivery of the same acceptance. If a repeated event ID carries a different amount, preserve the evidence and investigate before applying another effect.

The logical value is shown as JSON for readability.

```json
{
  "event_id": "evt-42-1",
  "order_id": "ord-42",
  "amount_cents": 2599,
  "currency": "USD"
}
```

Write down the owning team, supported currencies, rounding policy and reference record for checking the amount. The exercise assumes the order ledger already holds an authoritative integer amount in cents. Do not derive it by multiplying an unverified floating-point value.

## 3. Compare three schema formats · 15 minutes

The files below are alternative designs for one value. Choose a format and compatible clients for a real topic. The examples do not mix encodings in one partition.

### Avro

Open [order-accepted.avsc](order-accepted.avsc). An Avro record has a name, namespace and fields. The amount uses a signed 64-bit `long`. The remaining fields use `string`.

```json
{"name": "amount_cents", "type": "long"}
```

An Avro binary reader needs the writer schema to interpret the bytes. It can also use a reader schema to resolve differences. A field default can supply a value when reading older data that lacks that field. A default does not make that field optional when encoding a record with the writer schema.

This file allows negative long values and arbitrary currency strings. Enforce the nonnegative amount and USD restriction in the application.

### Protocol Buffers

Open [order-accepted.proto](order-accepted.proto). Its message definition uses numbered fields.

```proto
syntax = "proto3";
package tutorial.orders;

message OrderAccepted {
  string event_id = 1;
  string order_id = 2;
  optional int64 amount_cents = 3;
  string currency = 4;
}
```

The numbers identify fields on the binary wire. Keep them stable and reserve removed numbers to prevent accidental reuse. The explicit `optional` on `amount_cents` gives generated clients a presence check. A free order with a supplied zero must be distinguishable from a missing amount. The application must check presence and reject missing values.

The string fields use implicit presence. An absent string reads as an empty string, which the contract rejects. The `int64` type permits negative numbers, so the consumer must still check the range. If a service uses ProtoJSON, check its mapping separately. The logical JSON example above is the input for the JSON Schema exercise.

### JSON Schema

Open [order-accepted.schema.json](order-accepted.schema.json). The file declares Draft 2020-12. The object requires all four fields and rejects additional properties. It uses integer bounds for cents, a constant for USD and minimum lengths for IDs.

JSON Schema treats `2599.0` as an integer because it has no fractional part. This lab adds a stricter application rule requiring a Python `int` from a lossless integer token. A floating-point parser can silently round a large value before validation. Reject ambiguous input at decoding time.

A minimum length of one still allows spaces. The application must reject whitespace-only IDs and compare the Kafka key with the value. The upper bound matches a signed 64-bit integer. Verify that every client can preserve large integers exactly, especially clients that parse numbers into floating-point values.

| Decision | Avro example | Protobuf example | JSON Schema example |
| --- | --- | --- | --- |
| Represent the amount | `long` | `optional int64` | Bounded integer |
| Detect an absent amount | Writer record requires it | Application checks presence | Validator checks `required` |
| Reject negative amounts | Application | Application | Validator |
| Reject currency other than USD | Application | Application | Validator |
| Confirm price against the order ledger | Application | Application | Application |

**Choose for a team.** A service with generated Protobuf clients can reuse its code generation workflow. An Avro pipeline can use writer and reader schemas for record resolution. A JSON-based integration can validate its existing JSON objects. Test available serializers, precision and schema evolution with the actual consumers before deciding.

## 4. Trace a registry lookup · 10 minutes

Use Confluent Schema Registry as a concrete example. A **subject** is the name under which a series of schema versions is managed. With the default `TopicNameStrategy`, the value subject for this topic is `orders.accepted-value`. A registry-managed key would have a separate `orders.accepted-key` subject. Our exercise uses a plain string key.

1. The contract owner checks a proposed value schema against the subject's compatibility policy and reviews its business meaning.
2. An approved schema is registered. Imagine it is version 3 under this subject and has schema ID 42. The version describes its place in the subject's history. The ID identifies the registered schema within the registry context. Identical schemas can share an ID across subjects.
3. A registry-aware serializer identifies the schema and encodes the value. In the conventional Confluent payload format, the message carries the schema ID along with the encoded data. Protobuf also uses message indexes to identify the message within the schema.
4. The consumer's deserializer obtains the matching schema from its cache or the registry and decodes the message. The application then checks the key, identity and business rules.

A broker accepting a record does not by itself prove application-level validation occurred. During a registry outage, a process with cached schemas may continue handling known records while a new process cannot resolve an unfamiliar ID. Test both a warm client and a fresh client during a recovery rehearsal.

**Review question** — A team changes the meaning of `amount_cents` to dollars without changing its type. Can a structural compatibility check reliably catch the change? No. Preserve the original unit and introduce an explicitly reviewed migration if the business meaning must change.

**Check both limits.** The Avro long and Protobuf int64 fixtures round-trip −9,223,372,036,854,775,808 and 9,223,372,036,854,775,807. Both tested writers reject the integers just outside that range. Apply the nonnegative business rule separately. Check the signed upper bound before serializing a shared event even if a JSON validator accepts a larger integer.

## 5. Test the contract and submit a decision · 20 minutes

Save [order-contract.py](order-contract.py) and [order-accepted.schema.json](order-accepted.schema.json) together. Use Python 3.11 or later with the `jsonschema` package. If needed, install it in your lab virtual environment. The validation run requires no Kafka or registry connection.

```bash
python3 -m pip install "jsonschema==4.26.0"
python3 order-contract.py
```

On Windows, use `py -3.11` in place of `python3` when using that interpreter, or `python` in an activated virtual environment.

```text
original | ACCEPT
zero | ACCEPT
missing | REJECT schema
integral-float | REJECT amount representation
fraction | REJECT schema
extra | REJECT schema
blank | REJECT blank ID
wrong-key | REJECT key mismatch
wrong-unit | ACCEPT
```

The validator checks the schema first. The program then checks the amount representation, rejects blank IDs and compares the supplied key with the order ID. ACCEPT means those checks passed. No price lookup or previous event history is available to this program.

### Explain the unexpected results

- **zero** passes because a free order is allowed. Presence matters even when the amount is zero.
- **extra** fails because the schema explicitly closes the object. Adding a coupon field can break an existing consumer using this schema.
- **wrong-key** passes value validation but fails the separate key check.
- **wrong-unit** contains 259900 cents. It is a permitted integer and represents $2,599.00. The ledger for this order says 2599 cents. Reject the discrepancy before publishing.

### Add the ledger check

In a local copy, insert the following lines inside `classify()` immediately before its final `return "ACCEPT"`. The fixture recognizes only one approved order.

```python
    ledger = {"ord-42": 2599}
    if value["amount_cents"] != ledger.get(key):
        return "REJECT ledger mismatch"
```

Run the program again. Both `wrong-unit` and `zero` should now fail the ledger check. Zero is valid for the format but incorrect for this order. The original event still passes.

**Submit** the format you would choose, one rule enforced by its schema, two checks outside that schema and the expected result when an older consumer sees the coupon field. Use the behavior of the specific reader you selected.

The exercise validates JSON Schema and Python rules. It does not compile the Protobuf definition, encode Avro records, register subjects or test live producer and consumer compatibility.

**Binary format check.** The downloaded Avro and Protobuf definitions both round-tripped zero, 2,599, −1 and the largest signed 64-bit integer. Both formats therefore need an application check for negative amounts. The Avro writer rejected a missing amount. The generated Protobuf reader returned zero for a missing amount, but its presence check distinguished that case from an explicitly supplied zero. These checks use local binary messages without registry framing.

**Lab observation.** A registry-aware JSON serializer wrote three records to orders.accepted. A fresh registry client decoded each value using the schema ID in its frame and checked the Kafka key against the order ID. Rolling the writer back reused the first ID. It did not remove the intervening record or its schema.

### Primary references

- [JSON Schema - Numeric types](https://json-schema.org/understanding-json-schema/reference/numeric)
- [Apache Avro specification, records and defaults](https://avro.apache.org/docs/1.12.0/specification/)
- [Protocol Buffers language guide, field numbers and presence](https://protobuf.dev/programming-guides/proto3/)
- [JSON Schema object properties and required fields](https://json-schema.org/understanding-json-schema/reference/object)
- [Confluent Schema Registry serializers and subject naming](https://docs.confluent.io/platform/current/schema-registry/fundamentals/serdes-develop/index.html) and [schema evolution](https://docs.confluent.io/platform/current/schema-registry/fundamentals/schema-evolution.html)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 086, Compatibility and rollout order](086-compatibility-and-rollout-order.md)
