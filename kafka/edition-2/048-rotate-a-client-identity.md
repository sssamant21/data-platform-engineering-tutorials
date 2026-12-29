# Chapter 048 — Rotate a client identity

[Previous · 047](047-privacy-retention-and-audit-evidence.md) · [Master contents](MASTER-TOC.md#part-08) · Part 08 · Networking, security and governance

**60 minutes** · Capstone · Paper or Python 3.11+ · [Event ledger](rotation-events.csv) · [Offline reviewer](rotation-review.py)

## 1. Set the acceptance criteria · 8 minutes

The Red orders service has moved to a new Kafka identity. Twelve orders arrived. A fresh login using the previous identity failed. A teammate wants to close the change, but one old producer connection has no recorded end time.

**What evidence would let you sign off?**

Prepare two decisions. First, decide whether the order stream met its delivery targets. Then decide whether the old identity has lost access. A good submission can recommend holding the change.

This exercise models a planned rotation on a disposable Kafka 4.1.2 cluster managed by Strimzi 1.0.1. The supplied files contain synthetic observations. The exercise uses no real credentials. Leave the unauthenticated Chapter 016 deployment unchanged.

| Component | Exercise assumption |
|---|---|
| Transport | Verified TLS on a dedicated SASL_SSL listener with SCRAM-SHA-512 |
| Old principal | User:red-writer-v1, abbreviated v1 |
| New principal | User:red-writer-v2, abbreviated v2 |
| Allowed operation | Write on the exact pre-created topic red.orders |
| Forbidden operation | Write on the exact pre-created topic blue.orders |
| Observer | Separate read-only test consumer with its own Red group |
| Scope | One application, one test listener, two brokers and a complete inventory of test clients |

This is a **principal replacement**. Changing only the password for a single username would keep the same principal and make it harder to distinguish the two deployments in authorization records.

## 2. Design the change · 12 minutes

Give the application owner responsibility for routing and draining producers. The Kafka owner manages the two identities and ACLs. The observer independently records deliveries. The change lead decides when to retire v1.

1. **Baseline.** Verify the cluster identity, listener, advertised broker names and certificate trust. Record a successful fresh v1 login and its broker-observed principal. Confirm a healthy Red write and receipt. Inventory all v1 processes, connections, scheduled jobs and secret references.
2. **Prepare v2.** Create a separate managed identity through the approved User Operator workflow. Deliver its credential only to the replacement workload. Check effective permissions, including broader prefixes, wildcard grants and superuser exemptions. Verify a fresh v2 login, a Red canary write and an explicit Blue topic authorization denial. Use a separate canary ID outside the scored run.
3. **Switch ownership of new orders.** Assign each event ID to one producer. Stop assigning work to v1, wait for outstanding callbacks and reconcile uncertain acknowledgements before any retry. Hand the next event to v2. Avoid sending the same business event from both producers.
4. **Retire v1.** After confirming v2 delivery, remove v1’s effective access and retire its broker-side SCRAM credential through the managed source. Confirm reconciliation. Close old clients and account for each pre-existing connection. Check for stale jobs capable of reconnecting.
5. **Verify independently.** Check fresh logins, established sessions, delivery and tenant boundaries. Remove remaining temporary credential references after the isolated negative test. Keep only sanitized evidence.

Use [listener checks](043-listeners-dns-and-network-policies.md), [TLS identity](044-tls-trust-identity-and-certificate-rotation.md), [SCRAM ownership](045-sasl-scram-and-oauth.md) and [ACL matching](046-acls-and-tenant-isolation.md) to explain each step.

### Why test old connections?

A new SCRAM login uses current credential information. An established connection has already authenticated. Removing a credential alone cannot establish that every old session ended. Kafka’s `connections.max.reauth.ms` defaults to zero. A positive setting can impose a session lifetime for supported clients. Check the effective listener and mechanism configuration before relying on it. A configured timeout alone is insufficient evidence of closure.

In this lab the team requires confirmed session closure even after ACL removal. This stricter exercise criterion makes the final inventory easy to audit.

## 3. Score the order stream · 15 minutes

The test harness schedules E01 through E12 at ten-second intervals from second 0 through second 110. It uses one elapsed-time clock. Use unsigned whole seconds written with ASCII digits for all three time columns. The ledger joins producer callbacks with independent receipts by event ID and preserves duplicates. The writer label comes from the test harness’s verified client mapping. A normal Kafka record does not automatically expose the authenticated producer principal to a consumer.

| Measure | Exercise target |
|---|---|
| IDs | All 12 scheduled IDs observed exactly once, with no unexpected IDs |
| Handoff | E01 and E02 from v1, E03 through E12 from v2 |
| Producer acknowledgement | Within 2 seconds of each scheduled send |
| Observer receipt | Within 5 seconds of each scheduled send |
| Largest gap between consecutive receipts | At most 13 seconds |

**Paper task.** Open the [ledger](rotation-events.csv). Calculate the time between the final v1 receipt and first v2 receipt. Find the largest receipt gap anywhere in the run. Explain why a count of 12 alone cannot establish continuity.

**Python task.** Save both companion files in the same directory and run the following command.

```bash
python3 rotation-review.py
```

The first line scores the ledger. The remaining lines evaluate the two fixed sets of session observations in Section 4.

```text
12 unique scheduled events | largest receipt gap: 13 s
A HOLD
B scenario checks met
```

**Worked calculation.** E02 arrives at second 13 and E03 at second 23. The handoff gap is 10 seconds. E07 arrives at 62 and E08 at 75, giving the largest gap of 13 seconds. E08 also reaches both latency limits with a send at 70, acknowledgement at 72 and receipt at 75. All three limits are inclusive.

**Fault exercise.** In a disposable copy, change E07’s receipt from 62 to 60. This improves that event’s latency, yet the next gap becomes 15 seconds. Expect a hold and exit status 1. Restore the original ledger. Then replace E08’s ID with E07. The row count stays at 12, but the duplicate hides a missing order. Restore the ledger again.

Passing this finite sample establishes only the stated delivery results. It cannot establish exactly-once processing in a downstream database or rule out disruption between probes.

## 4. Evaluate retirement · 10 minutes

The cutover starts at second 20. At second 40, the platform owner reports that the v1 credential and application grants have been retired. The following evidence comes from the isolated exercise after the ledger finishes. The team repeats the fresh checks at both reviews.

| Evidence | Review A at second 120 | Review B at second 150 |
|---|---|---|
| Fresh v1 login against both brokers using the previously verified credential | Explicit SCRAM authentication failure | Same |
| Fresh v2 login on the same endpoints | Authenticated as User:red-writer-v2 | Same |
| v2 writes to Red and Blue using separate test IDs | Red acknowledged and received, Blue explicitly denied | Same |
| Managed configuration and effective rules | Old credential absent, no effective old grants | Same |
| Previously established v1 connections | Session S7 lacks a closure record | S7 closed at second 44, confirmed by delayed broker evidence. All inventoried v1 connections accounted for |

**Decide before reading the answer.** Would a timeout from v1 be equivalent to an authentication failure? Would a topic authorization denial prove that the credential was retired?

**Answer.** Hold at A. The last session is unresolved. At B, the late evidence completes the inventory. The controlled scenario meets the stated requirements. A timeout leaves connectivity and authentication unresolved. A topic denial can occur after a successful login, so it cannot establish credential retirement.

For a live exercise, correlate the authorized test harness, principal, listener, broker, client instance and connection lifetime. Use each lab broker endpoint directly for the login controls. Check that a failed test used the intended old credential version and reached the expected listener. Close any controlled test sessions. If visibility is incomplete, keep the item open.

The Python function `review()` evaluates five supplied labels for old login, old session, new login, Red delivery and Blue denial. Set the Red label to `acknowledged-and-received` only when a fresh v2 write after retirement has both a successful acknowledgement and a matching consumer receipt. A login or acknowledgement alone leaves the decision on hold. Inspect the underlying evidence, ACLs and credential inventory separately. The program exits 0 when the ledger passes and both scenarios are displayed, including the expected hold. It is a teaching tool and cannot approve a change.

## 5. Handle failure and write the handoff · 10 minutes

| Trigger | Decision and response |
|---|---|
| v2 fails before v1 retirement | Pause the switch. If v1 is still approved, healthy and uncompromised, return new work to it after reconciling outstanding IDs. |
| An acknowledgement is missing | Stop automatic replay of that business event. Compare producer outcome, observer records and downstream state before retrying. |
| v1 still authenticates after retirement | Keep the change open. Review the target cluster, reconciliation status, active credential sources and other routes with the Kafka owner. |
| v2 can write to Blue | Stop the exercise, contain the unintended access and follow the security incident process. Preserve restricted evidence. |
| v2 fails after retirement | Recover the approved v2 deployment or issue a separately approved replacement. Avoid silently reactivating the retired identity. |

If compromise is suspected, use incident containment procedures instead of the scheduled overlap plan. Track authentication errors, retries, delivery latency and backlog while recovering.

**Example handoff at review A**

> All 12 scheduled orders arrived once in the test consumer. The longest receipt gap was 13 seconds. Fresh v1 logins failed on both lab brokers and v2 remained restricted to Red. The Kafka owner is checking the closure of session S7. Keep retirement open until that evidence is available.

Following [Chapter 047](047-privacy-retention-and-audit-evidence.md), record times, change ID, environment, policy revision, observed principals, test IDs, outcomes and restricted evidence references. Exclude passwords, connection strings containing credentials and payloads. Remove disposable local copies. In a secured lab, have the owner retire temporary identities and test resources under the cleanup plan.

## 6. Score the capstone · 5 minutes

Award one point per demonstrated item in each row.

| Area | First point | Second point |
|---|---|---|
| Explanation | Distinguishes password change from principal replacement | Explains why old sessions matter |
| Analysis | Calculates the 10-second handoff and 13-second maximum | Detects the duplicate and missing ID |
| Evidence | Pairs fresh v1 failures with successful v2 controls | Accounts for existing sessions and effective permissions |
| Failure handling | Defines recovery before retirement | Contains unexpected access after retirement |
| Communication | Names an owner and unresolved question at A | States the scope and limits of B |

Pass with **8/10 and no unresolved unsafe action**. Rework any plan that accepts a timeout as revocation, overlooks cross-tenant access or restores a compromised credential.

## Primary references and validation

The worksheet uses simulated observations. Linux tests covered 89 invalid ledger tests, two valid row orders and 243 combinations of session and access outcomes. A separate accelerated Kafka lab read back E01–E12 and checked fresh v1 login failures at two brokers. After retiring v1, a fresh v2 producer received an acknowledgement for the Red test record. An independent Red reader matched its topic, partition 0, offset 14 and synthetic value. The next position was 15. A fresh v2 write to Blue was denied. Keep retirement on hold until all old sessions are accounted for. This accelerated lab does not establish real-time continuity or Strimzi reconciliation.

- [Kafka 4.1 · SCRAM credentials and new connections](https://kafka.apache.org/41/security/authentication-using-sasl/)
- [Kafka 4.1 · Session lifetime and reauthentication](https://kafka.apache.org/41/configuration/broker-configs/)
- [Kafka 4.1 · Listing matching ACLs](https://kafka.apache.org/41/security/authorization-and-acls/)
- [Strimzi 1.0.1 · User Operator and managed identities](https://strimzi.io/docs/operators/1.0.1/deploying)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 049, Workload profiles and benchmark design](049-workload-profiles-and-benchmark-design.md)
