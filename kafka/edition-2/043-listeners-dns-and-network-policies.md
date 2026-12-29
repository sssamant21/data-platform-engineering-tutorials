# Chapter 043 — Listeners, DNS and network policies

[Previous · 042](042-review-a-maintenance-window.md) · [Master contents](MASTER-TOC.md#part-08) · Part 08 · Networking, security and governance

**60 minutes** · Guided investigation · Paper case or optional [Bash lab helper](listener-check.sh)

## 1. Identify the failure · 5 minutes

The orders producer starts normally. It fetches metadata and writes to partition 0. Writes to partition 1 time out. A teammate has already tested the bootstrap Service from a laptop and proposes increasing the producer timeout.

**Which connection should you test next, and from where?**

By the end you should be able to trace a write to its leader, test the address returned by Kafka and explain what evidence would justify a network policy change. Review [client discovery](007-clusters-brokers-and-client-discovery.md) if the distinction between a seed address and a broker is unfamiliar.

## 2. Follow one write · 15 minutes

A **listener** is where a broker accepts connections. A **hostname** is a name the client resolves to one or more IP addresses. A **port** selects a service at that address. DNS supplies name records. A network policy can determine whether traffic between Pods is allowed.

| Setting | Owner | Question it answers |
|---|---|---|
| `bootstrap.servers` | Kafka client | Where can I make initial contact? |
| `listeners` | Broker | Which addresses and ports do I bind locally? |
| `advertised.listeners` | Broker | Which endpoints should clients learn through metadata? |
| `listener.security.protocol.map` | Broker | Which security protocol goes with each listener name? |

A broker may bind to all local interfaces with `0.0.0.0`. That wildcard is invalid as an advertised address. If explicit advertised listeners are absent, Kafka uses the listener configuration as the basis for published endpoints. In Strimzi, inspect the Kafka resource and generated addresses. The operator manages the underlying broker configuration.

Consider a synthetic internal TLS listener. The producer runs in namespace `shop`. The bootstrap Service in namespace `stream` routes this particular request to broker 10. The metadata response names the leaders and their addresses for this listener.

```mermaid
sequenceDiagram
    participant C as Orders producer
    participant S as Bootstrap Service
    participant A as Broker 10
    participant B as Broker 11
    C->>S: Request metadata
    S->>A: Forward connection
    A-->>C: P0 leader 10, P1 leader 11
    C->>A: Produce to P0
    A-->>C: Acknowledgement
    C--xB: P1 connection times out
```

The diagram simplifies the Service forwarding path. The client selects a partition, looks up its current leader and sends the produce request there. A new leader can expose an endpoint problem hours after startup. Multiple bootstrap addresses improve initial discovery but cannot repair a bad address returned for a leader.

In Kubernetes, a regular Service name typically resolves to a cluster IP. A headless Service can publish individual Pod addresses. A short name may resolve differently across namespaces. For example, `orders-bootstrap.stream.svc.cluster.local` explicitly identifies the Service, namespace and assumed cluster domain. Verify the actual domain. An internal name may be unusable from an external application even when its public bootstrap endpoint works.

## 3. Reconstruct the client’s view · 20 minutes

### A. Required paper case

At 09:00 UTC a fresh metadata response shows P0 on broker 10 and P1 on broker 11. These are the observed results from the affected Pod. All names below end in `.stream.svc.cluster.local` and use port 9093.

| Name before suffix | Name lookup | TCP | Kafka evidence |
|---|---|---|---|
| orders-bootstrap | 10.96.0.40 | Connected | Metadata returned through broker 10 |
| orders-0.orders-brokers | 10.42.1.8 | Connected | P0 acknowledged |
| orders-1.orders-brokers | 10.42.2.9 | Timed out | No protocol response |

1. Identify the first observed failure for P1. Can you infer a certificate problem?
2. The platform owner confirms the addresses match the current broker Pods. Broker 11 accepts connections from a separate approved client. Which facts about the two clients should you compare?
3. A policy audit shows both brokers accept the producer’s ingress. The producer is isolated for egress. DNS is allowed, but its only broker rule selects a Pod label present on broker 10 alone. The enforcing network plugin records a denied connection to 10.42.2.9 on TCP 9093. What change would you request?

**Worked diagnosis.** The name resolved and TCP did not connect. TLS has no successful transport to use. A timeout alone leaves routing, filtering and endpoint health open. Compare namespace, Pod labels, source address, resolver, mesh configuration and effective egress rules. Here the denial record and label mismatch identify the missing permission. Request access from the orders producer to the intended broker set on the client port. Verify the selected Pods before applying any change.

### B. Optional one-broker verification

Use only the disposable [Chapter 016 deployment](016-bootstrap-a-kraft-cluster.md) with its [internal plaintext listener](kraft-lab.yaml). This exercise tests two access paths to one broker. It cannot reproduce the two-broker failure above.

Run inside an approved disposable client Pod with Linux, Bash with TCP redirection, GNU timeout, getent, kcat and the helper file. Use a clean lab environment without inherited client credentials. A shell on the laptop or inside the broker has a different network view. If the client tools are unavailable, complete the paper case and record live verification as pending.

First inspect the bootstrap response.

```bash
bash listener-check.sh
```

The helper runs a system name lookup, opens and closes a TCP connection, then requests Kafka metadata with `kcat -L`. GNU timeout sends TERM after 5, 5 and 15 seconds respectively and allows two more seconds before KILL. With kcat 1.7.1 the explicit empty configuration file prevents automatic selection of user or environment configuration files. This plaintext helper is limited to the disposable lab. A successful system lookup may come from a local hosts file or cache. Check resolver records separately when investigating DNS.

A fresh lab with node ID 0 might return this abbreviated output.

```text
Checking sre-kafka-kafka-bootstrap.kafka-lab.svc:9092
10.96.0.40 STREAM sre-kafka-kafka-bootstrap.kafka-lab.svc
TCP connected. Inspect the metadata and originating broker below.
  broker 0 at sre-kafka-dual-0.sre-kafka-kafka-brokers.kafka-lab.svc:9092
```

Read the broker ID, hostname and port from your response. If the advertised endpoint matches this example, run the following command. For a different numeric ID, use the exact returned hostname without its port. The helper accepts the course naming pattern with an optional `.cluster.local` suffix and fixes the port at 9092. Stop and review any other naming scheme or port.

```bash
bash listener-check.sh sre-kafka-dual-0.sre-kafka-kafka-brokers.kafka-lab.svc
```

Record the timestamp, client namespace, returned broker identity and the outcome of each stage. Expect the second metadata request to reach the same lab broker. Investigate unexpected broker IDs or metadata errors even if the process exits successfully.

| Exit | Interpretation | Next check |
|---:|---|---|
| 0 | Metadata command completed | Inspect returned addresses, broker identity and topic errors |
| 2 | Unsupported input or missing tool | Check prerequisites and the actual listener |
| 3 | Name lookup failed or timed out | Check namespace, resolver access and Service records |
| 4 | TCP check failed or timed out | Check ports, endpoints, routing and policy evidence |
| 5 | Metadata command failed or timed out | Inspect client protocol, broker logs and returned errors |

Each stage opens a separate lookup or connection. A Service may select a different backend on each attempt. A metadata response alone cannot prove write permission. Use the [keyed-event exercise](017-create-a-topic-and-exchange-keyed-events.md) only with its fresh-topic prerequisites if you need application-level evidence.

## 4. Review a policy change · 10 minutes

Kubernetes NetworkPolicies require an enforcing network plugin. Standard policies are additive. For an isolated direction, combine all matching allows. Source egress and destination ingress must both permit the connection. DNS resolution may also need explicit access to the deployment’s resolver over UDP and TCP port 53. Check the actual resolver path, especially with node-local DNS.

This **review fragment** shows one destination rule under the egress section of an existing policy selecting the orders producer. The example assumes verified labels and a broker Pod port of 9093. It omits DNS and other required flows. Do not apply it as a standalone policy.

```yaml
egress:
  - to:
      - namespaceSelector:
          matchLabels:
            kubernetes.io/metadata.name: stream
        podSelector:
          matchLabels:
            app: orders-kafka
            role: broker
    ports:
      - protocol: TCP
        port: 9093
```

The two selectors share one list item. Both must match. Putting them in separate items would allow either destination set, broadening access. Verify labels on Pods, not just Services. Check the network plugin’s handling of Service address translation. For Strimzi-managed listener ingress, review `networkPolicyPeers` in the Kafka listener configuration and the generated policies. That setting cannot grant a producer permission to leave its own namespace under an isolating egress policy.

**Lab check.** In a disposable one-broker deployment, a client first reached the bootstrap Service and the advertised broker on port 9092. With DNS allowed and a nonmatching destination pool in the egress rule, the advertised name still resolved and the TCP check failed. Correcting only the pool selector restored the metadata response. The change in behavior under a controlled rule change is stronger evidence than a timeout alone. The 9093 policy fragment above describes a different network.

**Counterexample.** If broker 11 instead returns a name lookup error and there is no TCP attempt, inspect the advertised hostname, Service and endpoint records, resolver configuration and DNS reachability first. Opening the broker port cannot create a missing record.

## 5. Recover and explain the result · 10 minutes

1. **Trigger and scope.** When delivery failures concentrate on one partition, capture current leader IDs, connection errors, retries and delivery latency by client and broker. Compare with a healthy client at the same time. Keep raw metadata containing internal names in restricted records.
2. **Correction.** Have the policy owner review the smallest change to the managed source. For an incorrect advertised hostname, involve the Kafka owner and check certificate names before changing the listener. Increasing timeouts can delay failure reporting and keep more records buffered.
3. **Verify.** From the affected network, repeat bootstrap and direct checks for every advertised broker using the correct protocol. Confirm authorized synthetic writes to both partitions and downstream receipt by event ID. Check that an unrelated test client remains denied. Compare errors and latency with the pre-incident baseline.
4. **Rollback and cleanup.** If access becomes broader than approved or healthy traffic regresses, restore the reviewed prior configuration through its owner and recheck both allowed and denied paths. Escalate any remaining outage. The helper creates no cluster resources. Remove only the temporary client you created for this exercise under the lab procedure.

**Interview question.** A laptop can fetch metadata through a port-forward, but it cannot resolve the returned broker names. Why?

**Answer.** The port-forward exposes one connection. Kafka still returns the addresses associated with that listener. Test from the intended client network or use a properly configured external listener with reachable per-broker endpoints and matching certificate names.

**Takeaway.** Record the last successful stage and the first failure for each broker. This tells the next responder whether to investigate naming, transport or Kafka protocol behavior.

## Primary references and validation

Kafka 4.1.2 and Strimzi 1.0.1 course baseline. Bash syntax and simulated command outcomes were checked offline. A hosted lab (see Validation evidence below) verified DNS, TCP and metadata for bootstrap and advertised brokers. With the client excluded, DNS still resolved but TCP failed. The lab did not test application delivery.

- [kcat 1.7.1 · Configuration precedence](https://github.com/edenhill/kcat/blob/1.7.1/kcat.c)
- [Apache Kafka 4.1 · Broker listeners](https://kafka.apache.org/41/configuration/broker-configs/)
- [Apache Kafka 4.1 · Producer bootstrap configuration](https://kafka.apache.org/41/configuration/producer-configs/)
- [Kubernetes · Service and Pod DNS](https://kubernetes.io/docs/concepts/services-networking/dns-pod-service/)
- [Kubernetes · NetworkPolicy rules and selectors](https://kubernetes.io/docs/concepts/services-networking/network-policies/)
- [Strimzi 1.0.1 · Listener network policy peers](https://strimzi.io/docs/operators/1.0.1/configuring)
- [kcat · Listing broker metadata](https://github.com/edenhill/kcat)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 044, TLS trust, identity and certificate rotation](044-tls-trust-identity-and-certificate-rotation.md)
