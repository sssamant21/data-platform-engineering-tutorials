# 14 — Advanced Aggregations and Joins

**Status:** Documentation accepted (2026-12-15); runtime certification deferred  
**Part:** 2 — Data Modeling and Application Development  
**Goal:** Control join/unwind cardinality, reconcile line-item totals and build bounded facets and running totals.  
**Audience:** Developers, Data Engineers, DBREs and SREs  
**Time:** 75–105 minutes  
**Baseline:** MongoDB 8.0/mongosh; record exact versions.  
**Deployment:** Optional exercise: exclusive authenticated self-managed 8.0 standalone or unsharded replica set, Community or Enterprise; pipelines are read-only but setup and cleanup write data. Atlas supports these stages, but its access and service limits require separate review.

## 1. Cardinality is a correctness concern

A join can produce zero, one or many matches. Unwind can turn one document into multiple documents, or remove documents with empty arrays. Summing a parent amount after expansion can count it repeatedly.

Before each expensive stage, state what one output row represents: order, customer, line item or grouped summary.

| Stage | Potential cardinality effect | Question to answer |
|---|---|---|
| $lookup | Adds a zero/one/many-match array | Is the foreign key unique and type-compatible? |
| $unwind | Expands arrays and can omit empty/missing values | Are unmatched parents preserved? |
| $group | Collapses rows by key | Are accumulators at the correct grain? |
| $facet | Builds multiple result branches into one document | Are each branch and final output bounded? |
| $setWindowFields | Adds values over an ordered partition | Are partition and ordering semantics correct? |

allowDiskUse does not remove all stage-specific memory limits or the BSON result-document size limit.

## 2. Setup equivalent parent and child values

Use Chapter 06 connection guidance and record server and mongosh versions. Use a database-scoped readWrite role on **mongodb_enterprise_tutorial_ch14** for this optional exercise (including collection creation, inventory, inserts and drops); production reporting needs only find on the source and foreign collections. Do not grant cluster administration. Confirm exclusive ownership of the isolated deployment and no concurrent writers or DDL. Run all JavaScript in one session; stop on any error, and do not rerun setup over existing resources.

```javascript
var lab = db.getSiblingDB("mongodb_enterprise_tutorial_ch14");
var names = ["orders", "customers", "ambiguous_customers"];
if (names.some(name => lab.getCollectionNames().includes(name))) {
  throw new Error("Existing Chapter 14 resources");
}
function check(ok, message) { if (!ok) throw new Error(message); }
var hello = lab.runCommand({ hello: 1 });
check(hello.ok === 1 && hello.isWritablePrimary && hello.msg !== "isdbgrid",
  "Use an isolated writable self-managed standalone or unsharded replica set");
var owned = {};
names.forEach(name => {
  check(lab.createCollection(name).ok === 1, "Create failed: " + name);
  var info = lab.getCollectionInfos({ name: name })[0];
  check(info && info.type === "collection" && info.info.uuid, "Missing UUID");
  owned[name] = info.info.uuid.toString();
});

lab.customers.insertMany([
  { _id: "C1", name: "Demo Alpha" },
  { _id: "C2", name: "Demo Beta" }
]);
lab.orders.insertMany([
  {
    _id: "O1", customerId: "C1", createdAt: ISODate("2026-10-10T01:00:00Z"),
    amount: Decimal128("12.00"),
    items: [
      { sku: "S1", quantity: Int32(2), unitPrice: Decimal128("5.00") },
      { sku: "S2", quantity: Int32(1), unitPrice: Decimal128("2.00") }
    ]
  },
  {
    _id: "O2", customerId: "C1", createdAt: ISODate("2026-10-10T02:00:00Z"),
    amount: Decimal128("8.00"),
    items: [{ sku: "S2", quantity: Int32(4), unitPrice: Decimal128("2.00") }]
  },
  {
    _id: "O3", customerId: "C2", createdAt: ISODate("2026-10-10T03:00:00Z"),
    amount: Decimal128("0.00"), items: []
  },
  {
    _id: "O4", customerId: "C404", createdAt: ISODate("2026-10-10T04:00:00Z"),
    amount: Decimal128("3.00"),
    items: [{ sku: "S3", quantity: Int32(1), unitPrice: Decimal128("3.00") }]
  }
]);
check(lab.orders.countDocuments({}) === 4, "Expected four orders");
```

Authoritative order total: 23.00. O4 intentionally has an unresolved customer reference; O3 has an empty item array.

## 3. Join to a unique canonical key

```javascript
var joinStage = { $lookup: {
  from: "customers", localField: "customerId", foreignField: "_id", as: "customer"
} };
var joined = lab.orders.aggregate([joinStage, { $sort: { _id: 1 } }]).toArray();
check(joined.length === 4, "Lookup alone must retain four parent documents");
check(joined.slice(0, 3).every(order => order.customer.length === 1),
  "Expected three resolved customer matches");
check(joined[3].customer.length === 0, "Expected unresolved C404 reference");
```

Lookup returns an array. The customers _id index supplies a unique foreign key here. A type mismatch can also create zero matches, so inspect both key values and BSON types before declaring a missing entity.

Pipeline lookup can project only the needed customer fields:

```javascript
var projectedJoin = lab.orders.aggregate([
  { $match: { _id: "O1" } },
  { $lookup: {
    from: "customers",
    let: { requestedCustomer: "$customerId" },
    pipeline: [
      { $match: { $expr: { $eq: ["$_id", "$$requestedCustomer"] } } },
      { $project: { _id: 1, name: 1 } }
    ],
    as: "customer"
  } }
]).toArray();
check(projectedJoin[0].customer[0].name === "Demo Alpha", "Projected lookup");
```

The ordinary lookup joins within one database; missing equality keys are treated as null, so enforce non-null scalar keys and matching BSON types. For correlated $expr comparisons, eligible foreign indexes require a field-to-constant comparison (the let value must resolve to a constant for that invocation); missing/empty let values and multikey indexes prevent this optimization. Inspect explain. Sharded foreign collections are supported from 5.1; lookup targeting a sharded collection inside a transaction is supported from 8.0, not 7.0. If _id is not the shard key, global uniqueness must be enforced by the application. In multi-tenant systems authorize the tenant before querying and include tenant identity in both sides of the join; an index alone is not an authorization boundary.

## 4. Inner-like versus left-like expansion

```javascript
var inner = lab.orders.aggregate([
  joinStage, { $unwind: "$customer" }, { $sort: { _id: 1 } }
]).toArray();
var left = lab.orders.aggregate([
  joinStage,
  { $unwind: { path: "$customer", preserveNullAndEmptyArrays: true } },
  { $sort: { _id: 1 } }
]).toArray();
check(inner.length === 3, "Default unwind should omit unresolved customer");
check(left.length === 4, "Preserving empty arrays should retain unresolved parent");
check(left.some(order => order._id === "O4"), "O4 must remain in left-like output");
```

Dropping unmatched records can hide data-quality problems. Choose the intended semantics explicitly and report unresolved references separately where needed.

## 5. Failure exercise — non-unique foreign key

```javascript
lab.ambiguous_customers.insertMany([
  { _id: "X1", externalCode: "C1", name: "First copy" },
  { _id: "X2", externalCode: "C1", name: "Second copy" }
]);
var ambiguous = lab.orders.aggregate([
  { $match: { customerId: "C1" } },
  { $lookup: {
    from: "ambiguous_customers",
    localField: "customerId", foreignField: "externalCode", as: "customer"
  } },
  { $unwind: "$customer" },
  { $group: { _id: null, rows: { $sum: 1 }, total: { $sum: "$amount" } } }
]).toArray();
check(ambiguous[0].rows === 4 && ambiguous[0].total.toString() === "40.00",
  "Expected duplicate foreign matches to double the two C1 orders");
```

The correct total for the two C1 orders is 20.00. The join grain is wrong because externalCode is not unique in this fixture.

Do not arbitrarily select the first match unless that is the documented business rule. Repair/deduplicate the canonical data, establish an appropriate unique key and reconcile affected reports.

## 6. Failure exercise — sum parent amount after item unwind

```javascript
var inflated = lab.orders.aggregate([
  { $unwind: "$items" },
  { $group: { _id: null, total: { $sum: "$amount" }, rows: { $sum: 1 } } }
]).toArray();
check(inflated[0].rows === 4, "Expected four nonempty line items");
check(inflated[0].total.toString() === "35.00", "Expected duplicated O1 parent amount");
```

O1 contributes its 12.00 parent amount twice. This is a report bug, not additional revenue.

Compute at line-item grain instead:

```javascript
var lineTotals = lab.orders.aggregate([
  { $unwind: "$items" },
  { $set: { lineAmount: { $multiply: ["$items.quantity", "$items.unitPrice"] } } },
  { $group: { _id: "$items.sku", total: { $sum: "$lineAmount" },
    quantity: { $sum: "$items.quantity" } } },
  { $sort: { _id: 1 } }
]).toArray();
check(lineTotals[0]._id === "S1" && lineTotals[0].total.toString() === "10.00",
  "S1 total");
check(lineTotals[1]._id === "S2" && lineTotals[1].total.toString() === "10.00" &&
  lineTotals[1].quantity === 5, "S2 total/quantity");
check(lineTotals[2]._id === "S3" && lineTotals[2].total.toString() === "3.00",
  "S3 total");
```

For parent totals after expansion, preserve empty arrays if all parents must remain, regroup by globally unique parent identity and verify the repeated amount is invariant before selecting one value. Prefer aggregating directly from the parent collection when possible. Validate finite Decimal128 amounts, currency, integer quantities and price ranges before multiplication; taxes, discounts and rounding need explicit business rules.

## 7. Bounded facet report

```javascript
var faceted = lab.orders.aggregate([
  { $facet: {
    summary: [
      { $group: { _id: null, orderCount: { $sum: 1 }, total: { $sum: "$amount" } } },
      { $project: { _id: 0, orderCount: 1, total: 1 } }
    ],
    byCustomer: [
      { $group: { _id: "$customerId", total: { $sum: "$amount" } } },
      { $sort: { _id: 1 } }
    ],
    sample: [
      { $sort: { amount: -1, _id: 1 } }, { $limit: 2 },
      { $project: { _id: 1, amount: 1 } }
    ]
  } }
]).toArray();
check(faceted.length === 1, "Expected one facet result");
check(faceted[0].summary[0].orderCount === 4 &&
  faceted[0].summary[0].total.toString() === "23.00", "Facet reconciliation");
check(JSON.stringify(faceted[0].sample.map(order => order._id)) ===
  JSON.stringify(["O1", "O2"]), "Bounded facet sample");
printjson(faceted);
```

Each facet branch returns an array inside the final result. Unbounded branch output can exceed stage/result limits. $facet has a stage-specific 100 MB limit that allowDiskUse does not remove, and the final BSON document still has a size limit.

For production, filter the intended source early, bound branch cardinality and inspect actual index/plan behavior. A facet as the first stage performs a collection scan. Earlier indexed match/sort stages can reduce work. The final returned document is limited to 16 MiB; the facet intermediate document limit is 100 MB and cannot spill. The byCustomer branch is bounded only by this four-order fixture; in production constrain the input domain or use separately paginated summaries rather than silently truncating a complete report.

## 8. Running totals with windows

```javascript
var running = lab.orders.aggregate([
  { $match: { customerId: "C1" } },
  { $setWindowFields: {
    partitionBy: "$customerId",
    sortBy: { createdAt: 1, _id: 1 },
    output: {
      runningTotal: { $sum: "$amount", window: { documents: ["unbounded", "current"] } }
    }
  } },
  { $sort: { createdAt: 1, _id: 1 } }
]).toArray();
check(running[0]._id === "O1" && running[0].runningTotal.toString() === "12.00",
  "First running total");
check(running[1]._id === "O2" && running[1].runningTotal.toString() === "20.00",
  "Second running total");
```

The window accumulates within customerId in defined order. The final sort states the API output order explicitly; do not assume a window stage alone guarantees the final result order.

Document windows allow the compound ordering used here; range/time-range windows require a single ascending sort field, with numeric/date values respectively. This lab uses a document window with a unique tie-breaker. Filtering before the window changes the population included in running totals; for historical balances calculate over the required history before filtering the output interval.

## 9. Production diagnostics

For a representative pipeline, inspect the actual explain plan and record source matches, join fan-out, unwind output, grouped rows, examined keys/documents and any sort/spill evidence available in that release.

For example, inspect the bounded fixture with `lab.orders.explain("queryPlanner").aggregate([{ $match: { customerId: "C1" } }, joinStage], { maxTimeMS: 5000 })`. A candidate production index is `{customerId: 1, createdAt: 1, _id: 1}`; verify actual plans and write/storage overhead rather than assuming it eliminates every sort. executionStats executes work, so bound diagnostic queries appropriately. Monitor join fan-out, largest partitions, CPU, cache pressure, temporary disk usage, latency and replication lag; set concurrency and time budgets. Eligible group/sort/window stages can spill depending on allowDiskUse and server defaults, unlike facet. On sharded deployments inspect per-shard and merger work. Use an approved consistent snapshot or immutable source watermark for multi-query reconciliation; majority read concern alone does not pin multiple independent queries to one snapshot. After failover or restore, reconcile parent counts, unresolved keys and totals against the same source cutoff before publishing; retain independent backups and test recovery separately. The tiny fixture is a correctness exercise rather than a performance benchmark.

A pipeline can be syntactically valid and return a plausible total while losing unmatched parents or multiplying amounts. Reconciliation across known source invariants is essential.

## 10. Troubleshooting

| Symptom | Evidence | Action |
|---|---|---|
| Total multiplied after lookup | Foreign-key match cardinality | Establish intended uniqueness or explicit many-match semantics |
| Total multiplied after unwind | Row grain and parent amount | Sum line values or regroup parents first |
| Records disappear | Empty/missing join arrays and unwind options | Choose preserve semantics and report unresolved keys |
| Facet result too large | Branch output counts and BSON size | Bound branches; allowDiskUse is not a universal fix |
| Running totals wrong | Partition and ordering keys | Define correct partition and deterministic document order |
| Join unexpectedly empty | Key BSON types and values | Fix type mismatch or resolve missing canonical data |
| Pipeline costly | Early filters, indexes, fan-out and sort plan | Reduce cardinality and inspect actual execution |

## 11. Acceptance and cleanup

```javascript
var source = lab.orders.aggregate([
  { $group: { _id: null, count: { $sum: 1 }, total: { $sum: "$amount" } } }
]).toArray();
check(source[0].count === 4 && source[0].total.toString() === "23.00",
  "Source must remain unchanged");
print("PASS: join cardinality, unwind grain, facets and running totals");
check(lab.getName() === "mongodb_enterprise_tutorial_ch14", "Unexpected cleanup database");
var expectedIds = { orders: ["O1","O2","O3","O4"],
  customers: ["C1","C2"], ambiguous_customers: ["X1","X2"] };
names.forEach(name => {
  var info = lab.getCollectionInfos({ name: name })[0];
  check(info && info.info.uuid.toString() === owned[name], "Identity changed: " + name);
  var ids = lab.getCollection(name).find({}, { _id: 1 }).sort({ _id: 1 })
    .toArray().map(doc => doc._id);
  check(JSON.stringify(ids) === JSON.stringify(expectedIds[name]), "Fixture changed: " + name);
});
names.forEach(name => {
  check(lab.getCollection(name).drop(), "Drop failed: " + name);
});
check(!names.some(name => lab.getCollectionNames().includes(name)), "Cleanup failed");
print("PASS: Chapter 14 collections removed");
```

- [ ] Verify zero/one-match canonical lookup behavior.
- [ ] Demonstrate inner-like/left-like expansion.
- [ ] Reproduce totals inflated by non-unique joins and item unwind.
- [ ] Reconcile correct line-item and source totals.
- [ ] Verify bounded facets and ordered running totals.
- [ ] Capture source-preservation and cleanup assertions.

**Documentation acceptance (2026-12-15):** Reviewed MongoDB 8.0 lookup, facet, index and aggregation limits references; clarified sharded lookup compatibility, null keys, tenant isolation, window constraints, resource budgets and recovery reconciliation. By inspection: four parents, three resolved, inner/left counts 3/4; duplicate C1 join yields four rows and 40.00 instead of 20.00; item expansion yields four rows and 35.00 instead of 23.00; SKU totals 10/10/3; running totals 12/20. Added UUID and fixture-ID cleanup guards. Checks and drops are not atomic; exclusive ownership is required. No labs or syntax parser executed in this acceptance review; actual shell types, plans, performance and recovery remain uncertified. Record exact versions, operator, date and outputs if optionally executing.

Review questions:

1. At what grain should each monetary value be summed?
2. Why does a left-like join need an explicit unwind choice?
3. Why is selecting the first foreign match not always a repair?
4. Which limits remain even when allowDiskUse is enabled?
5. Why must window partition/order and final output order be specified separately?

## Technical references

- [$lookup — 8.0](https://www.mongodb.com/docs/v8.0/reference/operator/aggregation/lookup/)
- [$unwind — 8.0](https://www.mongodb.com/docs/v8.0/reference/operator/aggregation/unwind/)
- [$facet — 8.0](https://www.mongodb.com/docs/v8.0/reference/operator/aggregation/facet/)
- [$setWindowFields — 8.0](https://www.mongodb.com/docs/v8.0/reference/operator/aggregation/setWindowFields/)
- [Indexes — 8.0](https://www.mongodb.com/docs/v8.0/indexes/)
- [Aggregation limits — 8.0](https://www.mongodb.com/docs/v8.0/core/aggregation-pipeline-limits/)

Previous: [Chapter 13 — Aggregation Pipeline Fundamentals](13-aggregation-pipeline-fundamentals.md).  
Next: [Chapter 15 — Pagination and API Query Design](15-pagination-and-api-query-design.md).  
Return to the [master layout](MASTER-LAYOUT.md).
