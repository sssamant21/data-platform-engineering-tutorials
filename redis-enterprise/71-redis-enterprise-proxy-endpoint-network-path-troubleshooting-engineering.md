# Chapter 71 — Redis Enterprise Proxy, Endpoint & Network Path Troubleshooting Engineering

[← Previous · 70](70-redis-enterprise-command-complexity-slowlog-latency-forensics.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 72 →](72-redis-enterprise-shard-rebalancing-resharding-placement-operations.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 12 — Advanced Operations, FinOps & Resilience\
**Level:** Advanced → Network Path, Endpoint & Connectivity Incident
Engineering\
**Audience:** SREs, DBREs, Redis Administrators, Platform Engineers,
Kubernetes Administrators, Network Engineers, Application Engineers\
**Lab type:** Endpoint architecture, DNS, TCP, TLS, Redis Enterprise
proxy, Kubernetes Services/EndpointSlices, load balancers,
NetworkPolicy, firewalls, NAT/conntrack, MTU, packet loss, resets,
topology latency, fault injection, troubleshooting, runbooks, and
production acceptance

---

# 1. Objective

[Chapter 70](70-redis-enterprise-command-complexity-slowlog-latency-forensics.md) covers command execution.
This chapter starts with a timeout from one application while others
still reach Redis. Determine whether the failure occurs during name
resolution, connection setup, authentication or a command on an existing
socket. Compare the failing path with a healthy control before intervening.

By the end of this chapter, you should be able to:

-   map the complete Redis Enterprise network path.
-   distinguish DNS, TCP, TLS, endpoint, proxy, and shard failures.
-   troubleshoot Kubernetes Services and EndpointSlices.
-   analyze load balancer behavior.
-   troubleshoot NetworkPolicy and firewalls.
-   reason about NAT and connection tracking.
-   diagnose connection resets.
-   identify packet loss and retransmission.
-   investigate MTU problems.
-   separate network latency from Redis execution latency.
-   analyze cross-zone and cross-region paths.
-   perform safe packet-level diagnostics where approved.
-   execute controlled network failure tests.
-   use production runbooks and acceptance gates.

---

# 2. Core Production Principle

Troubleshoot connectivity layer by layer.

Do not jump directly from:

``` text
application timeout
```

to:

``` text
Redis is down
```

---

# Part 1 — Build the Path

## 3. Request Flow

Distinguish name resolution, routing configuration and the connection
that actually carries commands. The client resolves a name when needed,
chooses an address and opens a socket. The socket may reach a Redis
proxy through a virtual Service address or external load balancer.
The proxy routes database requests to shards. DNS and EndpointSlices
inform routing decisions. They are not forwarding hops for every command.

---

# Part 2 — Path Inventory

## 4. Record

``` text
client location
client subnet
DNS name
resolved IP
port
TLS
load balancer
service
endpoint
proxy
Redis database
region
zone
```

---

# Part 3 — Known-Good Baseline

## 5. Before Incidents

Use comparable client locations, payloads and connection lifetimes. Separate a cold connection that performs DNS, TCP and TLS setup from a pooled command on an established socket. A Redis PING includes protocol processing and queueing. It cannot isolate network RTT.

Capture healthy:

``` text
DNS resolution time
TCP connect time
TLS handshake time
PING/command RTT
connection count
network RTT
packet loss
Redis P99
```

Without a baseline, "slow" is difficult to quantify.

---

# Part 4 — Client Location

## 6. First Question

Where is the client?

``` text
same pod network?
same Kubernetes cluster?
same VPC/VNet?
same zone?
same region?
on-prem?
internet/private link?
```

Topology changes expectations.

---

# Part 5 — Endpoint

## 7. Application Contract

Record the database hostname and port supplied by the platform. Distinguish the database listener from the management API. For clients using the OSS Cluster API, also verify that the advertised endpoints are routable and trusted by that client.

Applications should use the supported Redis Enterprise endpoint.

Do not hard-code:

``` text
pod IP
node IP
shard IP
```

unless explicitly required by supported architecture.

---

# Part 6 — DNS

## 8. Resolve

Use a Bash session in an approved diagnostic workload matching the
affected client’s network, resolver and policy selectors. Set REDIS_HOST
to the approved DNS name and REDIS_PORT to the assigned database port.
Use only the designated lab endpoint. The shell examples assume GNU
timeout and the tools named below. Stop at an unexpected result.

```bash
: "${REDIS_HOST:?database DNS name}" "${REDIS_PORT:?database port}"
timeout 5s getent ahosts "$REDIS_HOST"
```

Compare with application resolver logs. A lookup can return more than
one address or repeat an address for different socket types.

---

# Part 7 — nslookup / dig

## 9. Diagnostics

Where available, query both families using the configured resolver.

```bash
timeout 5s dig +time=2 +tries=1 "$REDIS_HOST" A
timeout 5s dig +time=2 +tries=1 "$REDIS_HOST" AAAA
```

Inspect response status and answer records. Successful command exit
alone does not prove an address was returned. A direct DNS query can
differ from the application's resolver, search path and local hosts file.

---

# Part 8 — DNS Failure Modes

## 10. Common

``` text
NXDOMAIN
SERVFAIL
timeout
stale record
wrong record
resolver unavailable
search-domain mistake
```

---

# Part 9 — DNS Caching

## 11. Client Behavior

Compare the address selected by the running client with fresh resolution from the same network namespace. A pooled connection can continue using an earlier address after the DNS TTL expires. Check both address families if the client supports IPv6.

Applications/libraries may cache DNS differently.

A DNS record can be correct while a long-running process continues using
an old address.

Understand:

``` text
DNS TTL
OS resolver
runtime DNS cache
client behavior
```

---

# Part 10 — Kubernetes DNS

## 12. Check

Use an authorized Kubernetes read-only context. Set KCTX, CLIENT_NS,
SVC_NS and BACKEND_NS from deployment inventory. In a multi-namespace
deployment the database Service and Redis pods can be in different
namespaces. Repeat setup in the correct administrative shell. Keep
events, addresses and pod descriptions private.

```bash
: "${KCTX:?approved context}" "${CLIENT_NS:?client namespace}"
: "${SVC_NS:?service namespace}" "${BACKEND_NS:?Redis pod namespace}"
k() { kubectl --context="${KCTX:?}" --request-timeout=15s "$@"; }
k get pods -n "${DNS_NS:?DNS component namespace}" -o wide
```

Verify the API server and context before use. If DNS is provider-managed
or restricted, use authorized provider health and query telemetry.

---

# Part 11 — TCP Reachability

## 13. Test

Test one known listener from the section 8 client environment. This
example uses OpenBSD-style netcat options.

```bash
timeout 5s nc -vz -w 3 "${REDIS_HOST:?}" "${REDIS_PORT:?}"
```

A successful connection confirms a TCP listener on the selected path.
A load balancer can accept the connection even if its backends fail.
Test TLS and the Redis protocol separately.

---

# Part 12 — TCP Failure Types

## 14. Interpret

``` text
timeout
```

often suggests dropped/unreachable path.

``` text
connection refused
```

often suggests reachable host/path but no listener/rejection.

``` text
connection reset
```

means an established or establishing connection was actively terminated
somewhere in the path.

Investigate evidence before assigning cause.

---

# Part 13 — SYN Path

## 15. Concept

TCP connection:

``` text
SYN
SYN-ACK
ACK
```

If SYN receives no response:

``` text
routing
firewall
security group
NetworkPolicy
LB
endpoint
```

may be involved.

---

# Part 14 — TCP Connect Time

## 16. Measure Separately

Use monotonic durations for each attempt. A hostname-based connection test may include DNS time. Record the selected address family, connection reuse and failed stage. Do not subtract independent p99 values to infer missing time.

Instrument:

``` text
DNS time
connect time
TLS time
command time
```

This is far more useful than one combined "Redis latency" number.

---

# Part 15 — TLS

## 17. Handshake

For TLS-enabled Redis, validate:

``` text
certificate trust
hostname
expiry
protocol/cipher compatibility
client certificate if required
```

---

# Part 16 — OpenSSL Diagnostic

## 18. Approved Example

For a DNS-based TLS endpoint, set CA_FILE to the approved PEM trust
bundle. Use a client supporting these OpenSSL options.

```bash
timeout 10s openssl s_client -brief \
  -connect "${REDIS_HOST:?}:${REDIS_PORT:?}" \
  -servername "$REDIS_HOST" -verify_hostname "$REDIS_HOST" \
  -CAfile "${CA_FILE:?approved CA bundle}" -verify_return_error </dev/null
```

SNI selects the server name. The hostname check verifies the certificate
identity and the error option stops on verification failure. Require a
successful handshake and verification result. A timeout is inconclusive.
For mutual TLS use the approved client certificate and protected key
through the application’s credential workflow. The server-only example
cannot validate that client identity.

---

# Part 17 — TLS Failure Modes

## 19. Examples

``` text
unknown CA
expired certificate
hostname mismatch
unsupported protocol
client certificate rejected
trust bundle missing
```

---

# Part 18 — Certificate Rotation

## 20. Incident Pattern

Compare a new connection and a reused connection from each client version. Verify the certificate served at the actual TLS termination point. If a load balancer re-encrypts upstream, validate that second trust relationship independently.

After certificate rotation:

``` text
some clients work
some clients fail
```

Possible cause:

``` text
stale trust store
old long-running application instance
partial rollout
```

---

# Part 19 — Redis Authentication vs Network

## 21. Separate

A Redis error establishes that a Redis-speaking endpoint answered this attempt. Confirm it is the intended database. `NOAUTH` indicates authentication is required, `WRONGPASS` points to rejected credentials or identity, and `NOPERM` means the requested operation was denied. Do not widen ACLs to make a diagnostic pass.

---

# Part 20 — Redis PING

## 22. Test

Use a fresh connection through the approved application client with
verified TLS, scoped credentials and mutual TLS where required. In an
already authenticated Redis command session issue the following command.

```text
PING
```

Expect `PONG` when permitted. This checks the protocol path. Also
verify a permitted read of a known synthetic marker in the intended
database. Keep passwords out of arguments, URLs, logs and command history.
Never fall back to plaintext after a failed handshake.

---

# Part 21 — Layered Test

## 23. Sequence

``` text
1. DNS
2. TCP
3. TLS
4. Redis authentication
5. PING
6. representative application command
```

This isolates failure layers.

---

# Part 22 — Redis Enterprise Proxy

## 24. Role

Redis Software runs a proxy process on each node. Database binding
determines which proxies accept traffic for a given database.

| Policy | Eligible nodes | Diagnostic question |
| --- | --- | --- |
| Single | One bound proxy | Is demand concentrated on one node? |
| All primary shards | Nodes hosting a primary shard of this database | Did shard movement change eligible endpoints? |
| All nodes | Every cluster node | Do clients distribute connections as intended? |

Inspect the effective policy, advertised endpoints and observed connection
distribution. Do not infer a policy from node count or change proxy
placement as a diagnostic shortcut.

Before converting a node to [quorum-only service](https://redis.io/docs/latest/operate/rs/clusters/quorum-node/), check **every database** for the all-nodes proxy policy. A single database using that policy binds an endpoint on every node and blocks conversion even if the candidate hosts no shards. Verify both shard and endpoint inventory before planning a change.

---

# Part 23 — Proxy Saturation

## 25. Symptoms

For Redis Software Prometheus v2, inspect the deployed endpoint series and labels. `endpoint_client_connections` counts connection establishment events. It is not a gauge of open connections. Compare its rate with rates of `endpoint_client_establishment_failures`, `endpoint_client_disconnections` and `endpoint_proxy_disconnections` over the same interval. Account for counter resets and missing series.

Possible:

``` text
connect latency
command latency
timeouts
connection resets
```

while shard CPU may appear healthy.

---

# Part 24 — Proxy vs Shard

## 26. Compare

``` text
proxy CPU high, shard CPU low
```

suggests a different bottleneck than:

``` text
proxy healthy, one shard CPU high
```

---

# Part 25 — Proxy Placement

## 27. Topology

Understand where proxies run relative to:

``` text
client
nodes
zones
shards
```

Placement can affect network path and failure domains.

---

# Part 26 — Kubernetes Service

## 28. Inspect

Run after section 12 setup. Set SVC to the database Service confirmed
in the application configuration.

```bash
k get service "${SVC:?database Service}" -n "${SVC_NS:?}" -o wide
k describe service "$SVC" -n "$SVC_NS"
```

Redis documents ClusterIP and headless Services as the default database
pair. Verify actual configuration. ClusterIP provides a virtual address,
while a headless Service can expose backend addresses through DNS.

---

# Part 27 — EndpointSlices

## 29. Inspect

```bash
k get endpointslices.discovery.k8s.io -n "${SVC_NS:?}" \
  -l "kubernetes.io/service-name=${SVC:?}" \
  -o 'custom-columns=SLICE:.metadata.name,FAMILY:.addressType,PORT:.ports[*].port,ADDRESS:.endpoints[*].addresses[*],READY:.endpoints[*].conditions.ready,TERM:.endpoints[*].conditions.terminating'
```

Inspect all slices and address families. Flattened columns can omit
optional fields. Review individual endpoints and their serving, ready
and terminating conditions before drawing conclusions. Check
`publishNotReadyAddresses`, which can force ready to true.

---

# Part 28 — Empty Endpoints

## 30. Causes

Distinguish no slice, a slice without addresses and addresses with no usable backends. For a selector-based Service verify namespace, labels and pod readiness. For a selectorless Service identify who maintains its endpoints. An ExternalName Service uses DNS indirection and normally has no slices.

---

# Part 29 — Pod Readiness

## 31. Inspect

```bash
k get pods -n "${BACKEND_NS:?}" -o wide
k describe pod "${BACKEND_POD:?Redis backend pod}" -n "$BACKEND_NS"
```

Match the expected backend to the actual address and target reference.
Compare readiness transitions and restarts with connection errors.

---

# Part 30 — Service Port Mapping

## 32. Verify

For a selector-based Service, match the client-facing port to the Service port and its targetPort to the resolved backend port on the matching slice. A named targetPort may resolve differently across pod revisions. Verify the actual listener and protocol.

Check:

``` text
service port
target port
protocol
```

A wrong target port can produce endpoint failures even when pods are
healthy.

---

# Part 31 — Load Balancer

## 33. Inspect

For cloud/external LB:

``` text
frontend
listener
backend pool
health checks
security rules
idle timeout
```

Use provider-specific tools.

---

# Part 32 — Health Check

## 34. Important

A backend can serve Redis but fail the load balancer's health-check
configuration, or vice versa.

Validate:

``` text
health-check port
protocol
source ranges
backend readiness
```

---

# Part 33 — Idle Timeout

## 35. Long-Lived Connections

A load balancer/firewall/NAT may terminate idle TCP connections.

Applications then see:

``` text
reset
broken pipe
unexpected EOF
```

---

# Part 34 — Keepalive

## 36. Strategy

Confirm which devices count TCP keepalive probes as activity. Some idle policies require application traffic. Test one controlled idle connection beyond the expected timeout and compare with an active control before revising pool lifetimes.

Use supported client/TCP keepalive behavior appropriate to the
infrastructure.

Coordinate:

``` text
client keepalive
LB idle timeout
firewall idle timeout
NAT timeout
```

---

# Part 35 — NetworkPolicy

## 37. Inspect

```bash
k get networkpolicies.networking.k8s.io -n "${CLIENT_NS:?}"
k get networkpolicies.networking.k8s.io -n "${BACKEND_NS:?}"
```

Review the rules and selectors of relevant policies. Listing names alone
cannot establish effective connectivity.

---

# Part 36 — Default Deny

## 38. Common

Standard Kubernetes policies combine allowed flows additively. When isolated in both directions, the client must be allowed to send and the destination must be allowed to receive. Verify CNI enforcement and all matching policies. Adding an empty policy cannot cancel an existing matching allow rule.

A default-deny policy requires explicit allow rules.

Check both:

``` text
egress from client
ingress to Redis
```

where policy model requires them.

---

# Part 37 — DNS and NetworkPolicy

## 39. Hidden Failure

Identify the resolver actually used, including node-local DNS caches. Verify the required UDP and TCP DNS flows. Cache hits can mask egress failures until a fresh lookup is needed.

A strict egress policy may allow Redis traffic but block DNS.

Then application reports endpoint resolution failure.

Allow required DNS traffic according to platform policy.

---

# Part 38 — Policy Selector

## 40. Labels

```bash
k get pod "${CLIENT_POD:?client pod}" -n "${CLIENT_NS:?}" --show-labels
k get pod "${BACKEND_POD:?}" -n "${BACKEND_NS:?}" --show-labels
```

Compare pod and namespace labels with policy selectors. A namespace
selector and pod selector in the same peer entry must both match.
Separate peer entries provide alternatives.

---

# Part 39 — Firewall / Security Group

## 41. Cloud Path

Check:

``` text
source
destination
port
direction
stateful behavior
route
```

Use the cloud platform's approved diagnostics.

---

# Part 40 — Route Tables

## 42. Reachability

Correct firewall rules are insufficient if routing is wrong.

Validate routes between:

``` text
client subnet
Redis subnet
peering/transit
regional network
```

---

# Part 41 — Asymmetric Routing

## 43. Risk

Forward and return traffic may follow different paths.

Stateful devices can drop unexpected return traffic.

Investigate during intermittent connectivity.

---

# Part 42 — NAT

## 44. Role

NAT can introduce:

``` text
port translation
state tracking
idle timeout
capacity limits
```

---

# Part 43 — SNAT Port Exhaustion

## 45. Symptom

Compare source translation failures and provider allocation metrics with client connect errors for the same destination. If traffic stays on a private path without source translation, prioritize local socket, route and endpoint evidence instead.

Large connection churn through limited SNAT resources can cause:

``` text
intermittent connect timeout
connect failures
```

Connection pooling can reduce churn.

---

# Part 44 — Ephemeral Ports

## 46. Client Side

High outbound connection churn can exhaust local ephemeral ports.

Inspect OS/network metrics appropriate to the client platform.

---

# Part 45 — TIME_WAIT

## 47. Signal

TIME_WAIT is a normal TCP state, usually seen at the active closer. Compare its trend with connection creation, pool recycling, port allocation errors and source addresses. A large count alone cannot prove exhaustion or a missing pool.

---

# Part 46 — conntrack

## 48. Kubernetes / Linux

On Linux nodes using Netfilter connection tracking, compare `nf_conntrack_count` with `nf_conntrack_max` and inspect drop or insertion failure counters for the same time window. Confirm the actual data plane uses this table. Occupancy alone cannot establish packet loss.

Connection tracking tables can become constrained on busy nodes/NAT
paths.

Symptoms can include:

``` text
intermittent packet drops
new connection failures
```

Use platform-approved node diagnostics.

---

# Part 47 — Connection Storm

## 49. Causes

``` text
application restart
autoscaling
Redis failover
DNS change
credential rotation
network recovery
```

Thousands of clients may reconnect simultaneously.

---

# Part 48 — Reconnect Jitter

## 50. Protection

Respect the remaining request deadline. A read timeout after sending a write leaves the outcome unknown. Retry only when safe to repeat or protected by a tested deduplication mechanism.

Clients should use:

``` text
bounded retries
exponential backoff
jitter
```

to reduce synchronized reconnect storms.

---

# Part 49 — Connection Reset

## 51. Possible Sources

``` text
client
server/proxy
load balancer
firewall
NAT
network appliance
```

Do not assume Redis initiated it.

---

# Part 50 — Reset Investigation

## 52. Correlate

Collect:

``` text
timestamp
client IP
endpoint
connection age
LB logs
Redis/proxy logs
packet evidence if approved
```

---

# Part 51 — Packet Loss

## 53. Effect

Packet loss can cause:

``` text
retransmission
higher P99
timeouts
```

even when Redis execution remains fast.

---

# Part 52 — TCP Retransmission

## 54. Signal

Compare retransmissions relative to traffic volume on the affected path and a healthy control. Loss, reordering and delayed acknowledgments can produce similar evidence. A client-side observation alone cannot identify the failing hop.

Use OS/network observability to track retransmissions.

Correlate the rate with latency and the affected source.

---

# Part 53 — ping Caveat

## 55. ICMP

ICMP may be blocked or deprioritized.

A failed `ping` does not prove TCP Redis traffic is unavailable.

Use protocol-relevant tests.

---

# Part 54 — traceroute Caveat

## 56. Path

Traceroute can help understand path, but cloud networks may
hide/deprioritize hops.

Treat it as supporting evidence.

---

# Part 55 — MTU

## 57. Concept

An interface MTU limits the size of an IP packet it can carry without fragmentation. The path MTU reflects the smallest applicable hop limit. TCP segments application data to fit the path. A large response spans multiple segments even on a healthy network.

---

# Part 56 — MTU Symptoms

## 58. Examples

``` text
small commands work
large responses fail/hang
TLS handshake behaves strangely
cross-network path intermittent
```

---

# Part 57 — Overlay Networks

## 59. Kubernetes

CNI overlays can add encapsulation overhead.

Effective MTU may need to account for:

``` text
VXLAN
Geneve
other encapsulation
```

depending on platform.

---

# Part 58 — Path MTU Discovery

## 60. Diagnose

A tunnel can reduce the path MTU even when both endpoints show identical interface settings. For IPv6, check whether ICMPv6 Packet Too Big feedback reaches the sender. Compare directional traces and transport counters before attributing a failure to MTU.

Use platform-approved network diagnostics.

Do not change MTU on production nodes ad hoc.

---

# Part 59 — Large Response Test

## 61. Useful

A larger Redis reply normally spans multiple TCP segments. Payload size alone cannot identify the path MTU. Compare time to first byte with transfer and decode duration, client receive windows and retransmissions.

If:

``` text
PING works
small GET works
large GET fails
```

investigate:

``` text
MTU
LB/network appliance
timeouts
client buffers
```

alongside Redis evidence.

---

# Part 60 — Bandwidth Saturation

## 62. Network Limit

High Redis throughput can saturate:

``` text
pod/node NIC
LB
cross-zone link
client NIC
```

CPU may remain healthy.

---

# Part 61 — Bytes, Not Only Ops

## 63. Example

At 100,000 replies per second, 100 bytes each produces 10 MB/s or 80 Mb/s. At 100,000 bytes each, the same rate produces 10 GB/s or 80 Gb/s. These decimal payload rates exclude requests, framing, encryption and retransmissions. Compare each direction with the relevant interface and load-balancer limits.

---

# Part 62 — Cross-Zone Traffic

## 64. Consider

Cross-zone traffic can add:

``` text
latency
cost
dependency on zone connectivity
```

Architecture should be deliberate.

---

# Part 63 — Cross-Region Traffic

## 65. Physics

Regional distance adds latency.

No Redis tuning can eliminate physical network RTT.

Use local endpoints/Active-Active architecture where business
requirements justify it.

---

# Part 64 — Topology Awareness

## 66. Record

``` text
client zone
endpoint zone
proxy zone
Redis node zone
```

when investigating latency skew.

---

# Part 65 — One-Zone Problem

## 67. Pattern

If only clients in one zone are slow:

``` text
zone network
node
CNI
route
LB path
```

becomes more likely than global Redis failure.

---

# Part 66 — One-Node Problem

## 68. Pattern

If only pods on one Kubernetes node fail Redis connections:

investigate:

``` text
node CNI
conntrack
route
DNS
host firewall
NIC
```

---

# Part 67 — One-Application Problem

## 69. Pattern

If other applications use the same Redis endpoint successfully:

investigate:

``` text
client config
DNS cache
TLS trust
credentials
pool
NetworkPolicy
source subnet
```

---

# Part 68 — All-Application Problem

## 70. Pattern

If every client fails simultaneously:

focus on shared dependencies:

``` text
endpoint
LB
proxy
Redis cluster
DNS
network control plane
```

---

# Part 69 — Intermittent Failure

## 71. Hardest Class

Collect time-series evidence.

Look for correlation with:

``` text
autoscaling
connection churn
LB backend changes
node pressure
failover
NAT/conntrack
packet loss
```

---

# Part 70 — Connection Establishment Metrics

## 72. Application

Track separately:

``` text
DNS latency
connect latency
TLS latency
command latency
```

---

# Part 71 — Existing vs New Connections

## 73. Diagnostic

Use the same host, identity and network path for both samples. Verify the new socket’s DNS selection and certificate chain. A cached connection can outlive a broken DNS record, newly invalid credential or changed trust bundle.

If:

``` text
existing connections work
new connections fail
```

investigate:

``` text
DNS
LB
NAT
conntrack
listener capacity
TLS
```

---

# Part 72 — New Works, Existing Fails

## 74. Diagnostic

If new connections work but old ones reset:

investigate:

``` text
idle timeout
connection lifetime
LB/network state
failover behavior
```

---

# Part 73 — Application Timeouts

## 75. Distinguish

``` text
connect timeout
socket/read timeout
command timeout
pool-acquire timeout
```

They indicate different stages.

---

# Part 74 — Timeout Budget

## 76. Design

For a 500 ms example deadline, reserve 300 ms for application work and 200 ms for Redis. Within that 200 ms, allow 20 ms total pool wait, 50 ms for setup, two 50 ms attempts and up to 30 ms backoff. These are illustrative upper bounds. Deduct actual elapsed time at each step, including any reconnect. Skip a retry when the remaining deadline or operation semantics make it unsafe.

---

# Part 75 — Redis Failover

## 77. Client Experience

During failover, clients may see transient:

``` text
disconnect
reset
timeout
reconnect
```

Client behavior must be qualified.

---

# Part 76 — Reconnect After Failover

## 78. Validate

Measure:

``` text
disconnect duration
reconnect duration
error count
P99
```

Do not test only whether Redis eventually becomes healthy.

---

# Part 77 — DNS During Failover

## 79. Architecture Specific

Some endpoint designs may not require DNS changes; others may.

Understand exact Redis Enterprise deployment architecture rather than
assuming.

---

# Part 78 — Kubernetes Pod Rescheduling

## 80. Endpoint Change

Watch the Service and its backing slices while the Operator reconciles. Test new sockets separately from pooled ones. Endpoints can be withdrawn while existing connections still require client recovery.

When backend pods move:

``` text
EndpointSlice
Service
proxy
client
```

should converge correctly.

Observe during controlled maintenance.

---

# Part 79 — NetworkPolicy Change

## 81. Change Risk

A policy deployment can cause immediate widespread Redis connectivity
loss.

Treat production NetworkPolicy changes as high-impact network changes.

---

# Part 80 — Firewall Change

## 82. Change Risk

Before firewall/security-group change:

``` text
document flows
validate source/destination/port
have rollback
monitor connection errors
```

---

# Part 81 — DNS Change

## 83. Change Risk

Before changing endpoint DNS:

``` text
understand TTL
client caching
old/new endpoint overlap
rollback
```

---

# Part 82 — Load Balancer Change

## 84. Validate

After change:

``` text
listener
backend health
new connections
existing connections
TLS
P99
```

---

# Part 83 — Packet Capture

## 85. High-Value Evidence

Where approved, compare connection metadata and timestamps at authorized observation points. Look for unanswered connection attempts, repeated sequence ranges, resets and zero-window advertisements. These observations narrow the investigation. They rarely identify a responsible component by themselves.

---

# Part 84 — Packet Capture Safety

## 86. Security

Redis traffic may contain sensitive data if not encrypted.

Use:

``` text
approved hosts
minimal filters
short duration
secure storage
restricted access
```

Prefer metadata-only evidence when sufficient.

---

# Part 85 — Trace Interpretation

## 87. Approved Lab

Use a sanitized lab trace supplied by the network team. Record the vantage point, time window and whether translation or TLS termination occurs between observations. For example, a reset seen on the client side of a load balancer but absent from the backend trace warrants checking the load balancer connection logs and trace completeness. Keep customer payloads out of the exercise.

---

# Part 86 — Timestamp Correlation

## 88. Critical

Use UTC for cross-system timestamps and record clock offset uncertainty. Compare translated addresses at each capture point. A reset observed with a server source address may have been generated by an intermediary.

Synchronize:

``` text
application logs
Redis logs
LB logs
network logs
Kubernetes events
packet capture
```

using accurate timestamps.

---

# Part 87 — Healthy Control

## 89. Compare

During incident compare:

``` text
failing client
healthy client
```

against same Redis endpoint.

This can rapidly isolate client/network locality.

---

# Part 88 — Multi-Point Test

## 90. Useful

Test from:

``` text
affected pod
same node different pod
different node
different zone
platform diagnostic host
```

This narrows the failing segment.

---

# Part 89 — Synthetic Probe

## 91. Production Monitoring

Prefer a low-rate authenticated read of a known synthetic marker on a verified TLS connection. Measure new connection setup separately from pooled requests. A PONG alone cannot prove the expected database or application permissions. Record probe errors separately from successful durations. Avoid automatic writes by monitoring identities.

---

# Part 90 — Probe Locations

## 92. Better Coverage

Deploy probes from representative:

``` text
zones
clusters
regions
```

for critical Redis services.

---

# Part 91 — Lab Namespace

## 93. Keys

Use this procedure throughout sections 94–113. Live exercises require an approved isolated lab, synthetic clients, a named recovery owner and a time-bounded fault with an independent reversal path. Set request, connection, byte, error and latency ceilings. Stop on unexpected impact or loss of telemetry. Restore baseline between drills. Keep simulations separate from live evidence.

Use:

``` text
tutorial:chapter71:RUN_ID:marker
```

for synthetic Redis validation.

---

# Part 92 — Lab 1: DNS

## 94. Exercise

From test client:

1.  resolve endpoint.
2.  record resolution time.
3.  record IP.
4.  repeat.
5.  compare cache behavior.

---

# Part 93 — Lab 2: TCP

## 95. Exercise

Measure connect success/time.

Compare:

``` text
correct port
closed test port
blocked path in isolated lab
```

Observe error differences.

---

# Part 94 — Lab 3: TLS

## 96. Exercise

Use a trusted CA and matching DNS name as the positive control. In a disposable fixture verify that the client refuses a different hostname and an unrelated CA. Never bypass verification in response to either failure.

Validate:

``` text
certificate chain
hostname
expiry
handshake
```

against a lab endpoint.

---

# Part 95 — Lab 4: Kubernetes Service

## 97. Exercise

Check target references where available. A manually managed EndpointSlice can represent an external address with no pod. Document the actual backend instead of forcing a pod mapping.

Inspect:

``` text
Service
EndpointSlice
backend pod readiness
```

Map each endpoint to a pod/node.

---

# Part 96 — Lab 5: NetworkPolicy

## 98. Exercise

Use disposable clients and a test backend in isolated namespaces. Review existing allows and verify enforcement. Start with a positive control. Test the restricted policy with a fresh connection, preserve DNS access and record the observed rejection or timeout. Restore the approved rule and verify both the authorized and unrelated clients. Do not change shared Redis policies.

---

# Part 97 — Lab 6: Connection Churn

## 99. Exercise

Keep total command count and payload constant. Compare connection setups per second and first-command latency with steady-state calls. Cap the new-connection rate and use a short window.

Compare:

``` text
one reused connection
new connection per command
```

Measure:

``` text
connect rate
TIME_WAIT
latency
CPU
```

---

# Part 98 — Lab 7: Packet Loss

## 100. Exercise

In approved isolated environment, inject bounded packet loss.

Measure:

``` text
retransmissions
P99
timeouts
Redis server execution
```

---

# Part 99 — Lab 8: Network Latency

## 101. Exercise

Inject bounded latency.

Compare:

``` text
client P99
SLOWLOG/server execution
```

---

# Part 100 — Lab 9: MTU

## 102. Exercise

In a disposable network lab, test small and large payload behavior
across the path.

Do not change production MTU for tutorial purposes.

---

# Part 101 — Lab 10: Failover/Reconnect

## 103. Exercise

During an approved Redis failover test measure:

``` text
existing connection behavior
new connection behavior
error count
reconnect time
P99
```

---

# Part 102 — Failure Scenario 1: DNS Failure

## 104. Test

Block/break DNS only in isolated lab.

Validate application error and layer identification.

---

# Part 103 — Failure Scenario 2: NetworkPolicy Deny

## 105. Test

Verify a successful fresh connection before the exercise. A policy failure may appear as a timeout or rejection. Use enforcement evidence to distinguish the cause.

Apply isolated deny.

Validate denial and policy diagnosis.

---

# Part 104 — Failure Scenario 3: Wrong Service Port

## 106. Test

Use disposable service/config.

Observe:

``` text
refused/timeout
```

depending on path.

---

# Part 105 — Failure Scenario 4: TLS Trust Failure

## 107. Test

Use a test client with incorrect trust configuration.

Validate certificate error rather than calling it Redis outage.

---

# Part 106 — Failure Scenario 5: Connection Storm

## 108. Test

Generate bounded concurrent new connections.

Observe:

``` text
connect latency
proxy/client CPU
NAT/ports
```

---

# Part 107 — Failure Scenario 6: Packet Loss

## 109. Test

Inject bounded loss.

Observe retransmissions/P99.

---

# Part 108 — Failure Scenario 7: Idle Connection Reset

## 110. Test/Tabletop

Use a lab LB/network timeout shorter than client idle period.

Observe reconnect behavior.

---

# Part 109 — Failure Scenario 8: One Node Network Fault

## 111. Test

In approved lab, isolate a client node-specific path issue.

Compare same workload from another node.

---

# Part 110 — Failure Scenario 9: Cross-Zone Latency

## 112. Test

Compare local-zone and cross-zone paths where architecture permits.

Record RTT/P99.

---

# Part 111 — Failure Scenario 10: Redis Failover

## 113. Test

Execute approved failover.

Measure client reconnect and error budget impact.

---

# Part 112 — Troubleshooting Matrix

## 114. Common Problems

| Symptom | Investigate |
| --- | --- |
| hostname does not resolve | DNS/resolver/policy |
| TCP timeout | route/firewall/policy/LB |
| connection refused | listener/service/port |
| TLS error | cert/trust/protocol/hostname |
| auth error | credentials/ACL, not basic network |
| existing works, new fails | NAT/conntrack/LB/DNS |
| new works, old resets | idle timeout/failover/state |
| only one node affected | CNI/conntrack/node route |
| only one zone affected | zonal network/LB path |
| server fast, client slow | network/proxy/result/client |
| large payload fails | MTU/LB/network/client |
| intermittent resets | LB/NAT/firewall/failover |

---

# Part 113 — Runbook 1: Cannot Connect

## 115. Procedure

Before changing resources, compare fresh and pooled connections from a failing client and a healthy control. Restrict evidence to the incident scope. Redact addresses, credentials, customer identifiers and command arguments before sharing.

``` text
1. identify affected clients/scope.
2. resolve DNS.
3. test TCP.
4. test TLS.
5. test Redis auth/PING.
6. inspect Service/EndpointSlice/LB.
7. inspect policy/firewall/routes.
8. restore path and validate application.
```

---

# Part 114 — Runbook 2: Intermittent Connection Reset

## 116. Procedure

``` text
1. capture exact timestamps.
2. classify new vs existing connection.
3. inspect LB/NAT/firewall idle timeout.
4. inspect failover/proxy events.
5. inspect client keepalive/reconnect.
6. capture packet evidence if approved.
7. correct timeout/path/client behavior.
8. validate over soak period.
```

---

# Part 115 — Runbook 3: High Network Latency

## 117. Procedure

``` text
1. compare client and server latency.
2. measure RTT/loss.
3. identify topology/zone/region.
4. inspect retransmissions.
5. inspect bandwidth.
6. inspect proxy/LB.
7. correct routing/locality/capacity.
8. validate P95/P99.
```

---

# Part 116 — Runbook 4: Kubernetes Service Failure

## 118. Procedure

``` text
1. inspect Service.
2. inspect EndpointSlices.
3. inspect backend readiness.
4. inspect selectors/ports.
5. inspect NetworkPolicy.
6. inspect Operator reconciliation.
7. restore endpoints.
8. validate Redis PING/application.
```

---

# Part 117 — Runbook 5: TLS Failure

## 119. Procedure

Keep verification enabled. If multiple TLS termination points exist, check each independently. After correction test fresh connections from every affected runtime and confirm certificate identity.

``` text
1. confirm TCP works.
2. capture TLS error.
3. inspect certificate chain/expiry.
4. inspect hostname/SNI.
5. inspect trust bundle.
6. inspect client certificate if required.
7. correct certificate/trust rollout.
8. validate all client populations.
```

---

# Part 118 — Runbook 6: Connection Storm

## 120. Procedure

``` text
1. measure new connection rate.
2. identify triggering event.
3. inspect client pooling.
4. inspect NAT/ephemeral ports/conntrack.
5. inspect proxy/LB capacity.
6. apply backoff/jitter.
7. restore connection reuse.
8. validate steady-state connection count.
```

---

# Part 119 — Runbook 7: Packet Loss / Retransmission

## 121. Procedure

``` text
1. confirm server execution latency.
2. measure retransmissions/loss.
3. identify affected source/destination.
4. compare healthy control path.
5. inspect node/NIC/CNI/LB/network.
6. capture packet evidence if approved.
7. repair network path.
8. validate P99/error rate.
```

---

# Part 120 — Runbook 8: Post-Failover Connectivity

## 122. Procedure

``` text
1. identify failover timestamp.
2. measure disconnect/error window.
3. inspect endpoint/proxy health.
4. inspect client reconnect behavior.
5. inspect DNS only if architecture uses it.
6. inspect retry storm.
7. stabilize connections.
8. document recovery time and corrective action.
```

---

# Part 121 — Network Path Template

## 123. Record

``` text
Application:
Namespace/host:
Source IP/subnet:
Source zone/region:
Redis DNS:
Resolved IP:
Port:
TLS:
Service/LB:
Proxy:
Redis database:
Destination zone/region:
Firewall/policy:
NAT:
```

---

# Part 122 — Connectivity Incident Template

## 124. Record

``` text
Incident:
Start:
Affected clients:
Healthy clients:
DNS:
TCP:
TLS:
Redis PING:
Connect latency:
Command latency:
Packet loss:
Retransmissions:
Service/endpoints:
LB:
Proxy:
NetworkPolicy:
Firewall:
NAT/conntrack:
Recent change:
Root cause:
```

---

# Part 123 — Network SLO Template

## 125. Record

``` text
DNS P99:
Connect P99:
TLS P99:
Redis PING P99:
Packet loss:
Connection error rate:
Reset rate:
Reconnect objective:
Failover interruption objective:
```

---

# Part 124 — Production Acceptance

## 126. Architecture

-   [ ] client-to-Redis path documented.
-   [ ] endpoint ownership documented.
-   [ ] DNS ownership documented.
-   [ ] LB/Service architecture documented.
-   [ ] proxy architecture understood.
-   [ ] zone/region topology documented.

## 127. Security / Network

-   [ ] required ports documented.
-   [ ] NetworkPolicy validated.
-   [ ] firewall/security rules validated.
-   [ ] routes validated.
-   [ ] TLS chain/rotation validated.
-   [ ] NAT/conntrack capacity understood.
-   [ ] idle timeouts documented.

## 128. Observability

-   [ ] DNS latency observable.
-   [ ] connect latency observable.
-   [ ] TLS latency observable.
-   [ ] command latency observable.
-   [ ] connection errors classified.
-   [ ] retransmissions/loss observable.
-   [ ] proxy/LB health observable.
-   [ ] per-zone path monitoring available for critical services.

## 129. Resilience

-   [ ] client connection pooling validated.
-   [ ] backoff/jitter validated.
-   [ ] failover reconnect tested.
-   [ ] NetworkPolicy recovery tested.
-   [ ] packet-loss behavior tested.
-   [ ] network-latency behavior tested.
-   [ ] ten failure scenarios completed.
-   [ ] eight runbooks reviewed.
-   [ ] production acceptance completed.

---

# 130. Knowledge Validation

1.  Why can a Redis timeout originate outside Redis?
2.  What layers should be mapped in the request path?
3.  Why is a healthy network baseline useful?
4.  Why should applications use supported endpoints instead of pod IPs?
5.  How can DNS caching create stale endpoint behavior?
6.  What does a TCP timeout suggest compared with connection refused?
7.  What is a connection reset?
8.  Why should DNS, connect, TLS, and command time be measured
    separately?
9.  What are common TLS failure causes?
10. Why is an authentication error different from a network failure?
11. What role can a Redis Enterprise proxy play?
12. Why can proxy saturation be hidden by healthy shard CPU?
13. What does a Kubernetes EndpointSlice tell you?
14. Why can a running pod be absent from ready endpoints?
15. How can load-balancer idle timeout affect Redis clients?
16. Why must NetworkPolicy account for DNS?
17. Why are routing and firewall checks both necessary?
18. What is SNAT port exhaustion?
19. Why can high `TIME_WAIT` indicate missing connection reuse?
20. What is conntrack and why can it matter?
21. Why should reconnects use backoff and jitter?
22. How does packet loss increase P99?
23. Why is ICMP ping not definitive proof of Redis reachability?
24. What symptoms can an MTU problem create?
25. Why should network bytes/sec be monitored in addition to ops/sec?
26. Why can cross-region latency not be solved by Redis command tuning?
27. What does "existing connections work, new connections fail" suggest?
28. Why can packet capture be sensitive?
29. Why is a healthy control client valuable during an incident?
30. What must pass before Redis network-path engineering is
    production-ready?

---

# 131. Hands-On Acceptance Checklist

-   [ ] Documented complete client-to-Redis path.
-   [ ] Recorded source/destination zones.
-   [ ] Tested DNS resolution.
-   [ ] Measured DNS time.
-   [ ] Tested TCP connectivity.
-   [ ] Measured connect time.
-   [ ] Validated TLS chain.
-   [ ] Tested Redis PING.
-   [ ] Inspected Redis Enterprise proxy evidence.
-   [ ] Inspected Kubernetes Service.
-   [ ] Inspected EndpointSlices.
-   [ ] Mapped endpoints to pods/nodes.
-   [ ] Reviewed NetworkPolicy.
-   [ ] Reviewed firewall/security rules.
-   [ ] Reviewed routes.
-   [ ] Reviewed LB health checks.
-   [ ] Reviewed idle timeouts.
-   [ ] Reviewed NAT/ephemeral port behavior.
-   [ ] Reviewed conntrack capacity.
-   [ ] Tested connection reuse vs churn.
-   [ ] Tested bounded packet loss.
-   [ ] Tested bounded network latency.
-   [ ] Performed MTU tabletop/lab.
-   [ ] Tested failover reconnect.
-   [ ] Completed ten failure scenarios.
-   [ ] Completed eight runbooks.
-   [ ] Completed production acceptance.

---

# 132. Cleanup

Reverse test faults, routing changes and temporary policies using the recorded baseline. Stop load generators and restore client settings. Handle diagnostic evidence according to approved retention and access rules. The read-only checks create no Redis keys. For separately provisioned fixtures, prefer expiry and verify absence. Remove only exact keys whose ownership is confirmed. Redis documents blocking `UNLINK` behavior on Active-Active databases. Avoid wildcard deletion and shared database flushes. Confirm normal DNS, connection counts, latency, loss and application behavior.

---

# 133. Key Takeaways

1.  Redis connectivity incidents must be decomposed into DNS, TCP, TLS,
    endpoint, proxy, and Redis layers.
2.  A client timeout does not prove Redis command execution is slow.
3.  Healthy baselines for DNS, connect, TLS, and command latency make
    incidents easier to isolate.
4.  Applications should use supported stable endpoints rather than
    backend pod/shard addresses.
5.  DNS TTL and runtime caching can cause stale-address behavior.
6.  TCP timeout, refusal, and reset indicate different failure classes.
7.  TLS failures should be separated from basic TCP reachability.
8.  Redis authentication failures occur after basic network
    reachability.
9.  Redis Enterprise proxy health can matter independently of shard
    health.
10. Kubernetes Service and EndpointSlice evidence is essential for
    endpoint troubleshooting.
11. Check endpoint conditions, Service publication settings and pod readiness together.
12. Load-balancer health checks and idle timeouts can create Redis
    connectivity symptoms.
13. NetworkPolicy must account for both Redis and required DNS flows.
14. Firewall rules cannot compensate for incorrect routing.
15. NAT, ephemeral ports, and conntrack become important under high
    connection churn.
16. Connection pooling reduces handshake cost and network-state
    pressure.
17. Reconnect backoff/jitter protects Redis and network infrastructure
    after failures.
18. Packet loss and retransmission can raise P99 while Redis execution
    remains healthy.
19. MTU problems can appear only with larger packets/responses.
20. Network capacity should be measured in bytes/sec as well as
    operations/sec.
21. Cross-zone and cross-region topology affects latency, resilience,
    and cost.
22. Comparing affected and healthy clients is one of the fastest ways to
    localize a network problem.
23. Existing-versus-new connection behavior is valuable diagnostic
    evidence.
24. Packet capture can identify TCP-level causes but must follow
    security controls.
25. Production readiness requires documented paths, layered telemetry,
    validated policy/firewall/LB configuration, client resilience,
    failure testing, and practiced runbooks.

---

# 134. References

Validate Redis Enterprise proxy architecture, endpoint behavior,
Kubernetes Service exposure, TLS configuration, supported ports,
failover behavior, and network requirements against the exact deployed
Redis Enterprise and Redis Enterprise Kubernetes Operator versions.

- [Redis proxy policies](https://redis.io/docs/latest/operate/rs/databases/configure/proxy-policy/)
- [Redis Software Prometheus v2 metrics](https://redis.io/docs/latest/operate/rs/references/metrics/prometheus-metrics-v2/)
- [Redis Kubernetes database connectivity](https://redis.io/docs/latest/operate/kubernetes/networking/database-connectivity/)
- [Redis PING](https://redis.io/docs/latest/commands/ping/)
- [Active-Active restrictions](https://redis.io/docs/latest/operate/rs/databases/active-active/planning/)
- [OpenSSL client verification](https://docs.openssl.org/3.5/man1/openssl-s_client/)
- [TLS client verification concepts](https://docs.python.org/3/library/ssl.html)
- [Socket behavior and timeouts](https://docs.python.org/3/library/socket.html)
- [Kubernetes Services](https://kubernetes.io/docs/concepts/services-networking/service/)
- [EndpointSlice conditions](https://kubernetes.io/docs/concepts/services-networking/endpoint-slices/)
- [Kubernetes DNS](https://kubernetes.io/docs/concepts/services-networking/dns-pod-service/)
- [NetworkPolicy rules](https://kubernetes.io/docs/concepts/services-networking/network-policies/)
- [Linux connection tracking](https://docs.kernel.org/networking/nf_conntrack-sysctl.html)
- [IPv6 path MTU discovery](https://www.rfc-editor.org/rfc/rfc8201.html)

---

# Next Chapter

[Chapter 72 — Redis Enterprise Shard Rebalancing, Resharding & Placement Operations](72-redis-enterprise-shard-rebalancing-resharding-placement-operations.md)

Chapter 72 will focus on shard placement and data movement: shard
topology, placement constraints, skew detection, scale-out and scale-in,
rebalance triggers, resharding impact, network/storage/CPU requirements,
hot-shard diagnosis, maintenance and node replacement, failure-domain
awareness, data-movement observability, stop conditions, controlled
labs, troubleshooting, runbooks, and production acceptance.
