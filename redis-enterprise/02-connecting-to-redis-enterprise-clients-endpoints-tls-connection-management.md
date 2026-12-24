# Chapter 02 — Connecting to Redis Enterprise: Clients, Endpoints, TLS & Connection Management

[← Previous · 01](01-redis-enterprise-fundamentals-architecture.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 03 →](03-redis-data-types-key-design-memory-aware-data-modeling.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 1 — Foundations & Architecture\
**Level:** Foundation → Production Operations\
**Audience:** SREs, DBREs, Platform Engineers, Redis Administrators,
Developers\
**Lab type:** Connectivity, TLS, client configuration, failure
injection, and troubleshooting

------------------------------------------------------------------------

## 1. Objective

A Redis database can be healthy while an application is completely
unable to use it because of DNS, routing, firewall, TLS, authentication,
connection-pool, timeout, or retry problems.

This chapter teaches the complete connection path from an application to a Redis Software database (self-managed Redis Enterprise).

**Validation scope (2026-12-22):** Static content review against Redis Software, OpenSSL, Redis CLI, and versioned redis-py references. The Python examples use the documented redis-py 6.4.0 API as a reproducible reference baseline, not a recommendation to deploy an older client. Choose the currently approved and supported client for your database engine and release; record and verify the actual versions before execution. No live Enterprise environment was used for this review.

By the end, you should be able to:

-   Identify the correct Redis Enterprise database endpoint and port.
-   Explain why applications should use the database endpoint instead of
    a specific shard.
-   Connect with `redis-cli`.
-   Authenticate with password and ACL-style username/password
    credentials where configured.
-   Understand `redis://` and `rediss://` connection URIs.
-   Connect over TLS and validate the server certificate.
-   Understand mutual TLS (mTLS).
-   Inspect certificates with OpenSSL.
-   Configure a production Python client.
-   Understand connection pools.
-   Configure connect, socket, and health-check behavior.
-   Design bounded retries with backoff and jitter.
-   Avoid retry storms.
-   Test DNS, TCP, TLS, authentication, and Redis independently.
-   Troubleshoot Kubernetes connectivity.
-   Distinguish network, TLS, authentication, authorization, and Redis
    failures.
-   Execute a production connection-troubleshooting runbook.

------------------------------------------------------------------------

## 2. The Connection Path

A typical application connection is:

``` text
Application
    |
    v
Redis client library
    |
    v
DNS resolver
    |
    v
Network / firewall / security policy
    |
    v
Redis Enterprise database endpoint
    |
    v
Enterprise proxy
    |
    v
Correct database shard
```

If TLS is enabled:

``` text
Application
    |
Redis client
    |
DNS
    |
TCP
    |
TLS handshake
    |
Authentication
    |
Enterprise proxy
    |
Redis command
```

A failure at any layer can look like:

``` text
Redis connection failed
```

to the application.

The SRE's job is to identify the exact failing layer.

------------------------------------------------------------------------

## 3. Database Endpoint

A Redis Enterprise database endpoint contains:

``` text
hostname / FQDN
+
database port
```

Conceptual example:

``` text
redis-cache.example.internal:12000
```

The endpoint is the stable application-facing abstraction.

The application should not normally connect directly to:

``` text
individual shard process
specific primary shard
specific replica shard
random cluster node port
```

The Enterprise platform can move shards during:

-   failover
-   maintenance
-   resharding
-   rebalancing
-   node replacement

The endpoint and proxy architecture normally hides physical shard placement from standard clients. If the database has the OSS Cluster API enabled, use a supported cluster-aware client (for example, RedisCluster rather than Redis in redis-py, or redis-cli -c); it must discover topology and reach the advertised proxy endpoints. The lab examples assume a standard proxied test database without OSS Cluster API enabled. Existing connections can disconnect after changes, so endpoint stability is not a guarantee of zero application interruption.

------------------------------------------------------------------------

## 4. Find the Correct Endpoint

The Redis Enterprise Cluster Manager UI exposes database endpoint
information in the database configuration.

Before troubleshooting, record:

``` text
Database name:
Database ID:
Endpoint FQDN:
Port:
TLS enabled:
Authentication method:
Expected username:
Expected CA/trust chain:
Client certificate required:
OSS Cluster API enabled:
Redis Software version:
Database engine version:
Client version:
```

Do not begin troubleshooting with an assumed hostname or port copied
from an old ticket.

------------------------------------------------------------------------

## 5. Public vs Private Connectivity

Depending on architecture, a database may be reachable through different
network paths.

Examples:

``` text
private corporate network
VPC/VNet
Kubernetes network
peered network
VPN
approved public endpoint
```

Production applications should normally use the connectivity path
approved by the organization's security architecture.

A working connection from your laptop does not prove that the
application pod or VM can connect.

Always test from the affected client network when possible.

------------------------------------------------------------------------

## 6. DNS

Resolve the approved endpoint from the affected client network. Set REDIS_HOST and REDIS_PORT to the confirmed database endpoint and port (see Section 38 for complete lab variables).

``` bash
dig "$REDIS_HOST"
nslookup "$REDIS_HOST"
```

PowerShell:

``` powershell
Resolve-DnsName $env:REDIS_HOST
```

Expected: one or more addresses consistent with the approved endpoint. DNS success does not prove the address is reachable or that it is the right database. Compare private/public results, TTL, split-horizon DNS, and application resolver behavior. Do not hard-code a resolved shard/node IP as a permanent fix.

------------------------------------------------------------------------

## 7. Test TCP Before Redis

Use the confirmed endpoint and port:

``` bash
nc -vz -w 3 "$REDIS_HOST" "$REDIS_PORT"
```

PowerShell:

``` powershell
Test-NetConnection $env:REDIS_HOST -Port $env:REDIS_PORT
```

Success means only that TCP can establish a connection (DNS, routing and the listener path are sufficiently functional). TLS, server identity, authentication, authorization, and Redis command execution remain untested. Timeout flags vary by netcat implementation; use the supported local equivalent. Never send Redis credentials to an unverified listener.

------------------------------------------------------------------------

## 8. `redis-cli`

Use redis-cli for an independent data-plane test. Confirm the endpoint, TLS mode and trusted CA first (Section 38). For the standard TLS-enabled password-authenticated example, after verifying the certificate and hostname using Section 16:

``` bash
redis-cli --tls --cacert "$REDIS_CA_CERT" \
  -h "$REDIS_HOST" -p "$REDIS_PORT" --askpass PING
```

Expected: PONG. If an ACL username is required, add the --user argument as shown in Section 10. If mTLS is required, provide the approved client certificate and private key (Section 19). Only for approved isolated non-TLS development environments may TLS options be omitted; never send production credentials over plaintext.

------------------------------------------------------------------------

## 9. Avoid Password Exposure

A password supplied with the -a or --pass option can appear in process arguments and shell history. Prefer --askpass for interactive diagnosis. For repeated lab commands, read the password without echoing it into the terminal, use the dedicated lab shell and clear the environment when finished:

``` bash
read -rsp "Redis lab password: " REDISCLI_AUTH
printf '\n'
export REDISCLI_AUTH
# Use the TLS-verified connection arguments from Section 38.
redis-cli "${REDIS_ARGS[@]}" PING
unset REDISCLI_AUTH
```

An environment variable is still sensitive (for example, processes with sufficient access may read it). Use an approved secret-management mechanism for applications/automation; do not log passwords, commit them, or paste them into tickets. Full lab setup in Section 38 supplies both the CLI and Python credentials without typing a real secret into command history.

------------------------------------------------------------------------

## 10. Username and Password Authentication

Redis supports password authentication and, where configured and supported, ACL-style username/password authentication. For a named database user (not necessarily the default user), use:

``` bash
redis-cli --tls --cacert "$REDIS_CA_CERT" \
  -h "$REDIS_HOST" -p "$REDIS_PORT" \
  --user "$REDIS_USERNAME" --askpass PING
```

Verify the database's authentication method and ACL permissions. Do not confuse management-plane users/roles with Redis data-plane identities. The Redis protocol accepts AUTH password or AUTH username password; prefer CLI/client authentication options rather than typing AUTH with the real password into an interactive command history. A successful authentication does not grant access to every command or key.

------------------------------------------------------------------------

## 11. Redis Connection URIs

Many client libraries support URI-style configuration.

Without TLS:

``` text
redis://username:password@hostname:port
```

With TLS:

``` text
rediss://username:password@hostname:port
```

The extra `s` conventionally indicates TLS:

``` text
redis://   -> plaintext Redis connection
rediss://  -> Redis over TLS
```

Do not store a URI containing a real password in:

``` text
Git
Dockerfile
ConfigMap
ticket
wiki page
application log
shell history
```

Use a secret reference. URI credentials containing reserved characters must be percent-encoded using the client library's supported URI rules; prefer separate credential parameters to avoid URI leakage. Use rediss:// for TLS and explicitly require server certificate and hostname validation. Do not assume a URI scheme alone enforces all trust settings.

------------------------------------------------------------------------

## 12. TLS

TLS protects client-to-database traffic.

Simplified handshake:

``` text
Client
  |
  | TCP connect
  v
Redis endpoint
  |
  | server certificate
  v
Client validates:
  - issuing CA
  - hostname
  - certificate validity
  |
  v
encrypted Redis session
```

TLS can provide:

-   encryption in transit
-   server identity validation
-   optional client identity with mTLS

------------------------------------------------------------------------

## 13. Redis Enterprise Proxy Certificate

The Redis Software database endpoint presents the server/proxy certificate. Obtain the trusted server certificate or CA chain through the approved PKI process or Redis Software Cluster Manager (Cluster > Security > Certificates > Server authentication). The documented default proxy certificate may also be available on a cluster node at /etc/opt/redislabs/proxy_cert.pem.

Verify the material through a trusted channel before installing it on the client. Server trust material differs from the management/API certificate and the client certificate/private key used with mTLS. A certificate received from an unverified endpoint is not an independent source of trust.

------------------------------------------------------------------------

## 14. Connect with TLS

Set up the endpoint and trusted CA as in Section 38, and perform the hostname verification in Section 16.

``` bash
redis-cli --tls --cacert "$REDIS_CA_CERT" \
  -h "$REDIS_HOST" -p "$REDIS_PORT" --askpass PING
```

Expected: PONG. Add the approved --user value for a named ACL user, or the client certificate/key flags if required. Verify the installed CLI's TLS and hostname-validation capabilities; do not treat a successful PING or CA-file option alone as proof of hostname validation. Production clients must enforce both certificate-chain trust and endpoint identity.

------------------------------------------------------------------------

## 15. Do Not Normalize `--insecure`

Do not use --insecure as a normal troubleshooting step or permanent client configuration. It bypasses server certificate verification and may expose credentials during an impersonation attack. Instead diagnose CA trust, certificate expiration, hostname/SAN mismatch, and required client certificates using the verified OpenSSL procedure below. If trust is broken, stop and correct certificate deployment before sending credentials.

------------------------------------------------------------------------

## 16. Inspect TLS with OpenSSL

OpenSSL can separate TLS errors from Redis protocol errors. Use a version supporting -verify_hostname and -verify_return_error. Supply the approved CA and expected DNS name; SNI (the -servername option) selects a server certificate but does not itself check the hostname.

``` bash
openssl s_client \
  -connect "$REDIS_HOST:$REDIS_PORT" \
  -servername "$REDIS_HOST" \
  -CAfile "$REDIS_CA_CERT" \
  -verify_hostname "$REDIS_HOST" \
  -verify_return_error -showcerts </dev/null
```

For mTLS, add -cert and -key with approved client files. Bound the diagnostic with your platform's supported process timeout if required. Expected: a successful exit and verified chain/endpoint identity (verify return code 0). Stop on certificate errors. Inspect the presented leaf certificate separately from the CA file:

``` bash
set -o pipefail
openssl s_client \
  -connect "$REDIS_HOST:$REDIS_PORT" \
  -servername "$REDIS_HOST" \
  -CAfile "$REDIS_CA_CERT" \
  -verify_hostname "$REDIS_HOST" \
  -verify_return_error -showcerts </dev/null |
  openssl x509 -noout -subject -issuer -dates -ext subjectAltName
```

Record subject, issuer, validity, SAN and negotiated TLS version without capturing credentials. A successful TLS handshake does not prove Redis AUTH or command permissions.

------------------------------------------------------------------------

## 17. Hostname Validation

Server identity is normally checked against the endpoint DNS name in the certificate's subject alternative name (SAN). A certificate may have a valid signature and trusted issuer but still identify the wrong host. For example, a certificate with DNS SAN redis-old.example.internal does not match redis-prod.example.internal unless another applicable SAN matches. Validate the endpoint FQDN against the certificate, not merely its common name. Never resolve a hostname mismatch by disabling verification.

------------------------------------------------------------------------

## 18. Expired Certificates

Check the actual leaf certificate presented by the endpoint (Section 16); inspecting the trust bundle alone may show the CA's dates rather than the leaf's. For an approved saved leaf certificate:

``` bash
openssl x509 -in "$REDIS_LEAF_CERT" -noout -dates
openssl x509 -in "$REDIS_LEAF_CERT" -noout -checkend 2592000
```

Set REDIS_LEAF_CERT to the verified leaf certificate file. The second command exits nonzero if the leaf will expire within 30 days. Check the entire trust chain and required client certificates as well. Expiration can cause widespread connection failures while shards remain healthy.

------------------------------------------------------------------------

## 19. Mutual TLS

Normal TLS authenticates the server to the client. Mutual TLS additionally authenticates a client certificate according to configured Redis Software trust and validation settings. A valid client certificate does not automatically replace Redis data-plane AUTH or authorize commands unless the database and supported release explicitly configure such a mechanism. Management API certificate authentication is a different flow.

``` bash
redis-cli --tls --cacert "$REDIS_CA_CERT" \
  --cert "$REDIS_CLIENT_CERT" --key "$REDIS_CLIENT_KEY" \
  -h "$REDIS_HOST" -p "$REDIS_PORT" --askpass PING
```

This example assumes mTLS plus password authentication. Add --user for a named ACL user; omit the password prompt only when the verified database configuration permits it. Perform the strict hostname/chain check with the same client certificate/key in Section 16. Where a CLI version cannot enforce hostname verification directly, use the strictly verified Python client for security-sensitive operations; separate OpenSSL preflight is diagnostic evidence, not a substitute for verification on each application connection. Protect private keys with approved storage, file permissions and rotation; never commit them or put them in logs.

------------------------------------------------------------------------

## 20. TLS Changes and Existing Connections

An important operational detail:

> TLS configuration changes apply to new connections; existing
> connections may continue until clients disconnect/reconnect.

Therefore a TLS migration needs:

``` text
1. client configuration prepared
2. certificate trust prepared
3. TLS setting changed
4. clients deliberately recycle/reconnect
5. new connections validated
```

Otherwise teams may incorrectly conclude the change is successful because old pooled connections still work. Plan a staged rollout: verify new client trust/settings in a test environment; coordinate platform and application changes in an approved window; drain/recycle pools gradually with a rollback plan; validate new TLS connections and monitor error rate. Verify actual deployed release-specific controls rather than assuming a universal dual plaintext/TLS mode.

------------------------------------------------------------------------

# Client Architecture

## 21. Application Client Libraries

Applications should use a supported Redis client for their language.

Examples include clients for:

``` text
Python
Java
Node.js
Go
.NET
```

Client libraries handle:

-   socket creation
-   command encoding
-   response parsing
-   authentication
-   TLS
-   connection pooling
-   retries
-   timeouts
-   pipelining
-   health checks

They do not configure the Redis Enterprise platform itself.

Platform administration belongs to tools such as:

``` text
Cluster Manager
rladmin
REST API
```

------------------------------------------------------------------------

## 22. Connection Pooling

Creating a new TCP/TLS connection for every Redis command is
inefficient.

Preferred application architecture:

``` text
Application workers
      |
      v
Connection pool
  |   |   |   |
  v   v   v   v
Redis connections
      |
      v
Database endpoint
```

Benefits:

-   connection reuse
-   lower handshake overhead
-   predictable connection management
-   better throughput
-   reduced server connection churn

But an unbounded pool can become a production problem.

------------------------------------------------------------------------

## 23. Connection Budget

Suppose:

``` text
100 application pods
x
50 possible Redis connections per pod
=
5,000 potential connections
```

Now add:

``` text
multiple services
deployment overlap
autoscaling
batch workers
health checks
admin tools
```

Connection count can grow quickly.

Capacity planning should therefore include:

``` text
sum over services of (peak pods including rollout surge × process-local pools per pod × max connections per pool)
```

not just database memory. For cluster-aware clients account for per-node/proxy pools and advertised endpoint count. Reserve operational and failover headroom, and measure actual concurrent connections rather than assuming every pool is fully allocated.

------------------------------------------------------------------------

## 24. Connect Timeout

Connect timeout controls how long the client waits to establish a
connection.

Conceptually:

``` text
client
  |
  | connect()
  |
  |------ timeout ------|
```

Too short:

``` text
transient network delay becomes unnecessary failure
```

Too long:

``` text
application threads/workers may hang waiting for unreachable Redis
```

Set it according to application SLOs and network expectations. A connect timeout is not an end-to-end deadline; DNS resolution, TLS, multiple addresses, retries, pool wait and command processing may consume additional time.

------------------------------------------------------------------------

## 25. Command / Socket Timeout

After a connection exists, a client also needs a bounded wait for Redis
responses.

Conceptually:

``` text
SET key value
     |
     |------ socket timeout ------|
     v
response
```

A timeout should be:

-   long enough for expected healthy behavior
-   short enough to preserve the application's latency budget

Do not blindly copy a timeout from another service. Blocking commands need a command-specific timeout policy. A socket timeout can occur after Redis executed the command, so it is not proof of nonexecution. Track a separate overall request deadline and pool-acquisition timeout.

------------------------------------------------------------------------

## 26. Retry Strategy

Transient failures can justify retries.

But this is dangerous:

``` text
Redis slows
  |
applications retry immediately
  |
traffic multiplies
  |
Redis slows more
  |
more retries
```

This is a retry storm.

Preferred pattern:

``` text
bounded retries
+
exponential backoff
+
jitter
+
timeouts
+
application fallback/circuit breaking where appropriate
```

------------------------------------------------------------------------

## 27. Retry Safety

Not every operation should be blindly retried.

Consider:

``` redis
INCR billing:event:count
```

If the client times out after the server executed the command but before
the response arrived, retrying can execute it twice.

This is an ambiguous outcome.

For retry-sensitive workflows, consider:

-   idempotent operations
-   request IDs
-   deduplication
-   transactional design
-   application-level semantics

A network timeout does not prove the Redis command did not execute.

------------------------------------------------------------------------

## 28. Health Checks

A basic Redis health check is:

``` redis
PING
```

But application readiness may require more context.

Examples:

``` text
DNS resolves
TCP works
TLS works
AUTH works
PING works
required command permissions work
```

Avoid expensive health checks that themselves create load. In redis-py, health_check_interval sends PING before a command when a connection has been idle beyond the interval; it is not a background periodic probe and does not replace readiness monitoring. Allow the health-check command in the scoped ACL where required.

------------------------------------------------------------------------

# Python Production Client Example

## 29. Basic `redis-py` Example

For a reproducible documentation baseline, the snippets in Sections 29–32 and the lab target redis-py 6.4.0. Use the release and dependency versions approved for your deployment; confirm the database engine compatibility and security policy. Install within a disposable environment, not on a production host.

``` bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install "redis==6.4.0"
python -c "import redis; print(redis.__version__)"
```

Save the following as chapter02_client.py in the lab directory. The example assumes a standard proxied Redis Software database with TLS and password or username/password authentication. Set the environment variables using Section 38 before running it.

``` python
import os
import redis
from redis.backoff import NoBackoff
from redis.retry import Retry


def connection_options():
    options = {
        "host": os.environ["REDIS_HOST"],
        "port": int(os.environ["REDIS_PORT"]),
        "username": os.environ.get("REDIS_USERNAME") or None,
        "password": os.environ["REDIS_PASSWORD"],
        "ssl_ca_certs": os.environ["REDIS_CA_CERT"],
        "ssl_cert_reqs": "required",
        "ssl_check_hostname": True,
        "socket_connect_timeout": 1.0,
        "socket_timeout": 0.5,
        "health_check_interval": 30,
        "decode_responses": True,
        "protocol": 2,
        "retry": Retry(NoBackoff(), 0),
    }
    cert = os.environ.get("REDIS_CLIENT_CERT")
    key = os.environ.get("REDIS_CLIENT_KEY")
    if bool(cert) != bool(key):
        raise ValueError("Both client certificate and key are required")
    if cert and key:
        options.update(ssl_certfile=cert, ssl_keyfile=key)
    return options


def build_client():
    return redis.Redis(
        ssl=True,
        max_connections=10,
        **connection_options(),
    )


if __name__ == "__main__":
    with build_client() as client:
        print("PING:", client.ping())
```

Expected after Section 38 setup: PING: True. The TLS options explicitly require a trusted certificate and hostname match. The non-retrying default avoids blind replay of ambiguous writes; an application still needs a complete deadline, error handling, and idempotency design. Timeouts and pool limits are illustrative, not universal. The one-shot example owns and closes its client; long-running applications should reuse a client per process and close it during shutdown.

------------------------------------------------------------------------

## 30. Python TLS Example

Run the saved TLS-enabled program after Section 38 setup and certificate verification:

``` bash
python chapter02_client.py
```

The important settings are ssl=True, ssl_cert_reqs="required", ssl_check_hostname=True and the approved ssl_ca_certs path. For mutual TLS the helper also supports ssl_certfile and ssl_keyfile. Do not substitute an insecure connection when certificate checks fail. Log only sanitized error type and endpoint identity, never secrets. Use redis.RedisCluster and validate advertised endpoints instead of this standard client if the OSS Cluster API is enabled.

------------------------------------------------------------------------

## 31. Explicit Connection Pool Example

redis-py uses connection pooling. The standard ConnectionPool raises an error when its configured limit is reached; BlockingConnectionPool waits for a slot up to its acquisition timeout, then raises a connection error. Choose a policy based on application latency and concurrency requirements.

``` python
import redis
from chapter02_client import connection_options

pool = redis.BlockingConnectionPool(
    connection_class=redis.SSLConnection,
    max_connections=10,
    timeout=0.2,
    **connection_options(),
)
client = redis.Redis(connection_pool=pool)
try:
    print("PING:", client.ping())
finally:
    client.close()
    pool.disconnect()
```

An explicit TLS pool requires the SSLConnection class rather than a plaintext ConnectionPool. The example uses a caller-owned pool and disconnects it after use. In a service, create a pool once per process and close it only during coordinated shutdown; never disconnect a pool still shared by other clients. Maximum pool size and wait time are examples; account for all processes, pods, rollout surge, and proxy/node connections if applicable.

------------------------------------------------------------------------

## 32. Retry Example

Client retry defaults differ by release; recent versions may retry automatically. Explicitly select a retry policy rather than inheriting a default for write-sensitive operations. Keep the no-retry baseline from Section 29 for ambiguous non-idempotent writes. For an explicitly read-only call whose application semantics tolerate another attempt, use a distinct, preferably read-only ACL identity and client:

``` python
import redis
from redis.backoff import ExponentialWithJitterBackoff
from redis.retry import Retry
from redis.exceptions import TimeoutError
from chapter02_client import connection_options

options = connection_options()
options["retry"] = Retry(
    ExponentialWithJitterBackoff(cap=0.2, base=0.05),
    2,
    supported_errors=(TimeoutError,),
)
with redis.Redis(ssl=True, max_connections=5, **options) as read_client:
    print("PING:", read_client.ping())
```

Use this dedicated client only for approved retry-safe operations (the example runs PING). The selected retry policy allows at most two additional attempts on supported timeout errors, not infinite retries. Authentication failures, authorization failures, certificate mismatches, and invalid configuration require correction rather than automatic retry. Do not use the retrying client for INCR, LPUSH or other non-idempotent writes; even SET with a relative TTL can change expiration if replayed. Account for pool wait, connect and response timeout, backoff, DNS and TLS within the end-to-end application deadline, and measure actual retry attempts; the example does not enforce a total request deadline.

------------------------------------------------------------------------

# Kubernetes Connectivity

## 33. Application Pod to Redis

A Kubernetes workload may follow:

``` text
Pod
 |
CoreDNS
 |
Kubernetes network
 |
egress policy
 |
VPC/VNet routing
 |
Redis endpoint
```

A Redis database can be perfectly healthy while a Kubernetes
`NetworkPolicy` blocks the pod.

------------------------------------------------------------------------

## 34. DNS from a Pod

Run inside an approved workload or diagnostic container in the affected namespace/network context. Set the approved endpoint in that shell (not on the workstation only):

``` bash
nslookup "$REDIS_HOST"
getent hosts "$REDIS_HOST"
```

Use tools available in the image. If DNS fails in the container but works on your workstation, investigate Kubernetes DNS, the workload resolver, and network policy. A diagnostic pod may have different labels, service account, sidecar or egress policy; account for this before concluding the application path is healthy.

------------------------------------------------------------------------

## 35. TCP from a Pod

``` bash
nc -vz -w 3 "$REDIS_HOST" "$REDIS_PORT"
```

Use an approved diagnostic image that contains network tools if they are not available. Do not permanently add binaries or broaden network policies just to run diagnostics. Test from the affected workload's effective network context.

------------------------------------------------------------------------

## 36. Redis Test from a Pod

Where redis-cli and approved credentials are available, use the same TLS mode and trust settings as the affected application. For a TLS password-authenticated database, first verify the certificate and endpoint (Section 16), then:

``` bash
redis-cli --tls --cacert "$REDIS_CA_CERT" \
  -h "$REDIS_HOST" -p "$REDIS_PORT" --askpass PING
```

Add --user and mTLS arguments when configured. Do not copy production passwords into a temporary pod, shell command, Kubernetes manifest, or ConfigMap. Use approved scoped diagnostic access. A successful CLI check from the same network context narrows investigation toward client settings but does not reproduce all application command permissions, connection reuse or workload behavior.

------------------------------------------------------------------------

# Hands-On Lab

## 37. Lab Goal

This lab verifies DNS, TCP, TLS, authentication, Redis protocol, client configuration, pool, timeout and retry behavior. Use a dedicated non-production database, scoped test identity and approved client network. Production inspection must be read-only and authorized; skip all write, deliberate authentication failure, wrong-port, timeout and pool-exhaustion exercises. Record exact Redis Software/database/client versions and the actual results; documentation review alone is not live acceptance.

------------------------------------------------------------------------

## 38. Lab Variables

Run the full lab in Bash on Linux/macOS or WSL on Windows. Use an approved redis-cli supporting --askpass, -e and --raw, OpenSSL with hostname-verification options, Python and redis-py, DNS and TCP tools. Configure the standard proxied TLS-enabled test database before proceeding.

``` bash
export REDIS_HOST="redis-test.example.internal"
export REDIS_PORT="12000"
export REDIS_USERNAME=""  # Named ACL user when required
export REDIS_CA_CERT="/path/to/trusted-database-ca.pem"
# Set both if mTLS is required; otherwise leave unset.
unset REDIS_CLIENT_CERT REDIS_CLIENT_KEY

# Enter a scoped lab password without placing it into shell history.
read -rsp "Redis lab password: " REDIS_PASSWORD
printf '\n'
export REDIS_PASSWORD
export REDISCLI_AUTH="$REDIS_PASSWORD"

TLS_ARGS=(-h "$REDIS_HOST" -p "$REDIS_PORT" --tls --cacert "$REDIS_CA_CERT")
OPENSSL_ARGS=(-connect "$REDIS_HOST:$REDIS_PORT" -servername "$REDIS_HOST" \
  -CAfile "$REDIS_CA_CERT" -verify_hostname "$REDIS_HOST" -verify_return_error)
if [[ -n "$REDIS_CLIENT_CERT" && -n "$REDIS_CLIENT_KEY" ]]; then
  TLS_ARGS+=(--cert "$REDIS_CLIENT_CERT" --key "$REDIS_CLIENT_KEY")
  OPENSSL_ARGS+=(-cert "$REDIS_CLIENT_CERT" -key "$REDIS_CLIENT_KEY")
fi
REDIS_ARGS=("${TLS_ARGS[@]}")
if [[ -n "$REDIS_USERNAME" ]]; then
  REDIS_ARGS+=(--user "$REDIS_USERNAME")
fi

redis_cli() {
  redis-cli -e --raw "${REDIS_ARGS[@]}" "$@"
}
verify_tls() {
  openssl s_client "${OPENSSL_ARGS[@]}" -showcerts </dev/null
}
```

If mTLS is required, set the approved certificate/key paths before constructing the argument arrays (replace the unset line with the corresponding exports). Ensure both are configured and protected. Record the endpoint, port and verified trust material before testing. The Bash and Python examples intentionally use TLS throughout; a plaintext-only isolated development database is outside this sequence. Clear secrets after the lab. For PowerShell network checks only:

``` powershell
$env:REDIS_HOST="redis-test.example.internal"
$env:REDIS_PORT="12000"
Resolve-DnsName $env:REDIS_HOST
Test-NetConnection $env:REDIS_HOST -Port $env:REDIS_PORT
```

Use WSL/Bash for the remaining examples or translate them using the organization-approved Windows client workflow.

------------------------------------------------------------------------

## 39. Lab 1 --- Resolve Endpoint

Linux:

``` bash
dig "$REDIS_HOST"
```

PowerShell:

``` powershell
Resolve-DnsName $env:REDIS_HOST
```

Record:

``` text
Resolved address:
DNS server:
Resolution successful: yes/no
```

------------------------------------------------------------------------

## 40. Lab 2 --- Test TCP

Linux:

``` bash
nc -vz "$REDIS_HOST" "$REDIS_PORT"
```

PowerShell:

``` powershell
Test-NetConnection $env:REDIS_HOST -Port $env:REDIS_PORT
```

Record:

``` text
TCP success:
Latency if available:
```

------------------------------------------------------------------------

## 41. Lab 3 --- Test Redis Protocol

Before sending any Redis credential, verify the certificate chain and endpoint:

``` bash
verify_tls && redis_cli PING
```

Expected: certificate verification succeeds and PING returns PONG (check exit codes). The connection helper consistently applies TLS and the optional username/mTLS settings; no plaintext fallback is used. PING is not proof that all required business commands are permitted.

------------------------------------------------------------------------

## 42. Lab 4 --- Inspect Client Connection

Open an authorized interactive connection to inspect the same client session:

``` bash
redis-cli "${REDIS_ARGS[@]}"
```

``` redis
CLIENT ID
CLIENT INFO
```

Exit with quit. CLIENT ID reports the current connection ID; do not assume IDs increase globally across active Redis Software proxies. CLIENT INFO requires engine support (introduced in Redis 6.2) and ACL permission. Record only sanitized details from your own connection. Never issue disruptive client-management commands against unrelated connections. A denied command may be expected under a least-privilege policy.

------------------------------------------------------------------------

## 43. Lab 5 --- Verify Read/Write

**Write exercise for the approved disposable test database only.** Generate a new run-specific namespace. Keep it and the result of key creation for cleanup.

``` bash
export LAB_WRITES_APPROVED=yes
RUN_ID="$(openssl rand -hex 16)"
[[ "$RUN_ID" =~ ^[0-9a-f]{32}$ ]] || { echo "Invalid run ID"; exit 1; }
export LAB_PREFIX="tutorial:chapter02:$RUN_ID"
CLI_KEY="$LAB_PREFIX:connection-test"
CLI_KEY_CREATED=no

if [[ "$LAB_WRITES_APPROVED" == yes ]]; then
  if result="$(redis_cli SET "$CLI_KEY" connected NX EX 300)" && [[ "$result" == OK ]]; then
    CLI_KEY_CREATED=yes
    redis_cli GET "$CLI_KEY"
    redis_cli TTL "$CLI_KEY"
  else
    echo "Creation not confirmed; stop and investigate" >&2
  fi
fi
```

Expected: connected and an expiring TTL from 0 to 300 before expiration. TTL -2 means absent; -1 means no expiration. On a nil response or timeout do not overwrite, rerun, or delete an unconfirmed key; investigate the exact test namespace. The local flag is not an authorization mechanism. Continue to the Python write lab only after successful creation in this isolated run.

------------------------------------------------------------------------

## 44. Lab 6 --- Validate TLS Certificate

Recheck the actual presented certificate with the same verified configuration:

``` bash
set -o pipefail
verify_tls && verify_tls | openssl x509 -noout -subject -issuer -dates -ext subjectAltName
```

Record the actual leaf subject, issuer, validity, hostname/SAN, TLS version and verify return code. Do not confuse the trust bundle's certificate dates with the leaf's dates. A successful PING alone does not establish certificate hostname validation.

------------------------------------------------------------------------

## 45. Lab 7 --- Connect with TLS

``` bash
verify_tls && redis_cli PING
```

Expected: verified TLS connection and PONG. Because the helper includes approved TLS, credentials and optional client identity, there is no unencrypted intermediate connection.

------------------------------------------------------------------------

## 46. Lab 8 --- Python Client

Run the Python client from Section 29 using the same environment, and require a successful PING. This additional write/read test is optional, only for the approved disposable lab and unique run namespace from Section 43.

``` python
import os
import re
from chapter02_client import build_client

prefix = os.environ.get("LAB_PREFIX", "")
if (
    os.environ.get("LAB_WRITES_APPROVED") != "yes"
    or not re.fullmatch(r"tutorial:chapter02:[0-9a-f]{32}", prefix)
):
    raise RuntimeError("Isolated write exercise not approved")

key = f"{prefix}:python"
created = False
with build_client() as client:
    print("PING:", client.ping())
    try:
        created = client.set(key, "working", nx=True, ex=300) is True
        if not created:
            raise RuntimeError("Key creation not confirmed; stop")
        print("GET:", client.get(key))
        print("TTL:", client.ttl(key))
    finally:
        if created:
            client.delete(key)
            if client.exists(key):
                raise RuntimeError("Cleanup not verified")
```

Expected: PING: True, GET: working, and an expiring TTL; then the confirmed test key is deleted. A failed/ambiguous creation is never blindly retried or deleted. If any write or cleanup times out, reconcile the exact key using the retained run prefix before taking further action. No production credentials or real application data should be used.

------------------------------------------------------------------------

## 47. Failure Injection 1 --- Bad DNS

In the isolated lab, query the reserved invalid domain without sending credentials:

``` bash
nslookup redis-does-not-exist.invalid
```

Expected: no valid DNS answer (normally NXDOMAIN). If DNS fails, the client cannot establish the expected connection; this is not evidence of a shard failure. If an unexpected address is returned, stop and investigate DNS policy; do not connect or send credentials.

------------------------------------------------------------------------

## 48. Failure Injection 2 --- Wrong Port

On the approved non-production host, identify a known unused test port before the check.

``` bash
read -rp "Known unused test port: " UNUSED_PORT
nc -vz -w 3 "$REDIS_HOST" "$UNUSED_PORT"
```

Expected: connection refused or timeout. A successful connection indicates an unexpected listener; stop and do not send any Redis credentials to it. Locate the network layer rather than assuming Redis is down.

------------------------------------------------------------------------

## 49. Failure Injection 3 --- Wrong Password

Only use a disposable test identity after approval for one failed authentication attempt; check lockout and rate-limit policy and skip if it could affect others. Ensure the correct host, port and TLS identity have been verified.

``` bash
redis-cli -e "${REDIS_ARGS[@]}" --askpass PING
```

Enter one intentionally incorrect test password at the masked prompt. Expect an authentication error. The askpass option overrides REDISCLI_AUTH without mutating the valid saved test credential. Then verify the original connection using redis_cli PING. Stop if it fails; do not retry repeatedly.

------------------------------------------------------------------------

## 50. Failure Injection 4 --- Wrong Username

If ACL users are enabled, and one negative authentication attempt is approved for a disposable identity, confirm the endpoint and TLS identity first. Choose a known nonexistent lab username and a disposable test password, never a production secret.

``` bash
redis-cli -e "${TLS_ARGS[@]}" --user "chapter02-nonexistent-lab-user" \
  --askpass PING
```

Expected: authentication failure. Many authentication messages do not distinguish incorrect username from password; derive the cause from configuration and approved evidence, not the text alone. Do not alter the original username/password environment. Verify the correct connection once with redis_cli PING, or stop and investigate.

------------------------------------------------------------------------

## 51. Failure Injection 5 --- Certificate Trust Failure

Use a readable, intentionally unrelated CA certificate in the lab without sending Redis credentials. Set WRONG_CA_CERT to an approved unrelated trust file; do not edit the trusted configuration.

``` bash
openssl s_client -connect "$REDIS_HOST:$REDIS_PORT" \
  -servername "$REDIS_HOST" -CAfile "$WRONG_CA_CERT" \
  -verify_hostname "$REDIS_HOST" -verify_return_error </dev/null
```

Expected: a certificate-verification error and nonzero exit status. If mutual TLS is required, include the approved test client certificate/key flags to isolate the server trust failure. If verification unexpectedly succeeds, the alternate CA may also be trusted or relevant; stop and inspect the trust configuration. Verify the correct settings using verify_tls. Never bypass verification.

------------------------------------------------------------------------

## 52. Failure Injection 6 --- Timeout

Use a confirmed unreachable test address and port approved for the lab. Do not change a production firewall, send secrets or target an arbitrary third party. This example tests a socket connect timeout without Redis authentication.

``` bash
read -rp "Approved unreachable test host: " TEST_HOST
read -rp "Approved test port: " TEST_PORT
time nc -vz -w 1 "$TEST_HOST" "$TEST_PORT"
```

Expected: failure, possibly immediate if the host/port is rejected instead of silently dropping packets. An elapsed time near one second is expected only for a timeout-like network path; DNS and platform-specific behavior may add delay. Inspect the test client's bounded socket_connect_timeout in the context of its full latency budget rather than assuming it is a complete request deadline.

------------------------------------------------------------------------

## 53. Failure Injection 7 --- Pool Exhaustion

Use a development database and the standard proxied TLS configuration from Section 29. This controlled exercise reserves the pool's sole connection instead of generating an uncontrolled load.

``` python
import time
import redis
from redis.exceptions import ConnectionError
from chapter02_client import connection_options

pool = redis.BlockingConnectionPool(
    connection_class=redis.SSLConnection,
    max_connections=1,
    timeout=0.2,
    **connection_options(),
)
client = redis.Redis(connection_pool=pool)
try:
    held = pool.get_connection()
    try:
        start = time.monotonic()
        try:
            client.ping()
        except ConnectionError as exc:
            print(type(exc).__name__, round(time.monotonic() - start, 3))
        else:
            raise AssertionError("Expected pool acquisition failure")
    finally:
        pool.release(held)
    print("Recovered:", client.ping())
finally:
    client.close()
    pool.disconnect()
```

Expected: a pool acquisition error after roughly 0.2 seconds, followed by Recovered: True when the connection is released. The exact duration is scheduling-dependent. If initial acquisition fails, diagnose connectivity instead; the exercise requires a working test connection. This is a client-side exhaustion test, not a Redis load benchmark.

------------------------------------------------------------------------

# Troubleshooting Decision Tree

## 54. Layer 1 --- DNS

From the affected network context, run:

``` bash
dig "$REDIS_HOST"
```

Compare the result with the expected endpoint addresses. On failure, diagnose DNS resolver configuration, network policy and private/public DNS. On success, continue to TCP; DNS resolution alone does not prove the Redis service is reachable.

------------------------------------------------------------------------

## 55. Layer 2 --- TCP

Run:

``` bash
nc -vz -w 3 "$REDIS_HOST" "$REDIS_PORT"
```

On failure, check routing, firewall, security group, NetworkPolicy, the confirmed endpoint/port and proxy listener availability. On success, continue to TLS. Do not send credentials until the endpoint identity is verified.

------------------------------------------------------------------------

## 56. Layer 3 --- TLS

Use the certificate and hostname-verification command described in Section 16 (or the verified lab helper):

``` bash
verify_tls
```

Investigate expired certificates, trust chain failure, SAN mismatch, TLS protocol/cipher mismatch or required client certificate. Do not accept a handshake merely because a certificate is printed. Require successful verification, then continue to authentication.

------------------------------------------------------------------------

## 57. Layer 4 --- Authentication

After verifying the certificate and endpoint identity, run the approved TLS/credential configuration's read-only connectivity check:

``` bash
redis_cli PING
```

Investigate wrong username or password, disabled identity, unsupported authentication method, credential rotation and TLS client-certificate requirements. Avoid retrying authentication failures repeatedly.

------------------------------------------------------------------------

## 58. Layer 5 --- Authorization

A client may authenticate successfully but still lack permission for a
command.

Example:

``` text
AUTH succeeds
permitted GET succeeds
unapproved command fails
```

This may be correct least-privilege behavior. Distinguish NOPERM from authentication errors, unsupported commands and product-specific command restrictions. Review the actual documented command compatibility and assigned ACL rather than granting broad privileges.

Do not grant broad privileges simply to eliminate an expected
authorization error.

------------------------------------------------------------------------

## 59. Layer 6 --- Application Client

If:

``` text
redis-cli works from same host/pod
application fails
```

investigate:

``` text
client URI
TLS settings
CA path
username
password source
connection pool
timeouts
retry configuration
library version
DNS caching
application thread exhaustion
```

------------------------------------------------------------------------

# Common Production Failures

## 60. Connection Refused

Usually indicates:

``` text
host reachable
but no listener / rejected port
```

Check:

-   endpoint
-   port
-   proxy/database state
-   network translation
-   service configuration

------------------------------------------------------------------------

## 61. Connection Timeout

Potential causes:

``` text
routing
firewall drop
security policy
network congestion
unreachable endpoint
client timeout too aggressive
```

A timeout is not automatically a Redis CPU problem.

------------------------------------------------------------------------

## 62. Authentication Error

Check:

``` text
username
password
user status
secret version
secret rotation
ACL
authentication method
```

Correlate with recent credential rotations.

------------------------------------------------------------------------

## 63. TLS Handshake Error

Check:

``` text
CA
certificate expiration
hostname
client certificate
private key
TLS version
cipher compatibility
```

Inspect with OpenSSL before changing Redis.

------------------------------------------------------------------------

## 64. Intermittent Connection Failures

Investigate:

``` text
connection pool exhaustion
network instability
DNS
proxy/endpoint behavior
client retry storm
autoscaling
NAT/SNAT exhaustion
TLS reconnect churn
application deployment
node/failover events
```

Capture timestamps.

Intermittent failures are difficult to diagnose without correlation.

------------------------------------------------------------------------

## 65. Too Many Connections

Calculate:

``` text
application instances
× workers
× pool maximum
```

Then add deployment overlap.

Example:

``` text
200 pods
× 1 process-local pool per pod
× 40 maximum connections per pool
=
8,000 potential connections
```

During rolling deployment:

``` text
old pods + new pods
```

may temporarily increase that substantially (for example 250 pods at peak × 40 = 10,000 possible connections). Add other services, workers and reserved capacity; enforce a measured budget.

Connection budgets must account for deployment behavior.

------------------------------------------------------------------------

## 66. Retry Storm

Symptoms:

``` text
Redis latency increases
application timeout increases
retry count spikes
connection count rises
Redis traffic rises
```

Mitigation principles:

``` text
bounded retry
backoff
jitter
circuit breaking
load shedding
source fallback control
```

Never configure infinite immediate retries.

------------------------------------------------------------------------

# Operational Runbook

## 67. Runbook --- Redis Connection Failure

Capture first:

``` text
Timestamp:
Application:
Environment:
Database:
Endpoint:
Port:
TLS:
Error:
Affected percentage:
Recent deployment:
Recent credential rotation:
```

Then execute:

``` text
1. Resolve endpoint DNS.
2. Test TCP port.
3. Inspect TLS handshake.
4. Validate certificate dates.
5. Test redis-cli from affected client network.
6. Validate username/password or certificate.
7. Run PING.
8. Run a permitted read operation.
9. Compare application client settings.
10. Inspect pool usage.
11. Inspect client timeouts.
12. Inspect retries.
13. Check Redis Enterprise database health.
14. Check proxy/endpoint health.
15. Check node/shard events.
16. Correlate application and platform timelines.
17. Apply the smallest evidence-based remediation.
18. Validate recovery.
```

------------------------------------------------------------------------

## 68. Runbook --- TLS Failure

``` text
1. Record endpoint and port.
2. Run the verified OpenSSL procedure (trusted CA, expected hostname, fail on verification error).
3. Capture certificate subject.
4. Capture issuer.
5. Check notBefore/notAfter.
6. Check hostname/SAN match.
7. Check trusted CA.
8. Check required client certificate.
9. Check private-key pairing.
10. Check TLS protocol compatibility.
11. Check recent certificate rotation.
12. Test redis-cli with verified TLS and scoped credentials.
13. Recycle a controlled test connection.
14. Validate new connections.
15. Do not rely on old pooled connections.
```

------------------------------------------------------------------------

## 69. Runbook --- Application Fails but `redis-cli` Works

``` text
1. Run redis-cli from the same application host/pod.
2. Confirm endpoint and port match application config.
3. Confirm TLS mode.
4. Confirm CA/certificate path.
5. Confirm username.
6. Confirm secret version.
7. Inspect connection URI.
8. Inspect connection pool.
9. Inspect connect timeout.
10. Inspect command timeout.
11. Inspect retry configuration.
12. Inspect client-library version.
13. Inspect application logs.
14. Test a minimal client program.
15. Compare minimal client with application configuration.
```

------------------------------------------------------------------------

# Production Design Guidance

## 70. Separate Secrets from Configuration

Configuration:

``` text
host
port
TLS enabled
pool size
timeouts
```

Secrets:

``` text
password
private key
client certificate private-key material
```

Use the organization's approved secret store.

For Kubernetes, avoid placing passwords directly into ordinary
ConfigMaps.

------------------------------------------------------------------------

## 71. Set Explicit Timeouts

Production clients should generally avoid unbounded waits.

Define:

``` text
connect timeout
command/socket timeout
pool wait behavior
```

according to the application's latency budget.

Document the rationale.

------------------------------------------------------------------------

## 72. Bound Connection Pools

Do not use:

``` text
unlimited connections
```

as a substitute for capacity planning.

Track:

``` text
connections per process
processes per pod
pods per service
services per database
deployment overlap
```

------------------------------------------------------------------------

## 73. Bound Retries

Recommended properties:

``` text
finite count
exponential backoff
jitter
transient errors only
observability
```

The retry budget must fit inside the application's total request latency budget. Derive it from pool acquisition, connection establishment, expected command latency, backoff and attempts; measure actual tail behavior. A hard service deadline requires application-level cancellation/deadline handling. Reserve retries for demonstrably safe operations and avoid amplifying load on the source database.

------------------------------------------------------------------------

## 74. Monitor Client-Side Metrics

Redis server metrics alone are insufficient.

Applications should expose where possible:

``` text
connection attempts
connection failures
pool utilization
pool wait
timeouts
retries
command latency
errors by type
```

This allows teams to distinguish:

``` text
server problem
```

from:

``` text
client problem
```

------------------------------------------------------------------------

## 75. Certificate Monitoring

Track certificate expiration before it becomes an incident.

Monitor:

``` text
server/proxy certificate
client certificates
trusted CA lifecycle
API certificate
```

Alert sufficiently ahead of expiration to allow controlled rotation.

------------------------------------------------------------------------

# Acceptance Lab

## 76. Connectivity Matrix

Record actual evidence; do not pre-populate Pass before live execution.

| Test | Result / evidence |
| --- | --- |
| DNS resolves to expected endpoint | Pending |
| TCP port reachable | Pending |
| TLS certificate chain and hostname verify | Pending |
| Authentication succeeds | Pending |
| PING returns PONG | Pending |
| Isolated SET/GET/TTL and cleanup | Pending |
| Python client and TLS settings | Pending |
| Pool capacity and wait configured | Pending |
| Connect/socket timeout configured | Pending |
| Retry policy bounded and retry-safe | Pending |
| Kubernetes path if applicable | Pending |

Record timestamp, product/database/client versions, authorized scope and sanitized logs for every actual execution.

------------------------------------------------------------------------

## 77. Failure Matrix

Record actual behavior rather than assuming all errors reveal a unique root cause.

| Failure | Expected layer | Observed evidence |
| --- | --- | --- |
| Invalid hostname | DNS | Pending |
| Wrong port | TCP/network | Pending |
| Wrong CA or expired certificate | TLS | Pending |
| Wrong username/password | Authentication | Pending |
| Denied, supported command | Authorization | Pending |
| Tiny pool exhausted | Application client | Pending |
| Unreachable endpoint | Network/timeout | Pending |

Skip any disallowed failure injection and document why. Certificate expiry should be exercised through an isolated fixture or evidence, never by changing a shared certificate.

------------------------------------------------------------------------

## 78. Cleanup

Only delete the CLI key confirmed as created during Section 43, in the same disposable database and namespace. Python cleanup is handled in Section 46; reconcile any ambiguous outcome manually against the exact run-specific key. Do not automatically delete unknown or pre-existing keys.

``` bash
if [[ "$LAB_WRITES_APPROVED" == yes && "$CLI_KEY_CREATED" == yes \
  && "$LAB_PREFIX" =~ ^tutorial:chapter02:[0-9a-f]{32}$ \
  && "$CLI_KEY" == "$LAB_PREFIX:connection-test" ]]; then
  redis_cli DEL "$CLI_KEY"
  redis_cli EXISTS "$CLI_KEY"
fi
unset REDISCLI_AUTH REDIS_PASSWORD LAB_WRITES_APPROVED
unset -f redis_cli verify_tls
```

Expected after a successful cleanup: the EXISTS result is 0. If a key already expired the DEL result may be 0. If a command fails, preserve the run prefix and resolve the exact key safely, without broad deletion. Do not remove shared certificates, private keys or application secrets. Close the lab shell and remove temporary test secret environment variables after verification; PowerShell users may clear theirs with:

``` powershell
Remove-Item Env:REDISCLI_AUTH -ErrorAction SilentlyContinue
Remove-Item Env:REDIS_PASSWORD -ErrorAction SilentlyContinue
```

------------------------------------------------------------------------

## 79. Validation Questions

You should be able to answer:

1.  What is the Redis Enterprise database endpoint?
2.  Why should applications avoid connecting directly to a shard?
3.  What does successful DNS resolution prove?
4.  What does successful TCP connectivity prove?
5.  What does `PING` prove?
6.  What is the difference between `redis://` and `rediss://`?
7.  What does a CA certificate validate?
8.  What additional authentication does mTLS provide?
9.  Why is `--insecure` dangerous as a permanent configuration?
10. Why can old pooled connections hide a TLS configuration problem?
11. Why should production applications use connection pools?
12. How do you calculate a connection budget?
13. What is the difference between connect timeout and socket timeout?
14. Why can retries make an incident worse?
15. Why can retrying a timed-out non-idempotent operation be dangerous?
16. How do you distinguish an application client problem from a Redis
    platform problem?
17. Why should client-side connection metrics be monitored?
18. Why must certificate expiration be monitored?

------------------------------------------------------------------------

## 80. Completion Checklist

-   [ ] Database endpoint identified.
-   [ ] DNS verified.
-   [ ] TCP connectivity verified.
-   [ ] `redis-cli` installed/tested.
-   [ ] Authentication tested.
-   [ ] TLS tested where applicable.
-   [ ] Certificate inspected.
-   [ ] `PING` successful.
-   [ ] Test read/write successful.
-   [ ] Python client tested.
-   [ ] Connection pool understood.
-   [ ] Pool capacity calculated.
-   [ ] Connect timeout configured.
-   [ ] Socket timeout configured.
-   [ ] Retry behavior understood.
-   [ ] Retry storm risk understood.
-   [ ] Kubernetes path tested where applicable.
-   [ ] DNS failure reproduced.
-   [ ] Wrong-port failure reproduced.
-   [ ] Authentication failure reproduced only when approved for a disposable identity, or explicitly deferred.
-   [ ] TLS trust failure reproduced where applicable.
-   [ ] Connection troubleshooting runbook understood.
-   [ ] Confirmed tutorial keys cleaned up, ambiguous outcomes reconciled, secrets cleared.
-   [ ] Actual versions, results, timestamps and deferred tests documented.

------------------------------------------------------------------------

## 81. Key Takeaways

1.  Redis connectivity is a multi-layer path, not a single Redis check.
2.  Always start with the database endpoint and correct port.
3.  Test DNS, TCP, TLS, authentication, and Redis separately.
4.  `redis-cli` is essential for separating application failures from
    platform failures.
5.  Production TLS should validate certificates rather than disable
    verification.
6.  mTLS authenticates the client as well as the server.
7.  Connection pooling improves efficiency but must be bounded.
8.  Timeouts should match application latency objectives.
9.  Retries require limits, backoff, and jitter.
10. A timeout does not prove a command was never executed.
11. Kubernetes DNS and network policy can break Redis connectivity while
    Redis remains healthy.
12. Client-side telemetry is as important as Redis server telemetry
    during connection incidents.

------------------------------------------------------------------------

## 82. References

The following official references support this documentation review. Select the documentation version matching your deployed Redis Software and client release before performing environment-specific changes.

- [Redis Software — connect to a database](https://redis.io/docs/latest/operate/rs/databases/connect/)
- [Redis Software — test client connection](https://redis.io/docs/latest/operate/rs/databases/connect/test-client-connectivity/)
- [Redis Software — redis-cli](https://redis.io/docs/latest/operate/rs/references/cli-utilities/redis-cli/)
- [Redis CLI — command-line usage](https://redis.io/docs/latest/develop/tools/cli/)
- [Redis Software — enable TLS and mutual TLS](https://redis.io/docs/latest/operate/rs/security/encryption/tls/enable-tls/)
- [Redis Software — management API certificate authentication](https://redis.io/docs/latest/operate/rs/security/certificates/certificate-based-authentication/)
- [Redis Software — OSS Cluster API](https://redis.io/docs/latest/operate/rs/clusters/optimize/oss-cluster-api/)
- [CLIENT ID compatibility](https://redis.io/docs/latest/commands/client-id/)
- [CLIENT INFO compatibility](https://redis.io/docs/latest/commands/client-info/)
- [Redis-py production usage](https://redis.io/docs/latest/develop/clients/redis-py/produsage/)
- [Redis-py 6.4.0 connection API](https://redis.readthedocs.io/en/v6.4.0/connections.html)
- [Redis-py 6.4.0 connection pool implementation](https://redis.readthedocs.io/en/v6.4.0/_modules/redis/connection.html)
- [Redis-py 6.4.0 Retry](https://redis.readthedocs.io/en/v6.4.0/retry.html)
- [Redis-py 6.4.0 backoff strategies](https://redis.readthedocs.io/en/v6.4.0/backoff.html)
- [OpenSSL s_client](https://docs.openssl.org/3.5/man1/openssl-s_client/)
- [OpenSSL x509](https://docs.openssl.org/3.5/man1/openssl-x509/)
- [Kubernetes NetworkPolicy](https://kubernetes.io/docs/concepts/services-networking/network-policies/)

**Acceptance status:** Documentation reviewed; live Enterprise connectivity, TLS/ACL behavior, client library execution, Kubernetes networking, timeout and pool tests remain pending.

------------------------------------------------------------------------

## Next Chapter

[Chapter 03 — Redis Data Types, Key Design & Memory-Aware Data Modeling](03-redis-data-types-key-design-memory-aware-data-modeling.md)

Chapter 03 will cover:

-   strings
-   hashes
-   lists
-   sets
-   sorted sets
-   streams overview
-   key naming
-   TTL design
-   memory implications
-   large keys
-   hot keys
-   object inspection
-   keyspace analysis
-   hands-on modeling lab
-   production design review
