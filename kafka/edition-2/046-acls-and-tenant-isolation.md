# Chapter 046 — ACLs and tenant isolation

[Previous · 045](045-sasl-scram-and-oauth.md) · [Master contents](MASTER-TOC.md#part-08) · Part 08 · Networking, security and governance

**60 minutes** · Access review · Paper or [Python 3.11+ lab](tenant-acls.py) · Optional read-only inspection of a secured lab

## 1. Define what isolation means · 5 minutes

Red and Blue share a Kafka cluster. Each team publishes orders and runs an audit consumer. Red’s producer can publish a synthetic order. Red’s auditor can read it. When the auditor switches to Blue’s topic, the consumer prints nothing.

**Has the team proved that Blue’s data is protected?**

An empty poll could mean an empty topic, a consumer already at the end of the log, a connection failure or an authorization rejection. Your task is to design a test that distinguishes these outcomes. Use the authenticated principals from [Chapter 045](045-sasl-scram-and-oauth.md) as the starting point.

## 2. Build a permission matrix · 15 minutes

A **tenant** is a team or customer whose resources need a defined access boundary. A Kafka **access control list (ACL)** contains rules that allow or deny operations on resources. An authorizer evaluates requests using the authenticated principal, source host, operation and resource.

Read this rule aloud. “Allow User:red-writer from any host to Write to the literal topic red.orders.” The wildcard host applies only to the host field. The principal and topic remain specific.

Assume Kafka 4.1.2 with StandardAuthorizer enabled, no permissive fallback, no other grants, and application identities outside the superuser list. Strimzi 1.0.1 calls this built-in authorization mode `simple`. Both topics already exist. Each has one partition in this exercise. The producers send ordinary nontransactional records. The readers subscribe through named consumer groups.

| Principal | Topic operation | Exact topic | Group operation | Exact group |
|---|---|---|---|---|
| User:red-writer | Write | red.orders | None | — |
| User:red-reader | Read | red.orders | Read | red.audit |
| User:blue-writer | Write | blue.orders | None | — |
| User:blue-reader | Read | blue.orders | Read | blue.audit |

This makes six allow rules. Each writer has one. Each reader has two. Topic Read permits fetching records. Group Read lets a subscribing consumer participate in its group. Protecting group names also helps prevent interference with another team’s membership and offset management. Manual partition assignment without group management can follow a different permission path. **Topic permissions are essential for data isolation.**

```mermaid
flowchart TD
    A["Red reader subscribes"] --> T{"Topic Read allowed?"}
    T -->|No| D["Topic access denied"]
    T -->|Yes| G{"Group Read allowed?"}
    G -->|No| E["Group access denied"]
    G -->|Yes| F["Eligible to fetch through group"]
    F --> H{"Unread records available?"}
    H -->|Yes| I["Check event ID"]
    H -->|No| J["Poll may be empty"]
```

The diagram describes the permissions needed for this exercise. A client can issue metadata and group requests in a different order. Kafka allows Describe implicitly with an allowed Read or Write on the same resource, subject to applicable denies. An unauthorized topic can therefore fail during metadata lookup before a fetch reaches the leader.

### Three patterns to recognize

| Pattern | Example | Scope |
|---|---|---|
| Literal | `red.orders` | One named topic |
| Prefix | `red.` | Every matching topic, including future ones such as `red.payroll` |
| Literal wildcard | `*` | Every resource of that type |

For ordinary principals under the stated configuration, a matching deny overrides a matching allow. Without an applicable allow, the request is denied. Check wildcard principals, hosts and resource patterns during review. Never infer effective access from a single literal rule.

**Boundary check.** The prefix `red` also matches `redwood.orders`. A delimiter narrows this scope, but even `red.` grants more than the exact topic required here. Choose the literal name. A Kafka topic ACL applies across its partitions. If both tenants’ records share one topic, keys and headers alone cannot enforce per-tenant read permissions.

## 3. Test one change at a time · 20 minutes

### A. Reproduce the decisions offline

Save [tenant-acls.py](tenant-acls.py) locally. Predict the results before running it.

```bash
python3 tenant-acls.py
```

Expected output from the model follows.

```text
red-writer red.orders ALLOW
red-reader red.orders red.audit topic=True group=True ALLOW
red-reader blue.orders red.audit topic=False group=True DENY
red-reader red.orders blue.audit topic=True group=False DENY
```

The first row checks the Red writer’s permission. The second establishes a working reader. The third changes only the topic. The fourth restores the topic and changes only the group. Changing both at once would leave the reason for a failure ambiguous.

Open the script and inspect `policy()`. In a **local copy only**, insert this line just before `return rules` at the same indentation.

```python
rules.append(Rule("User:red-reader", "Read", "topic", "*"))
```

Run the copy again. The third check should raise a `RuntimeError` containing `blue.orders`, `red.audit` and `(True, True)`. The extra grant makes the forbidden read possible in the model. Remove that line and rerun the original four checks.

Both checks use the same policy snapshot. The model validates all rules even after a matching deny, so moving an unsupported rule later cannot hide it. The model evaluates only the supplied Read and Write rules with exact principals and unrestricted hosts. It omits broker protocol details, implied operations, wildcard principals, superusers and authentication. It produces no records and makes no network calls.

### B. Review the managed policy

For a Strimzi-managed Red reader, the following fragment belongs under `KafkaUser.spec`. It assumes the matching identity, User Operator and broker authorization are already configured. It omits authentication and metadata. Review it on paper.

```yaml
authorization:
  type: simple
  acls:
    - resource:
        type: topic
        name: red.orders
        patternType: literal
      operations: [Read]
    - resource:
        type: group
        name: red.audit
        patternType: literal
      operations: [Read]
```

For a Red writer, the matrix calls for a separate user with Write on the exact topic and no group grant. For a nontransactional producer using idempotence, Kafka 4.1.2 can authorize InitProducerId through Write access on a topic. The Produce request still needs Write on its target. Topic creation, transactional IDs and administrative operations require separate analysis. Do not grant cluster administration to fix a producer error.

### C. Inspect effective rules in an optional secured lab

The original single-node plaintext course lab lacks the authenticated identities required here. Use a separate authorized test cluster with the six rules above. From the Kafka 4.1 distribution directory, supply the approved bootstrap address in `LAB_BOOTSTRAP` and the path to a protected reviewer configuration in `REVIEWER_CONFIG`. The reviewer needs permission to describe ACLs. Use the application identities for the delivery tests.

```bash
bin/kafka-acls.sh --bootstrap-server "${LAB_BOOTSTRAP:?set lab endpoint}" \
  --command-config "${REVIEWER_CONFIG:?set reviewer file}" \
  --list --topic blue.orders --resource-pattern-type match &&
bin/kafka-acls.sh --bootstrap-server "${LAB_BOOTSTRAP:?set lab endpoint}" \
  --command-config "${REVIEWER_CONFIG:?set reviewer file}" \
  --list --group red.audit --resource-pattern-type match
```

The `match` filter includes applicable literal, wildcard and prefixed patterns. Inspect each returned principal, host, operation and permission. Expect Blue’s writer and reader on the Blue topic, and Red’s reader on the Red group. Repeat for the other topic and group. A failed reviewer command leaves the evidence incomplete.

## 4. Collect delivery and denial evidence · 10 minutes

Use only synthetic records in an isolated, authorized test. Start with fresh test groups, earliest offset reset and no unrelated traffic. Confirm all four application principals and the actual cluster before testing. Set a bounded observation period. Stop on any unexpected access.

| Test | Action | Evidence to retain |
|---|---|---|
| Writer control | Each writer sends one unique event to its own topic. | Acknowledged topic, partition, offset and synthetic event ID |
| Writer isolation | Each writer attempts a unique synthetic event on the other topic. | Explicit topic denial under that writer. Record whether metadata or Produce failed. A metadata rejection leaves the Produce path untested. |
| Reader control | Each reader uses its own topic and group. | Matching event ID observed by each intended reader |
| Topic isolation | Red reader requests blue.orders with red.audit. | Explicit topic authorization failure for blue.orders under the Red reader identity |
| Group isolation | Red reader requests red.orders with blue.audit. | Explicit group authorization failure for blue.audit |
| Reverse direction | Repeat both reader denial cases with Blue as the requester. | Corresponding resource-specific denials under Blue’s identity |

Use fresh client processes for the denial tests. Inspect the client’s authorization exception and correlate with broker authorization evidence where available. A Java client may report `TopicAuthorizationException` or `GroupAuthorizationException`. A timeout, an unknown topic or a failed login is inconclusive. Record the UTC time, observed principal, resource, requested operation, outcome and policy revision. Exclude credentials and message bodies.

**Incident decision.** If Red receives a Blue event, stop the exercise immediately. Restrict access through the approved incident process, preserve restricted evidence and notify the security and data owners. Check shared identities, superuser membership, permissive defaults and overlapping grants. Restore the last reviewed safe policy through its owner. With Strimzi, correct the managed source and confirm reconciliation. An unmanaged CLI change can be overwritten. Review potential exposure separately from restoring isolation.

## 5. Verify recovery and explain the limits · 10 minutes

Repeat the full positive and negative matrix after policy convergence. Confirm legitimate traffic still flows and unauthorized requests fail explicitly. Track authorization errors by principal and resource alongside producer failures and consumer lag. Repeated client retries can add load without resolving an access error.

**Cleanup.** Remove the edited local copy. The worksheet creates no cluster resources. Have the lab owner retire temporary test identities and data under the agreed cleanup plan. Preserve the sanitized test record.

**Knowledge check**

1. The Red reader gets a group authorization error while requesting Blue’s topic with Blue’s group. Does that establish topic isolation?
2. Why can a literal review of blue.orders miss a dangerous grant?
3. Would these ACLs prevent one tenant from consuming all available broker bandwidth?

**Answers**

1. No. Repeat with red.audit so group access is known to work. Require a topic-specific denial.
2. A broader prefix or wildcard may apply. Review all matching patterns and the actual principal.
3. No. ACLs govern permitted actions. Capacity isolation also requires quotas, monitoring and appropriate infrastructure design.

**Deliverable.** Submit the six-rule matrix and separate columns for predicted and observed outcomes. Mark every unexecuted broker test pending.

## Primary references and validation

The Linux worksheet passed 16 write cases, 64 topic-and-group combinations and six additional wildcard, prefix and deny checks. A separate Kafka lab tested six literal grants, two allowed writes, two allowed reads and six explicit denials across both tenants. The errors alone do not identify which protocol request failed. Strimzi reconciliation and live wildcard and prefix cases remain open.

- [Strimzi 1.0.1 · KafkaUser schema](https://github.com/strimzi/strimzi-kafka-operator/blob/1.0.1/install/cluster-operator/044-Crd-kafkauser.yaml)
- [Kafka 4.1.2 · Producer ID initialization](https://github.com/apache/kafka/blob/4.1.2/core/src/main/scala/kafka/server/KafkaApis.scala)
- [Kafka 4.1 · Authorization, ACL filters and protocol operations](https://kafka.apache.org/41/security/authorization-and-acls/)
- [Kafka 4.1 · Implied ACL operations](https://kafka.apache.org/41/javadoc/org/apache/kafka/common/acl/AclOperation.html)
- [Strimzi 1.0.1 · Simple authorization and StandardAuthorizer](https://strimzi.io/docs/operators/1.0.1/deploying)
- [Strimzi 1.0.1 · KafkaUser ACL rule schema](https://strimzi.io/docs/operators/1.0.1/configuring)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 047, Privacy, retention and audit evidence](047-privacy-retention-and-audit-evidence.md)
