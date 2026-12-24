# Chapter 09 — Redis Enterprise Administration Interfaces: UI, `rladmin` & REST API

[← Previous · 08](08-replication-architecture-primary-replica-behavior.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 10 →](10-architecture-inspection-foundation-acceptance-lab.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 1 — Foundations & Architecture\
**Level:** Foundation → Production Administration\
**Audience:** Redis Administrators, SREs, DBREs, Platform Engineers,
Automation Engineers\
**Lab type:** Cluster inspection, database/node/shard/proxy
administration, REST API exploration, secure credential handling,
failure scenarios (tabletop), automation design, and production runbooks\
**Review scope (2026-12-22):** Self-managed Redis Software, standard database mode; exact platform/database engine release, deployment and permission model must be verified. This chapter uses offline review and optional approved read-only management inspection. No live administration/API changes or failure injection are required.

------------------------------------------------------------------------

## 1. Objective

Redis Enterprise / Redis Software provides multiple administration
interfaces.

The three most important operational interfaces are:

``` text
Cluster Manager UI
rladmin
REST API
```

Each serves a different purpose.

A production operator should know:

``` text
which interface to use
which operations are read-only
which operations can change production
how authentication is handled
how to inspect cluster topology
how to inspect databases
how to inspect nodes/shards/proxies
how to automate safely
how to validate changes
how to preserve auditability
```

This chapter focuses on administration rather than application Redis
commands.

By the end, you should be able to:

-   Explain the purpose of Cluster Manager.
-   Use `rladmin` for operational inspection.
-   Understand the Redis Enterprise REST API model.
-   Distinguish data-plane commands from management-plane operations.
-   Build a read-only inspection workflow.
-   Secure administrative credentials.
-   Inspect cluster, database, node, shard, and proxy state.
-   Parse REST API responses.
-   Handle API failures safely.
-   Design idempotent automation.
-   Prevent configuration drift.
-   Build pre-change and post-change validation.
-   Create administration runbooks.

------------------------------------------------------------------------

# Part 1 --- Management Plane vs Data Plane

## 2. Data Plane

Application clients normally interact with Redis through the database
endpoint.

Examples:

``` text
GET key
SET key value
HGET hash field
ZADD leaderboard 100 user1
```

Conceptually:

``` text
Application
   |
   v
Database Endpoint
   |
   v
Redis Data
```

This is the data path.

These Redis commands are illustrative, not runnable lab instructions. The database endpoint uses Redis protocol, database authentication/ACL and TLS where configured. SET and ZADD modify data; even a read-only management role does not authorize application key access. See [Chapter 02](02-connecting-to-redis-enterprise-clients-endpoints-tls-connection-management.md) and [Chapter 04](04-redis-commands-command-semantics-safe-operations.md).

------------------------------------------------------------------------

## 3. Management Plane

Administration operations manage the Redis Enterprise platform.

Examples:

``` text
inspect cluster
inspect database
inspect nodes
inspect shards
change database configuration
manage cluster resources
review alerts
perform maintenance
```

Conceptually:

``` text
Administrator / Automation
        |
        v
Management Interface
        |
        +-- Cluster
        +-- Databases
        +-- Nodes
        +-- Shards
        +-- Proxies
```

The management plane exposes the cluster manager UI, authenticated HTTPS API and node-local administrative CLI on self-managed installations. Distinguish cluster/platform version, database engine version and supported API capabilities. Data-plane PING or one healthy endpoint does not establish management health or cluster quorum; vice versa, an unavailable management service does not by itself prove all shard traffic has stopped.

------------------------------------------------------------------------

## 4. Keep the Two Separate

Separate application database credentials/Redis ACL users from cluster-management identities and node OS privileges. Use a named read-only management identity for inventory and separately governed roles for changing resources. Never reuse an application password as administrative authentication, or assume a management user can connect to Redis data.

| Management role (examples) | Typical intended use |
| --- | --- |
| DB Viewer (db_viewer) | Read permitted database configuration |
| Cluster Viewer (cluster_viewer) | Read permitted cluster/database inventory |
| DB Member (db_member) | Database administration only where approved |
| Cluster Member (cluster_member) | Broader cluster/database changes |
| User Manager (user_manager) | User-management responsibilities |
| Admin (admin) | Full cluster control; restrict tightly |
| None | No management access |

Verify permissions for each resource in the exact [REST API permissions reference](https://redis.io/docs/latest/operate/rs/references/rest-api/permissions/) and UI role matrix. Do not infer per-database isolation solely from the role name: inspect actual scope and applicable release. An authorized node OS account in the redislabs group can access powerful rladmin commands; it is not equivalent to an API viewer and should have a separately controlled privileged-access path. Use approved network restrictions, auditing and credential rotation.

------------------------------------------------------------------------

# Part 2 --- Cluster Manager UI

## 5. Purpose

The Cluster Manager UI provides a graphical administration interface.

Typical areas include:

``` text
cluster health
databases
nodes
alerts
configuration
security
metrics
maintenance
```

Exact navigation and labels vary by Redis Enterprise / Redis Software
release.

The web UI normally listens on HTTPS port 8443 (configurable), while the secure REST API defaults to 9443. Use the approved FQDN/port and verify the server certificate chain and hostname; do not accept an unexplained browser certificate warning or use a data endpoint port for management. Labels and features can vary by release, roles and deployment.

------------------------------------------------------------------------

## 6. When the UI Is Useful

The UI is particularly useful for:

``` text
visual inspection
learning topology
reviewing configuration
incident triage
one-time approved changes
checking alerts
reviewing database status
```

It is often the easiest interface for humans to understand current
state.

In incidents, compare the database, node, shard and endpoint views with app telemetry. Check the timestamp of displayed metrics and any active maintenance/action. Never make an unreviewed change simply because the UI offers an Edit button.

------------------------------------------------------------------------

## 7. UI Limitations for Automation

A graphical interface is not ideal for repeatable infrastructure
automation.

Avoid operational processes that require:

``` text
human clicks
manual screenshots
copy/paste values
```

for every deployment.

For repeatable workflows, use supported APIs and automation with
appropriate controls.

Use documented API resources rather than scraping UI or assuming CLI output is machine-stable. Where a feature exists only in a supported operator interface, document and audit that manual step rather than automating private endpoints.

------------------------------------------------------------------------

# Part 3 --- `rladmin`

## 8. What Is `rladmin`?

rladmin is the privileged node-local administration utility for Redis Software (normally under /opt/redislabs/bin). Sign in to an authorized cluster node using the approved OS-access workflow; product documentation specifies membership in the redislabs group. It supports inspection as well as state-changing commands (tune, migrate, failover, recover, restart, placement, node, upgrade, etc.). Do not assume a viewer-only UI role restricts an OS login. Do not run an unrestricted shell or install the cluster utility on an arbitrary application host.

Start with the supported read-only status command or command help. The interactive rladmin shell accepts subcommands without the rladmin prefix; all examples here use the normal Bash invocation.

------------------------------------------------------------------------

## 9. `rladmin status`

On an authorized test management node:

``` bash
rladmin status
```

Interpret the returned cluster/node/database/shard/endpoint status tables available on the installed release. Record database UID (db:<id>), node UID, shard UID (redis:<id>), role (master/slave are primary/replica), slot ranges, status and placement. Use `rladmin status databases`, `rladmin status nodes`, `rladmin status shards` and `rladmin status endpoints` for targeted views. Use documented filters and avoid parsing human-aligned text as a stable JSON schema. Status does not prove application SLA, synchronization or future eligibility.

------------------------------------------------------------------------

## 10. Information Commands

Supported inspection commands include:

``` bash
rladmin info cluster
rladmin info db
rladmin info node
rladmin info proxy all
```

The info subcommand reports configuration, not a complete real-time health report. For a selected database use `rladmin info db db:<id>`; node and proxy info accept their numeric IDs. Use `rladmin status shards` rather than the invalid `rladmin info shard`, and `rladmin status endpoints` for endpoint binding/availability. Use `rladmin info metrics` only if the deployed release exposes the v2 metrics engine. Do not capture or publish unfiltered CLI output; it may disclose internal addresses or sensitive settings. See [rladmin info](https://redis.io/docs/latest/operate/rs/references/cli-utilities/rladmin/info/) and [status](https://redis.io/docs/latest/operate/rs/references/cli-utilities/rladmin/status/).

------------------------------------------------------------------------

# Part 4 --- Safe CLI Workflow

## 11. Start Read-Only

Start with current UI/status and the documented read-only GET resources. Confirm cluster identity, approved UID and role before inspecting. For a narrow target prefer filtered status and single-resource API requests; cluster-wide inventory requires explicit scope and permissions. Avoid even read-only heavy scans, verbose logs or unnecessary repeated API calls during an incident. No mutation commands are executed anywhere in this chapter.

------------------------------------------------------------------------

## 12. Capture Before Change

Before any approved administrative modification capture:

``` text
timestamp
cluster state
database state
node state
shard state
replication state
endpoint health
latency
error rate
current configuration
```

This is your rollback and comparison baseline.

Record the approved change ID, cluster identity, database numeric UID and name, version, action/task IDs, capacity/failure-domain constraints, active operations, backup/restore evidence, and application SLOs. Before-state helps compare and plan compensation; it is not a guaranteed reversible configuration. Features such as resharding or rack-awareness changes can have irreversible limitations. Use a product-supported recovery/migration contingency instead of blindly replaying old configuration.

------------------------------------------------------------------------

# Part 5 --- REST API

## 13. Why the REST API Matters

The REST API enables:

``` text
automation
inventory
configuration inspection
monitoring integration
drift detection
controlled administrative workflows
```

It is the primary conceptual bridge between manual administration and
platform engineering.

Versioned REST resources expose status and configuration objects, plus asynchronous action tracking for supported changes. Different endpoints have different permissions and response contracts. Automations should use HTTPS, explicit resource IDs, input/output validation, limited concurrency, and a distinct read-only identity for discovery.

------------------------------------------------------------------------

## 14. API Endpoint

Default management interfaces:

| Interface | Default transport/port | Identity |
| --- | --- | --- |
| Cluster Manager UI | HTTPS 8443 | Approved management user |
| REST API | HTTPS 9443 | Management Basic Auth or certificate-based authentication if supported/configured |
| Data endpoint | Redis protocol, database-specific port | Database ACL/credentials, TLS as configured |
| rladmin | Local cluster-node CLI through controlled OS access | Authorized OS account |

Port numbers are configurable. Redis Software also documents an insecure API port (8080 by default); do not use it in this tutorial. Confirm the exact approved management hostname and port with the owner and validate hostname/certificate. REST paths typically begin with /v1; some resources have a /v2 version with different semantics, not a universal API-version switch.

------------------------------------------------------------------------

# Part 6 --- REST Resources

## 15. Common Resource Categories

Documented read-only resources for this chapter:

| Resource | Interpretation |
| --- | --- |
| GET /v1/cluster | Cluster configuration/identity (not proof of quorum) |
| GET /v1/bdbs?fields=uid,name | Minimal database inventory |
| GET /v1/bdbs/{uid} | One database object; documented fields query can restrict response |
| GET /v1/nodes | Node inventory/configuration |
| GET /v1/shards | Shards across cluster; locally filter by confirmed BDB UID |
| GET /v1/proxies | Proxy configuration |
| GET /v1/actions/{uid} or /v2/actions/{uid} | Supported asynchronous action status; select version by request type and release |

The management REST API uses numeric database/node/shard UIDs (some fields return strings). CLI-friendly prefixes like db:17 or redis:9 are not REST path IDs. Validate object shape, permission, response freshness and identity. Do not assume arbitrary query filters are supported. Never directly request private/internal endpoints, certificate/key inventory or unneeded credential-bearing fields.

------------------------------------------------------------------------

## 16. Cluster Resource

After configuring the TLS GET-only helper from [Chapter 05, Section 54](05-redis-enterprise-databases-endpoints-configuration.md#54-api-safety), use `api_inspect cluster` (Section 54 of this chapter). Its allowlisted name and rack_aware fields reduce exposure, while the cluster status and actual membership require supported UI/status/metrics. Confirm the returned identity with the approved inventory before any further calls. Cluster-wide resources and the raw JSON are internal; never dump the entire response into a terminal capture or ticket.

------------------------------------------------------------------------

## 17. Database Resources

GET /v1/bdbs supports a field-selection query; inventory uses only uid,name. For detailed inspection use GET /v1/bdbs/{uid}, with documented field selection or the strict projection in the Chapter 05 helper. BDB memory_size is bytes and includes replica quotas when applicable; shards_count represents primary shard count. The replication field is desired local replication configuration, not actual replica health. Validate exact UID and name against the inventory; missing/null values remain unknown.

------------------------------------------------------------------------

## 18. Node Resources

Use GET /v1/nodes via `api_inspect nodes` to project basic identity/status/count information. Check whether node fields are available in the release, and compare with the node status table, quorum-only eligibility, real failure-domain metadata, provisional RAM and node utilization. A process count is not primary-shard count or capacity proof.

------------------------------------------------------------------------

## 19. Shard Resources

GET /v1/shards returns cluster-wide rows; the helper filters on BDB UID and projects UID, role, node UID, assigned slots, detailed status and report timestamp. Pair by stable slot range plus database UID, not adjacent shard IDs. Master/slave are primary/replica. For current sync and progress, follow [Chapter 08](08-replication-architecture-primary-replica-behavior.md). Do not output raw nested redis_info or secret-bearing data; add extra_info_keys only when explicitly needed and supported.

------------------------------------------------------------------------

## 20. Proxy Resources

GET /v1/proxies returns proxy objects; GET /v1/proxies/{uid} selects one. Use `api_inspect proxies` for the narrow UID/thread projection. Correlate the proxy/node association with endpoint status and bindings, then inspect monitored connection and thread utilization. Thread configuration alone is not proxy health, endpoint reachability or proof that a specific database uses the proxy.

------------------------------------------------------------------------

# Part 7 --- Secure Authentication

## 21. Avoid Credentials in Command History

The lab uses username-only curl Basic Auth prompting (curl --user "$API_USER", with no colon/password on the command line) inside the existing Chapter 05 helper. The password is entered interactively and not stored in a shell variable, history or command argument. Do not place passwords in URLs, scripts, command lines, .curlrc, CI variables printed in logs, screenshots or recorded terminals. Disable shell xtrace before requesting credentials. Username, role and management topology are still internal operational data.

Unattended automation should use approved secret retrieval and a supported authentication mechanism, with secure in-memory handling or tightly protected ephemeral credential material, not copy/pasted interactive commands.

------------------------------------------------------------------------

## 22. Environment Variables

Use environment variables only for non-secret connection configuration (approved API hostname, secure port, trusted CA file path) as configured in Chapter 05. Credential environment variables can be exposed to child processes, debugging, dumps, CI logs or privileged users, and expanding one into --user username:password still puts the password in the command arguments. The interactive example deliberately does not export a password.

When the read-only session is complete, clear the connection variables and helper as shown in Section 60. Environment hygiene does not revoke credentials; follow the organization's rotation and incident process when a secret is exposed.

------------------------------------------------------------------------

## 23. Secret Managers

Preferred production patterns can include:

``` text
Kubernetes Secret / external secret integration
cloud secret manager
vault product
CI/CD protected secret
workload identity where supported
```

Principle:

> Administrative secrets should not live in source code.

Management Basic Auth remains the baseline for this lab over verified HTTPS. Redis Software release 7.8.4-18 added certificate-based authentication for REST API access; use it only when supported and explicitly configured for the identity, with approved client-key protection, CA lifecycle and role permissions. Do not assume a data-plane certificate, cloud token or workload identity is accepted by this API. Manage secret access/rotation and avoid broad role grants. See [certificate-based authentication](https://redis.io/docs/latest/operate/rs/security/certificates/certificate-based-authentication/) and the [release notes](https://redis.io/docs/latest/operate/rs/release-notes/rs-7-8-releases/rs-7-8-4-18/).

------------------------------------------------------------------------

# Part 8 --- TLS Verification

## 24. Verify Certificates

Use the approved management CA trust bundle and matching FQDN. The Chapter 05 curl helper explicitly uses HTTPS, --cacert, bounded connection/overall timeouts, --disable (ignore implicit curl config) and no automatic redirect following. Validate chain and SAN/hostname; TLS failure is a stop condition, never an instruction to use --insecure/-k. Keep management UI (cm), REST (api), and database proxy certificate roles distinct. A successful TLS handshake alone proves neither access permission nor correct database identity.

For self-signed lab certificates, arrange a trusted certificate/CA through an independent approved channel before sending credentials. Do not fetch private-key-containing management certificate API responses as a trust-bootstrap procedure. Consult the [certificate reference](https://redis.io/docs/latest/operate/rs/security/certificates/) for supported certificate types and release-specific replacement rules.

------------------------------------------------------------------------

# Part 9 --- HTTP Methods

## 25. GET

Typically used to retrieve state.

Conceptually:

``` text
GET /v1/bdbs
```

This is the safest starting point for API learning.

For the allowlisted GET operations in this chapter expect HTTP 200 plus a valid resource-specific JSON shape. GET may still expose sensitive fields and consume management capacity; use scope, projection and bounded requests. No arbitrary GET path, redirects or credential inventory are permitted.

------------------------------------------------------------------------

## 26. POST

Often used to create resources or initiate actions.

Conceptually:

``` text
POST
```

can change production.

Do not experiment with it against production.

POST often creates a database or starts a task (for example a supported action endpoint). It is not inherently safe to repeat after timeout. The server might have started the operation even if the client did not receive its response. No POST is executed in the lab.

------------------------------------------------------------------------

## 27. PUT

Redis Software documents PUT /v1/bdbs/{uid} to update an active database using a BDB object containing the intended updated fields. Do not extrapolate generic HTTP PUT replacement semantics to every product endpoint; verify field semantics and prerequisites. An example of a database update response is HTTP 200 accepted/processing with status active-change-pending until completion. Some requests return an action UID; use the documented action API to track it and independently verify actual state. Even an apparently idempotent PUT can trigger non-repeatable background work; never blindly resend after a timeout. No state-changing request is included as an executable lab.

------------------------------------------------------------------------

## 28. PATCH

Where supported, may modify selected resource properties.

Do not assume PATCH is always available or safe.

The chapter's documented database update endpoint is PUT, not an assumed generic PATCH route. Use PATCH only where the deployed API explicitly documents it; an unsupported HTTP method is an implementation error, not a retry condition.

------------------------------------------------------------------------

## 29. DELETE

Can remove a resource.

Treat it as destructive.

Never test DELETE against a production resource for tutorial purposes.

Database deletion, node removal and other destructive actions have distinct prerequisites, recovery and approval requirements. Never derive a delete target from a name substring or stale list; use independently verified environment/cluster/UID, explicit approval, data-owner retention and recovery plan. No DELETE command is provided.

------------------------------------------------------------------------

# Part 10 --- HTTP Status Codes

## 30. Success

Do not confuse HTTP acceptance with a completed state change.

| HTTP outcome | Interpretation |
| --- | --- |
| 200 on documented inventory GET | Validate JSON, expected resource identity and completeness. |
| 200 on database PUT | Request may be accepted while database is active-change-pending. |
| 201/202 when documented for endpoint | Created/accepted; inspect returned identifiers and monitor the documented lifecycle. |
| 204 when documented | Successful response with no body; do not require JSON for that endpoint. |

For asynchronous administrative work, use action_uid/task_id where supplied and the version-specific actions resource. In v1 action tracking, pending/active indicate not complete, completed indicates action completion, failed indicates failure; v2 covers additional tasks such as import/export/backup depending on release. Check target configuration, replication/placement and app health even after completed. Use an overall polling deadline and low rate with jitter; if state remains unknown at the deadline, stop further changes and reconcile. The read-only helper accepts 200 only for its specific GET allowlist.

------------------------------------------------------------------------

## 31. Client Errors

| HTTP error | Investigate | Default action |
| --- | --- | --- |
| 400 | Invalid path/body/parameters | Fix request, not retry. |
| 401 | Missing/invalid management authentication | Check scoped secret/identity; stop to avoid lockout. |
| 403 | Insufficient role or endpoint-specific restriction (some endpoints can have license constraints) | Verify permission/status; never grant broad access just to silence error. |
| 404 | Wrong path/version or resource UID absent | Confirm cluster/resource identity. |
| 406 | Invalid requested BDB configuration where documented | Reassess schema/capacity/feature support. |
| 409 | Conflicting active operation or state | Observe/wait for current operation, reread and obtain approval for a new plan if still needed. |
| 429 where returned | Throttling | Honor supported retry guidance/Retry-After within budget for safe reads only. |

These are endpoint-dependent interpretations; do not rely solely on status code. Treat redirect responses as unexpected for this lab; never automatically forward management credentials to a redirected host.

------------------------------------------------------------------------

## 32. Server Errors

Examples:

``` text
500
502
503
```

These require investigation.

Blind high-frequency retries can amplify an outage.

Transport failure, TLS validation failure, 5xx and timeout after a submitted write can leave the outcome unknown. For approved read-only GETs, retry only known transient errors within a strict per-operation attempt/deadline budget and rate limit (e.g. 503, selected transport failures after checking TLS/target). Stop on malformed responses or identity mismatch. For mutations, check actual state, action IDs and event logs first, and never blindly replay a submitted request. Section 40 includes an offline classification model.

------------------------------------------------------------------------

# Part 11 --- Inspecting JSON

## 33. `jq`

jq supports explicit field projection, schema/shape checks and nonzero exit on invalid or missing required results. Use the shared Chapter 05 helper to prevent raw sensitive data from reaching the display. The following is a *local synthetic fixture*, not a network request:

``` bash
printf '%s
' '[{"uid":17,"name":"synthetic-cache"},{"uid":18,"name":"synthetic-session"}]' |
  jq -e 'if type == "array" then map({uid,name}) else error("unexpected inventory") end'
```

Expected: two projected records with UID and name. This local example shows projection, not full API schema enforcement. For real reads, validate HTTP status before parsing, check response shape, types, required fields and target identity, and reject unexpected nested fields. jq -e alone cannot establish schema correctness; read the explicit checks in Section 34. Treat missing values as unknown, not false or zero.

------------------------------------------------------------------------

## 34. Save a Baseline

Capture only a minimal validated projection, with a private local directory and no raw response files. Run only after the Chapter 05 API helper is configured and the actual approved cluster name, UID and database identity have been verified in Section 54–55. This function does not modify Redis Software. It creates a fresh private directory on every call and only publishes the snapshot path after successful validation.

``` bash
capture_db_baseline() (
  set -o pipefail
  umask 077
  [[ "${DB_UID:-}" =~ ^[1-9][0-9]*$ && -n "${EXPECTED_DB_NAME:-}" ]] ||
    { echo "Missing approved database identity" >&2; return 1; }
  local dir
  dir=$(mktemp -d "${TMPDIR:-/tmp}/re-ch09.XXXXXXXX") || return 1
  if api_inspect database |
    jq -e --arg uid "$DB_UID" --arg name "$EXPECTED_DB_NAME" '
      def positive_int:
        type == "number" and . > 0 and . <= 9007199254740991 and floor == .;
      if type == "object"
         and (.uid | positive_int)
         and ((.uid | tostring) == $uid)
         and .name == $name
         and (.memory_size | positive_int)
         and (.shards_count | positive_int)
         and (.replication | type == "boolean")
         and (.status | type == "string" and length > 0)
      then {uid,name,memory_size,shards_count,replication,status}
      else error("missing/invalid identity or required database fields")
      end' > "$dir/database.json"
  then
    printf '%s\n' "$dir/database.json"
  else
    rm -f -- "$dir/database.json"
    rmdir -- "$dir"
    echo "Snapshot not captured; stop and investigate" >&2
    return 1
  fi
)
```

For example, set EXPECTED_DB_NAME to the operator-confirmed test database name (not a production example) and invoke the function after verifying the API response identity:

``` bash
if read -r -p "Approved database name: " EXPECTED_DB_NAME &&
   [[ -n "$EXPECTED_DB_NAME" ]]; then
  capture_db_baseline
else
  unset EXPECTED_DB_NAME
  echo "Invalid or unconfirmed database name; stop" >&2
fi
```

The source BDB object documents numeric UID, byte-based memory size and primary count. This deliberately conservative projection rejects null, noninteger/overflow-prone values, missing keys, wrong identity and non-boolean replication; it may need adjustment for a version with a different schema. The upper bound avoids silently relying on jq floating-point precision outside the exact integer range.

Keep the timestamp, verified cluster identity, product version, database UID, source and authorized storage destination in a separate restricted manifest. Compare two validated snapshots from the same cluster/database in an approved local workflow; exclude volatile status from configuration drift but retain status as a readiness gate. Do not retain raw payloads, unapproved keys or hidden credentials. Remove only the confirmed local files/directory from this capture after retention requirements are met; no server-side cleanup is needed.

------------------------------------------------------------------------

# Part 12 --- Inventory Automation

## 35. Why Inventory Matters

A production platform should be able to answer:

``` text
What databases exist?
Who owns them?
How much memory is allocated?
How many shards?
Is replication enabled?
What is the endpoint?
Which nodes host them?
```

The REST API can support this inventory.

Combine a minimal BDB API inventory with an independently governed ownership/environment/criticality catalog. Field values such as business owner, target RPO or service tier may not exist in the Redis Software object. Cross-check configured quota vs measured memory and actual primary/replica/endpoint state rather than treating a configuration snapshot as complete topology.

------------------------------------------------------------------------

## 36. Example Inventory Model

A normalized synthetic inventory record can keep source identity separate from approved business metadata:

``` json
{
  "environment": "test",
  "cluster": "synthetic-test-cluster",
  "database_uid": 17,
  "database_name": "synthetic-cache",
  "owner": "example-platform-team",
  "memory_size_bytes": 42949672960,
  "primary_shards": 4,
  "replication": true
}
```

Here 42,949,672,960 bytes is 40 GiB, not 40 decimal GB. Memory_size includes configured replica allocation where applicable; it is not actual dataset size. Keep UTC observation timestamp, release, source, and owner separately updated. Validate required fields and types before comparisons; do not normalize missing values to unsafe defaults. Use UID within verified cluster scope, not globally or by name alone.

------------------------------------------------------------------------

# Part 13 --- Read vs Change Operations

## 37. Read-Only First

Production automation should distinguish:

``` text
inventory
validation
drift detection
```

from:

``` text
create
update
delete
maintenance
```

A read-only service account is preferable for workflows that only need
inspection, where supported.

Use the minimal role that permits the necessary endpoints. A broad cluster-wide read can still expose multiple tenants and secrets. Restrict response projections, logging, output retention and rate; read-only automation is not automatically harmless.

------------------------------------------------------------------------

## 38. Change Guardrails

A change workflow should include:

``` text
current state
desired state
diff
approval
execution
verification
rollback
audit record
```

Do not write:

``` text
API script that always sends configuration
```

without checking current state.

Add explicit target identity; immutable approved plan/version; current-state reread immediately before execution; conflict and in-flight action check; workload, capacity, quorum, replica/persistence, backup, SLO and failure-domain gates; managed concurrency/lock by environment + cluster + resource UID; owner approval and recovery strategy. Do not assume the API supports optimistic concurrency or idempotency keys unless documented. Compare again after approval to avoid stale plans. A change accepted but not yet completed must not be submitted again.

------------------------------------------------------------------------

# Part 14 --- Idempotent Automation

## 39. Desired Behavior

Suppose desired memory is:

``` text
40 GB
```

Current memory:

``` text
40 GB
```

Good automation:

``` text
no change required
```

Poor automation:

``` text
send update anyway every run
```

Idempotency reduces unnecessary changes.

Use normalized byte units, exact booleans and current primary count. Compare required desired fields and do not send an update merely to assert state. A no-diff result is not proof of health, since replica readiness or active work can still be degraded; configuration and operational readiness checks are separate. Re-reading current state reduces repeated work but does not provide exactly-once execution.

------------------------------------------------------------------------

## 40. Pseudocode

**Offline change-planning and HTTP-outcome lab.** Save as `admin_plan.py` and run with Python 3.10+. This pure program has no network imports, credentials, shell execution or change endpoint. It uses synthetic approved intent and synthetic actual state. The operator must separately verify real environment/cluster identity, authorized role, release, fresh observation, HA/capacity and approval. It outputs a review-only difference, never a ready-to-send mutation payload.

``` python
from copy import deepcopy

IDENTITY = ("environment", "cluster", "uid", "name")
SETTINGS = ("memory_size", "shards_count", "replication")
MAX_EXACT = 2**53 - 1


def positive_int(value: object) -> bool:
    # bool is an int subclass in Python; reject it explicitly.
    return type(value) is int and 0 < value <= MAX_EXACT


def validate(record: dict, actual: bool) -> None:
    fields = set(IDENTITY + SETTINGS + (("status",) if actual else ()))
    if not isinstance(record, dict) or set(record) != fields:
        raise ValueError("Missing or unexpected projected fields")
    if record["environment"] != "test":
        raise ValueError("Only the synthetic test environment is allowed")
    for field in ("cluster", "name"):
        if not isinstance(record[field], str) or not record[field].strip():
            raise ValueError("Missing cluster or database identity")
    for field in ("uid", "memory_size", "shards_count"):
        if not positive_int(record[field]):
            raise ValueError("Invalid UID, byte size or primary count")
    if type(record["replication"]) is not bool:
        raise ValueError("Replication must be a JSON boolean")
    if actual and (not isinstance(record["status"], str)
                   or not record["status"].strip()):
        raise ValueError("Missing or invalid lifecycle state")


def plan(actual: dict, desired: dict) -> dict:
    validate(actual, actual=True)
    validate(desired, actual=False)
    if any(actual[k] != desired[k] for k in IDENTITY):
        raise ValueError("Environment, cluster or database identity mismatch")
    if actual["status"] != "active":
        return {"decision": "blocked-not-active", "diff": {}}
    diff = {key: {"observed": actual[key], "desired": desired[key]}
            for key in SETTINGS if actual[key] != desired[key]}
    if not diff:
        return {"decision": "no-config-change", "diff": {}}
    # Never return an update request; any drift requires separate review.
    return {"decision": "manual-review", "diff": diff}


def outcome(method: str, status: int | None, *,
            tls_ok: bool = True, transport_ok: bool = True,
            valid_get_payload: bool = False) -> str:
    """Conservative triage, not a retry loop or endpoint contract."""
    if method not in {"GET", "POST", "PUT", "PATCH", "DELETE"}:
        raise ValueError("Unsupported method")
    if not tls_ok:
        return "stop-tls"
    if not transport_ok or status is None:
        return "investigate-read-transport" if method == "GET" else "reconcile-write"
    if type(status) is not int or not 100 <= status <= 599:
        raise ValueError("Invalid HTTP status")
    if 300 <= status <= 399:
        return "stop-redirect"
    if status in (401, 403):
        return "stop-auth-or-permission"
    if status == 409:
        return "check-conflict-and-reread"
    if method == "GET":
        if status == 200:
            return "validated-read" if valid_get_payload else "stop-invalid-payload"
        if status in (429, 502, 503, 504):
            return "bounded-read-retry-candidate"
        return "stop-investigate"
    # Any success needs endpoint-specific task and post-change verification.
    if 200 <= status < 300:
        return "track-action-and-verify"
    if 500 <= status <= 599 or status == 429:
        return "reconcile-write"
    return "stop-investigate"


def must_reject(actual: dict, desired: dict) -> None:
    try:
        plan(actual, desired)
    except ValueError:
        return
    raise AssertionError("Unsafe or malformed input accepted")


def main() -> None:
    intent = {
        "environment": "test", "cluster": "synthetic-test-cluster",
        "uid": 17, "name": "synthetic-cache",
        "memory_size": 40 * 1024**3, "shards_count": 4,
        "replication": True,
    }
    current = {**intent, "status": "active"}
    before = deepcopy(current)
    assert plan(current, intent) == {"decision": "no-config-change", "diff": {}}
    assert plan({**current, "memory_size": 32 * 1024**3}, intent) == {
        "decision": "manual-review",
        "diff": {"memory_size": {
            "observed": 32 * 1024**3, "desired": 40 * 1024**3}},
    }
    assert plan({**current, "shards_count": 2}, intent)["decision"] == "manual-review"
    assert plan({**current, "replication": False}, intent)["decision"] == "manual-review"
    assert plan({**current, "status": "active-change-pending"}, intent)["decision"] == "blocked-not-active"
    assert current == before  # no mutation of input state

    for patch in (
        {"environment": "production"}, {"cluster": "other-cluster"},
        {"uid": 18}, {"name": "other-db"}, {"uid": True},
        {"memory_size": "40GiB"}, {"memory_size": 0},
        {"memory_size": 2**53}, {"shards_count": 1.5},
        {"replication": "true"}, {"replication": None},
        {"status": None}, {"password": "synthetic-placeholder"},
    ):
        must_reject({**current, **patch}, intent)
    must_reject({k: v for k, v in current.items() if k != "replication"}, intent)

    cases = [
        ("GET", 200, {"valid_get_payload": True}, "validated-read"),
        ("GET", 200, {}, "stop-invalid-payload"),
        ("GET", 401, {}, "stop-auth-or-permission"),
        ("GET", 403, {}, "stop-auth-or-permission"),
        ("GET", 302, {}, "stop-redirect"),
        ("GET", 404, {}, "stop-investigate"),
        ("GET", 503, {}, "bounded-read-retry-candidate"),
        ("GET", 429, {}, "bounded-read-retry-candidate"),
        ("GET", 500, {}, "stop-investigate"),
        ("GET", None, {"transport_ok": False}, "investigate-read-transport"),
        ("GET", None, {"tls_ok": False}, "stop-tls"),
        ("PUT", 200, {}, "track-action-and-verify"),
        ("POST", 202, {}, "track-action-and-verify"),
        ("DELETE", 204, {}, "track-action-and-verify"),
        ("PUT", 409, {}, "check-conflict-and-reread"),
        ("PUT", 406, {}, "stop-investigate"),
        ("PUT", 503, {}, "reconcile-write"),
        ("POST", None, {"transport_ok": False}, "reconcile-write"),
        ("POST", 429, {}, "reconcile-write"),
    ]
    for method, status, flags, expected in cases:
        assert outcome(method, status, **flags) == expected

    print("20 drift/identity checks and 19 HTTP triage cases passed")
    print("Example read-only plan:", plan(
        {**current, "memory_size": 32 * 1024**3}, intent))


if __name__ == "__main__":
    main()
```

``` bash
python3 admin_plan.py
```

Expected: 39 offline assertions/scenario checks pass (run without optimization flags that disable assertions). An observed 32 GiB and desired 40 GiB produces manual review with observed/desired byte counts; a second identical snapshot gives no-config-change; an in-flight change blocks planning. HTTP 200 on a change is not completion, redirects stop, and unknown write outcomes route to reconciliation. A transient read indication is a *candidate*, not permission to retry without checking a global deadline, Retry-After where provided, bounded attempts, authorization, concurrency and backoff/jitter.

The model is deliberately restrictive: extra fields (including unexpected secret fields), invalid input and mismatched identities fail closed. It does not validate a proposed shard-count transition, sizing, API compatibility, timestamps, actual service state or deployment policy. Attach independently verified fresh observations and resource-specific approval to any real change. No real API request is made by this program.

------------------------------------------------------------------------

# Part 15 --- Configuration Drift

## 41. Drift

Drift occurs when:

``` text
actual configuration != approved desired configuration
```

Example:

``` text
Desired:
replication = enabled
shards = 4

Actual:
replication = enabled
shards = 2
```

Distinguish configuration drift from intentional changes not yet reflected in desired state, stale observations, missing metrics and runtime health degradation. Use a source-of-truth revision and exact environment, cluster/UID, and immutable resource identity. If observed/desired fields are missing or types differ, record an invalid/unknown state rather than generating a correction.

------------------------------------------------------------------------

## 42. Drift Detection Workflow

``` text
1. Fetch current configuration.
2. Normalize response.
3. Compare with desired state.
4. Report differences.
5. Classify severity.
6. Do not auto-correct high-risk drift without policy.
7. Create approved remediation.
8. Verify after correction.
```

Normalize comparable units, schema and booleans (strings such as "false" are not JSON false). Compare only stable allowlisted fields, not dynamic counters or role transitions. Check the active operation state and snapshot age. Treat replication disablement or shard count/memory changes as review-required; never allow a drift detector to apply a desired shard-count reduction or shrink quota blindly.

------------------------------------------------------------------------

# Part 16 --- Auditability

## 43. Every Change Should Be Traceable

Capture:

``` text
who
what
when
why
ticket/change
before state
after state
result
```

For automation:

``` text
pipeline/job ID
commit
service identity
API response
validation result
```

Redis Software logs management actions; use the authorized Cluster > Logs view or documented event API, plus change records, to correlate operator/service identity, time, target UID, action ID, approval and result. The default server log directory is /var/opt/redislabs/log/; access through approved workflows and avoid copying full event logs. Normalize timestamps to UTC for evidence. Raw API replies can include credentials; audit only status, safe identifiers, whitelisted before/after fields and redacted diagnostic categories. See [logging events](https://redis.io/docs/latest/operate/rs/clusters/logging/).

------------------------------------------------------------------------

## 44. Do Not Log Secrets

Logs should never include:

``` text
password
private key
token
secret header
full sensitive connection string
```

Redact them before logging.

Prefer allowlisting fields over blacklisting known secret names. Some GET responses (especially configuration, certificates, users and backup settings) can contain passwords, tokens, private keys or storage credentials. Never save raw responses, print curl --verbose/--trace or enable set -x with credentials. Keep projected snapshots restricted, encrypted at rest where required, and retained/disposed according to policy; treat hostnames, database names and metrics as internal. If an exposure occurs, notify security and rotate/revoke according to policy.

------------------------------------------------------------------------

# Hands-On Lab

## 45. Lab Safety

Complete the offline Section 40 and Section 33 fixture independently. The remaining labs are optional read-only exercises for a dedicated disposable, explicitly approved Redis Software test cluster and a confirmed standard test database. Use authorized OS access for node-local status commands and a separate least-privilege management identity for REST. Use Bash on Linux/macOS/WSL with curl and jq, trusted management CA and correct FQDN. Verify installed version and exact approved target in UI/status. All errors and failure scenarios in Sections 61–66 are tabletop/mock only. There is no database creation, failed-password testing, resource modification, destructive operation or live failover in this chapter.

------------------------------------------------------------------------

## 46. Lab 1 --- UI Inspection

Open Cluster Manager.

Record:

``` text
Cluster health:
Node count:
Database count:
Alerts:
Target database:
Target endpoint:
```

No changes.

Verify the HTTPS UI URL, certificate/hostname, intended cluster identity and role; capture only permitted redacted observations (UTC timestamp, UID, versions, status, resource counts, applicable endpoint identity, severity). Do not click Edit, change security settings or expose real student/customer identifiers in screenshots.

------------------------------------------------------------------------

## 47. Lab 2 --- `rladmin status`

``` bash
rladmin status
```

Record:

``` text
Nodes:
Databases:
Shards:
Warnings:
```

Compare with UI.

Record the same cluster/database identity as the UI, current statuses and timestamps, and investigate mismatches without automatically changing config. Status output may change during recovery; compare comparable observation windows.

------------------------------------------------------------------------

## 48. Lab 3 --- Cluster Info

Where supported:

``` bash
rladmin info cluster
```

Record:

``` text
cluster identity
cluster status
relevant configuration
```

Cluster info reports configuration; compare status separately to check runtime membership and health. Inspect relevant replica-HA policy and actual rack-awareness settings only as authorized; do not paste raw cluster config.

------------------------------------------------------------------------

## 49. Lab 4 --- Database Info

On the authorized Redis Software management node, identify the exact test database UID using `rladmin status databases` and the approved inventory. Enter only the positive numeric UID.

``` bash
if read -r -p "Confirmed test database UID: " DB_UID &&
   [[ "$DB_UID" =~ ^[1-9][0-9]*$ ]]; then
  rladmin info db "db:$DB_UID"
else
  unset DB_UID
  echo "Invalid or unconfirmed database UID; stop" >&2
fi
```

Record configuration selectively; use the database status table for runtime state, primary count, replication and endpoint. Compare UID, database name and approved cluster identity. Stop if not confirmed, if read fails, or if status is transitioning.

------------------------------------------------------------------------

## 50. Lab 5 --- Node Info

From `rladmin status nodes` identify the approved node numeric ID and compare the role/address/eligibility with the authorized infrastructure inventory. Inspect a selected node:

``` bash
if read -r -p "Confirmed test node UID: " NODE_UID &&
   [[ "$NODE_UID" =~ ^[1-9][0-9]*$ ]]; then
  rladmin info node "$NODE_UID"
else
  unset NODE_UID
  echo "Invalid or unconfirmed node UID; stop" >&2
fi
```

Record relevant capacity and quorum-only config, role/status from status nodes and actual physical rack/zone mapping. Do not infer capacity from node count or use a quorum-only node as data capacity.

------------------------------------------------------------------------

## 51. Lab 6 --- Shard Info

Use the database-scoped status command, not the unsupported `rladmin info shard`. Reuse the confirmed UID from Section 49 in the same authorized shell.

``` bash
if [[ "${DB_UID:-}" =~ ^[1-9][0-9]*$ ]]; then
  rladmin status shards db "db:$DB_UID"
else
  echo "Missing/invalid database UID; no command run" >&2
fi
```

Record shard UID, database UID, slot range, role, node, current status and timestamp. Verify primary/replica relationships against [Chapter 06](06-redis-enterprise-nodes-shards-proxies-placement.md) and Chapter 08. This is not a synchronization or quorum proof.

------------------------------------------------------------------------

## 52. Lab 7 --- Proxy Info

Use `rladmin status endpoints` to identify the approved database's endpoint binding, then inspect the chosen proxy ID from authorized inventory.

``` bash
if read -r -p "Confirmed test proxy UID: " PROXY_UID &&
   [[ "$PROXY_UID" =~ ^[1-9][0-9]*$ ]]; then
  rladmin info proxy "$PROXY_UID"
else
  unset PROXY_UID
  echo "Invalid or unconfirmed proxy UID; stop" >&2
fi
```

Join proxy UID to node and endpoint binding using supported status/UI information; thread configuration is not health. Record observed proxy policy, role/binding, metrics where exposed and any uncertainty. Scope endpoint status by database UID when supported. Do not bind or migrate endpoints.

------------------------------------------------------------------------

# Part 17 --- REST API Lab

## 53. Lab Variables

Use a fresh authorized Bash management session. Follow [Chapter 05, Section 54](05-redis-enterprise-databases-endpoints-configuration.md#54-api-safety) exactly to configure API_HOST, API_PORT, API_CA, API_USER and DB_UID and define api_inspect. The helper accepts only supported GET resources, prompts for the management password using username-only curl --user, validates HTTPS, timeouts and HTTP 200, rejects invalid response types/target identity and projects only allowed scalar fields. Replace sample values with confirmed test endpoint/CA/UID; do not store a password as RE_PASSWORD.

Confirm the host/certificate, explicit test environment, identity/role, correct database UID and approved expected database name before executing. Do not change those variables between calls; start a new session and repeat verification for a different target. Stop on any unexpected status, schema, identity or TLS failure. The read-only helper does not grant authorization and cannot itself validate physical environment membership or scope beyond its checks.

------------------------------------------------------------------------

## 54. Lab 8 --- Cluster API

After the helper setup:

``` bash
api_inspect cluster
```

Expected: HTTP 200 with a JSON object containing approved projected fields name and rack_aware (field availability can depend on version). Compare the name with the approved cluster inventory, FQDN/CA and UI independently before any further inspection. If name is absent, null, wrong or the environment is uncertain, stop. No raw cluster response is saved.

------------------------------------------------------------------------

## 55. Lab 9 --- Database API

First retrieve the minimal inventory, then the selected target object:

``` bash
api_inspect databases &&
api_inspect database
```

Check exact UID and approved database name; record primary count, memory bytes, configured replication/status and allowed persistence/TLS/policy fields where exposed. The helper rejects a wrong UID or nested projected value; investigate any error rather than bypassing it. The optional local snapshot in Section 34 adds stricter type and name checks. Use GET only, not a PUT or POST with an assumed harmless body.

------------------------------------------------------------------------

## 56. Lab 10 --- Node API

``` bash
api_inspect nodes
```

Compare projected node identity/status/count fields with `rladmin status nodes` and authorized node info. The output is not a failure-domain or placement-capacity guarantee. If the role cannot read cluster-wide nodes, mark unavailable rather than broadening access.

------------------------------------------------------------------------

## 57. Lab 11 --- Shard API

``` bash
api_inspect shards
```

The helper filters returned rows by selected BDB UID and projects documented scalar fields. Join database and node IDs, stable slot ranges and roles, and record report timestamp. Missing/duplicate rows, changing ownership or unhealthy/stale state require manual review. Use status shards for cross-check; do not access internal shard addresses.

------------------------------------------------------------------------

## 58. Lab 12 --- Proxy API

``` bash
api_inspect proxies
```

Record allowed proxy UID, threads and max_threads where available; correlate with endpoint status, database binding and approved monitoring. Do not infer real-time availability from the thread configuration. If any read fails, stop; no unfiltered fallback.

------------------------------------------------------------------------

# Part 18 --- API Response Capture

## 59. Capture HTTP Status

The Chapter 05 helper uses curl --write-out with a newline-delimited HTTP code, checks the transport exit status and verifies HTTP 200 *before* passing the body through the resource-specific jq projection. This deliberately separates the transport outcome, HTTP status, JSON/schema and resource identity. Never use a direct raw response capture into response.json; a successful GET can still return secrets. Output only the projected safe fields and sanitized status/error category.

For approved non-GET workflows outside this lab, confirm exact endpoint-specific expected status codes, action ID and lifecycle. HTTP 200 accepted is not equivalent to completed. Section 40 triages synthetic outcomes offline.

------------------------------------------------------------------------

## 60. Do Not Assume JSON Means Success

A JSON error is not success, and a JSON object with the wrong UID or missing fields is not inventory. Check transport/TLS, HTTP, syntax/shape, identity and freshness, then configuration and runtime readiness. If the format differs from the documented release or a scalar projection rejects a nested object, stop and inspect the approved schema rather than disabling validation or exposing raw response.

Close the dedicated read-only session and clear its local variables/function after finishing; only approved projected snapshot files may be retained:

``` bash
unset API_HOST API_PORT API_CA API_USER DB_UID NODE_UID PROXY_UID EXPECTED_DB_NAME
unset -f api_inspect capture_db_baseline
```

Do not retain any raw response, secret or test key. Removal of local variables is not credential revocation.

------------------------------------------------------------------------

# Failure Injection / Tabletop

The six examples are synthetic scenarios, not live failure-injection steps. Use the offline Section 40 classifier for applicable cases. Do not issue requests with invalid credentials or paths, disable TLS, create load, or change configuration for this chapter.

## 61. Failure 1 --- Wrong Password

Tabletop: an approved management request returns HTTP 401 (missing/incorrect Basic Auth or applicable authentication failure). Verify role/identity, authentication method, secret rotation, scope and the independently trusted target. Stop repeated attempts to prevent account lockout. Do not repeatedly enter passwords or intentionally use invalid credentials; do not print the error body or password.

------------------------------------------------------------------------

## 62. Failure 2 --- Wrong API Path

Tabletop: a request to an invalid or nonexistent resource returns HTTP 404. Compare the documented path, version, cluster and numeric UID. Treat it as a target/schema error until proven otherwise. Never probe arbitrary API paths. The Section 53 helper rejects resources outside its GET allowlist before making a request.

------------------------------------------------------------------------

## 63. Failure 3 --- TLS Trust Failure

Tabletop: curl exits with a TLS/certificate verification failure or the local CA file is unreadable. Do not send credentials to another host, retry without verification, or add an unverified CA. Check expected FQDN, certificate SAN, dates, trust chain and approved CA rotation with the owner; restore verified trust before any request.

------------------------------------------------------------------------

## 64. Failure 4 --- Permission Failure

Tabletop: the management identity authenticates but a requested resource returns HTTP 403. Check endpoint-specific role permissions and applicable resource constraints (including license restrictions where documented). Do not switch to admin simply to make the example succeed. Use only approved read-only scope; record unavailable if authorization is not granted.

------------------------------------------------------------------------

## 65. Failure 5 --- Malformed Change Request Tabletop

Do not send it.

Review this conceptual request:

``` json
{
  "memory_size": "banana"
}
```

Questions:

``` text
Should automation validate type before request?
Should API rejection be retried?
Should failure open a change incident?
```

Answer:

Validate input first, and do not blindly retry invalid configuration.

This fixture is invalid because memory_size is a byte-based integer, not an arbitrary string. An endpoint can reject requested configuration with documented 400/406 responses; inspect input before sending anything. The offline planner rejects this input and does not construct a mutation request. A valid type alone does not approve capacity or a memory limit decrease.

------------------------------------------------------------------------

## 66. Failure 6 --- Retry Storm

Scenario:

``` text
API returns 503
100 automation workers retry every 100 ms
```

Potential result:

``` text
management-plane overload
log flood
recovery slowdown
```

Use:

``` text
bounded retry
exponential backoff
jitter
maximum attempts
```

for appropriate transient failures.

In the hypothetical 100-worker scenario, each worker attempts 10 requests/s, potentially 1,000 requests/s ignoring request latency. This is not a benchmark or test workload. Limit the global worker pool and per-target concurrent operations, honor supported Retry-After and use capped exponential delay with jitter plus total deadline for safe reads. Reconcile unknown writes using actual state and action/event records, not a generic retry library. No live load is generated.

------------------------------------------------------------------------

# Part 19 --- Automation Guardrails

## 67. Required Controls

Production administrative automation should consider:

``` text
authentication
authorization
TLS
input validation
current-state check
desired-state diff
approval
rate limiting
retry policy
timeout
idempotency
logging
secret redaction
post-change validation
rollback
```

Separate discovery and mutation identities, plan-only and execute modes, typed allowlists, deterministic bounded retry for safe reads, per-resource concurrency/lock, immutable plan + approval, fresh state reread, action polling deadline, before/after safe projections, and data-owner/recovery approval. Include certificate lifecycle, secrets rotation, least privilege, audit retention, unknown-outcome handling, and explicit stop conditions. Never grant direct privileged OS access to a routine API inventory job.

------------------------------------------------------------------------

## 68. Dry Run

Application dry run is calculation/reporting only (Section 40): no API write request. The platform separately documents a dry_run query parameter for PUT /v1/bdbs/{uid} to validate a proposed BDB change without invoking its update state machine. Use server-side validation only if supported by the exact endpoint and installed release, under a separate approved change identity/procedure; this is still a privileged request and is not executed in our read-only lab. Dry run cannot guarantee runtime capacity, failover behavior, eventual success or rollback.

For example, an actual two-primary database and desired four-primary configuration would be reported as manual-review. Verify supported shard-count transition, memory and shard/license availability, replica/failure-domain headroom, app compatibility and the non-interruptible resharding procedure in [Chapter 07](07-hash-slots-key-distribution-sharding-internals.md). A lower shard count is not an ordinary in-place rollback.

------------------------------------------------------------------------

## 69. Explicit Environment

Never infer production from an ambiguous default.

Require:

``` text
environment=production
cluster=<expected-cluster>
database=<expected-database>
```

and validate identity before change.

Treat environment label as an assertion, not proof. Confirm certificate-verified endpoint, cluster identity, exact UID and name together, version, role and authorized change record. A UID can exist on two different clusters, and names can be reused. Reject missing/mismatched identity, stale observation or ambiguous scope. The offline Section 40 model intentionally rejects production and is not a change executor.

------------------------------------------------------------------------

## 70. Destructive Confirmation

High-impact automation should require stronger controls than read-only
inventory.

Examples:

``` text
database deletion
node removal
major topology changes
```

Use organizational change controls and product-supported procedures.

For database deletion, registration/removal of nodes, or topology changes, require named approvers, explicit resource identity, data-owner retention/backup evidence, validated recovery, change window, capacity/quorum and an operator/go-no-go gate. Never use a generic scripted DELETE or undocumented bulk operation. If an operation is irreversible or non-interruptible, document a product-supported contingency and escalate rather than automatically undoing it.

------------------------------------------------------------------------

# Part 20 --- Troubleshooting

## 71. `rladmin` Command Fails

Check:

``` text
running on supported/admin host?
permissions?
exact syntax for version?
cluster health?
command available in this release?
```

Do not copy syntax blindly from a different product version.

Use documented path and help from the actual management node; node OS group access is privileged. Check exit status, status vs info semantics, numeric IDs and role. Do not try an alternate state-changing command when an inspection command fails. Redact logs and escalate unsupported release syntax.

------------------------------------------------------------------------

## 72. REST API Connection Fails

Troubleshoot in order:

``` text
DNS
TCP
TLS
authentication
authorization
API path
API service
```

Do not jump directly to API payload debugging when TCP cannot connect.

Start with approved hostname/port and expected cluster identity; verify DNS resolution, network path, TCP, then trusted TLS certificate chain/SAN. After TLS use approved management authentication and exact documented API resource. Distinguish transport errors from returned HTTP status; never send credentials to arbitrary IP or fallback to plaintext. Data-plane health and management-plane health are distinct; compare app telemetry before declaring database outage.

------------------------------------------------------------------------

## 73. API Returns 401

Check:

``` text
username
password
credential rotation
authentication method
secret source
```

Check Basic Auth or supported configured certificate-based identity against the management interface, not Redis data ACL credentials. Verify rotation workflow, expiry, possible lockout and correct endpoint; stop after first unexpected authentication failure, no unbounded retries. Never paste credential strings in ticket evidence.

------------------------------------------------------------------------

## 74. API Returns 403

Check:

``` text
identity authenticated?
required role?
least-privilege policy?
resource authorization?
```

Do not solve every 403 by granting broad administrator access.

Use the documented endpoint permission requirement and exact role/scope; some endpoint-specific 403 responses may include license constraints. Ask the owner to validate authorization, do not grant broad admin access by default.

------------------------------------------------------------------------

## 75. API Returns 404

Check:

``` text
endpoint path
API version
resource ID
product release
cluster endpoint
```

Check REST path versus UI port, API version, numeric UID (no CLI prefix) and cluster identity. Confirm through minimal authorized inventory. Never create a replacement simply because one request returned 404; permissions, version or incorrect cluster can obscure resource state.

------------------------------------------------------------------------

## 76. API Returns 409

Potentially indicates a state/conflict issue depending on the endpoint.

Investigate:

``` text
current resource state
concurrent operation
desired state
API documentation
```

Do not blindly retry.

Redis Software database PUT documents 409 when another configuration change is active. Stop conflicting submissions, track current action and reread state after it completes; if still needed, recalculate diff and reapprove as appropriate. Do not retry at fixed high frequency or bypass the platform to force a change.

------------------------------------------------------------------------

## 77. API Returns 5xx

Check:

``` text
cluster health
management service health
current maintenance
resource pressure
request validity
recent changes
```

Use bounded retries only when the operation is safe to retry.

For safe inventory reads, after verifying target and TLS and identifying a retryable transient condition, use bounded jittered retries and an overall time budget; respect any documented Retry-After. Disable/reduce polling during overload. For a request that may have changed state, non-response or 5xx is not proof of failure/no-op. Reconcile action/status, precise applied config, event history and application state; escalate if ambiguous, then decide under change control.

------------------------------------------------------------------------

# Part 21 --- Administration Runbooks

## 78. Runbook --- Read-Only Cluster Inspection

``` text
1. Confirm target cluster.
2. Record timestamp.
3. Open Cluster Manager.
4. Run rladmin status.
5. Inspect databases.
6. Inspect nodes.
7. Inspect shards.
8. Inspect proxies.
9. Retrieve read-only API resources.
10. Compare interfaces.
11. Record warnings.
12. Escalate inconsistencies.
13. Make no configuration change during inspection.
```

Use read-only role, exact UID and certificate-trusted API access, timestamp synchronized observations, compare projected config with status/runtime metrics, redact sensitive values, mark unavailable/unknown instead of guessing and retain only approved evidence. If a read discloses unexpected fields or fails schema validation, stop and use an approved version-specific projection.

------------------------------------------------------------------------

## 79. Runbook --- Pre-Change Validation

``` text
1. Confirm ticket/change.
2. Confirm target cluster.
3. Confirm target database/resource.
4. Retrieve current state.
5. Compare desired state.
6. Validate capacity.
7. Validate HA state.
8. Validate no active incident.
9. Validate rollback.
10. Validate monitoring.
11. Confirm approval.
12. Capture before-state artifacts.
```

Require a correct release-specific operation and identity, current change state, no competing action, fresh typed diff, permission/approval, quorum/replica and failure-domain health, license/shard/DRAM and workload headroom, app SLO and tested persistence/backup recovery. Document whether the change is reversible or non-interruptible (for example resharding); a before-state snapshot is not a guaranteed rollback. Verify readiness again immediately before executing.

------------------------------------------------------------------------

## 80. Runbook --- API Change Failure

``` text
1. Stop repeated automated retries.
2. Record HTTP status.
3. Record sanitized response.
4. Confirm whether operation was applied.
5. Retrieve current resource state.
6. Determine authentication/authorization/request/server failure.
7. Determine whether retry is safe.
8. Correct root cause.
9. Re-run only with controlled approval.
10. Validate final state.
11. Record audit trail.
```

If action_uid/task_id is available, track the supported action resource at a bounded rate with deadline. For database updates, status active-change-pending is not completion. If 409 or unknown outcome, observe and reconcile current configuration, events and task history; never blindly submit a second action. Record final applied state and app/replica health; keep incident/change open if still ambiguous or degraded. Do not automatically revert an irreversible change. Use sanitized status, action IDs, timing and whitelisted diffs.

------------------------------------------------------------------------

## 81. Runbook --- Configuration Drift

``` text
1. Fetch actual configuration.
2. Load approved desired configuration.
3. Normalize both.
4. Generate diff.
5. Identify severity.
6. Identify last approved change.
7. Identify owner.
8. Determine whether actual or desired state is correct.
9. Create remediation change.
10. Apply controlled correction.
11. Validate.
12. Update source of truth.
```

Treat missing/unknown schema or unavailable/transitioning status as blocked. Verify approved source revision and target identity first, then compare only stable normalized allowlisted config values. Route shard count, replication, security, persistence, memory decreases and other risky changes through explicit review; use [Chapter 05](05-redis-enterprise-databases-endpoints-configuration.md), 07 and 08 for product constraints. Do not let drift detection mutate without a new verified and authorized plan.

------------------------------------------------------------------------

# Part 22 --- Administration Acceptance

## 82. Interface Matrix

| Task | UI | rladmin | REST API |
| --- | --- | --- | --- |
| Human inspection and event history | Strong | Good | Programmatic |
| Node-local incident inspection | Available through UI | Strong | Remote read-only where authorized |
| Repeatable inventory | Manual | Human-oriented status/config | Strong, typed projection |
| Drift planning | Manual comparison | Supporting verification | Supported GET + offline typed diff |
| Approved changes | Supported operator workflows | Supported privileged commands | Documented endpoint + action verification |
| Authorization | Management role | OS privilege/redislabs group | Management role + endpoint permissions |

Capabilities differ by release, role and deployment. No interface provides universal change reversibility or unconditional automation safety.

------------------------------------------------------------------------

## 83. Operational Principle

Use:

``` text
UI -> understand and inspect
rladmin -> operate and inspect from CLI
REST API -> automate and integrate
```

but always prefer the interface supported for the specific operation in
your deployed release.

Use the UI/status and app telemetry for situational awareness, documented supported API GETs for minimal structured evidence and an explicitly approved change interface for actions. No action should be triggered merely because an alert, HTTP error or drift difference is observed.

------------------------------------------------------------------------

# Production Acceptance Checklist

## 84. Administration Readiness

-   [ ] Cluster Manager access controlled.
-   [ ] `rladmin` access controlled.
-   [ ] REST API access controlled.
-   [ ] Application and admin identities separated.
-   [ ] Automation identity uses least privilege.
-   [ ] TLS verification enabled.
-   [ ] Administrative secrets stored securely.
-   [ ] Secrets excluded from Git.
-   [ ] Secrets excluded from logs.
-   [ ] Read-only inventory workflow documented.
-   [ ] API status codes handled.
-   [ ] API response bodies validated.
-   [ ] Timeouts configured.
-   [ ] Retry policy bounded.
-   [ ] Backoff/jitter configured where appropriate.
-   [ ] Idempotency considered.
-   [ ] Current-state checks implemented.
-   [ ] Desired-state diff implemented.
-   [ ] Change approval integrated.
-   [ ] Before-state captured.
-   [ ] Post-change validation implemented.
-   [ ] Rollback documented.
-   [ ] Audit trail retained.
-   [ ] Drift detection available.
-   [ ] Administration runbooks available.

- [ ] Management identity, cluster UID/name, approved FQDN, version and database UID/name verified.
- [ ] Separate OS/admin roles and scoped API read/change access; certificate lifecycle and secret handling tested.
- [ ] HTTP acceptance vs asynchronous completion and ambiguous-write reconciliation documented.
- [ ] Raw-response suppression, schema/identity validation, protected snapshots and audit policy reviewed.
- [ ] Offline planner cannot submit mutations; live read-only workflow acceptance separately tracked.
- [ ] Product-specific irreversible changes and tested recovery contingencies approved.

Production acceptance requires actual environment evidence; the static chapter review is not authorization or a live certification.

------------------------------------------------------------------------

# Knowledge Validation

## 85. Questions

You should be able to answer:

1.  What is the difference between Redis data plane and management
    plane?
2.  What is Cluster Manager used for?
3.  What is `rladmin` used for?
4.  What is the REST API used for?
5.  Why should application and admin identities be separated?
6.  Why should incident investigation begin read-only?
7.  What should be captured before a configuration change?
8.  What does `/v1/bdbs` conceptually represent?
9.  Why must API fields be validated against the deployed release?
10. Why should credentials not appear in shell history?
11. Why should TLS verification remain enabled?
12. What is the difference between HTTP 401 and 403 conceptually?
13. Why should 4xx responses generally not be blindly retried?
14. Why can aggressive retries worsen 5xx failures?
15. What is idempotent automation?
16. Why should current state be compared with desired state?
17. What is configuration drift?
18. Why should high-risk drift not always be auto-corrected?
19. What information belongs in an audit record?
20. Why should secrets be redacted from logs?
21. Why is dry-run mode valuable?
22. Why should automation explicitly validate environment and cluster
    identity?
23. What should happen after an API change failure?
24. When is the UI preferable?
25. When is the REST API preferable?

26. Why is an accepted HTTP 200 for a database update not proof that it completed?
27. How should an operator reconcile an unknown outcome after a timeout?
28. What is the difference between an application plan-only run and a documented platform dry-run API?
29. Why can a configuration no-diff result coexist with degraded HA?
30. Why is a management API viewer role different from a node OS account authorized to invoke rladmin?

------------------------------------------------------------------------

# Hands-On Acceptance Checklist

## 86. Lab Completion

-   [ ] Inspected Cluster Manager.
-   [ ] Ran `rladmin status`.
-   [ ] Inspected cluster info.
-   [ ] Inspected database info.
-   [ ] Inspected node info.
-   [ ] Inspected shard info.
-   [ ] Inspected proxy info.
-   [ ] Configured safe lab API variables.
-   [ ] Retrieved cluster API.
-   [ ] Retrieved database API.
-   [ ] Retrieved node API.
-   [ ] Retrieved shard API.
-   [ ] Retrieved proxy API.
-   [ ] Parsed JSON with `jq`.
-   [ ] Captured HTTP status separately.
-   [ ] Reviewed wrong-password behavior offline/tabletop.
-   [ ] Reviewed wrong-path behavior offline/tabletop.
-   [ ] Reviewed TLS failure behavior.
-   [ ] Reviewed authorization failure.
-   [ ] Reviewed malformed-request handling.
-   [ ] Reviewed retry-storm behavior.
-   [ ] Reviewed automation guardrails.
-   [ ] Reviewed all administration runbooks.

Record separately:
- Offline: synthetic jq fixture, typed drift planner and HTTP triage checks, status/UID scope mock checks and tabletop runbooks.
- Optional live read-only: verified test endpoint/certificate, role, exact cluster/database UID, UI/status/approved projected API evidence and snapshot retention.
- Change/failure execution: deferred; not authorized by completing this chapter.

Do not mark live administration or failure scenarios complete based solely on offline tests. No real configuration changes or invalid authentication probes were performed during review.

------------------------------------------------------------------------

## 87. Key Takeaways

1.  Redis Enterprise administration uses a management plane separate
    from application data access.
2.  Cluster Manager is valuable for human visual inspection and
    controlled operations.
3.  `rladmin` is a core CLI administration and inspection tool in
    supported self-managed deployments.
4.  The REST API enables repeatable inventory, automation, and drift
    detection.
5.  Production investigation should begin with read-only inspection.
6.  Administrative identities should follow least privilege.
7.  Administrative credentials must not be embedded in source code or
    logs.
8.  TLS verification is part of management-plane security.
9.  Check transport/TLS, HTTP status, schema, target identity and asynchronous action completion.
10. Not every API failure is safe to retry.
11. Bounded retries, backoff, and jitter protect the management plane.
12. A typed current/desired diff helps avoid needless updates; it is not exactly-once execution.
13. Configuration drift should be detected and reviewed systematically.
14. Audit each approved change with a safe before/after record, result and verified health; do not log raw secret-bearing payloads.
15. UI, CLI, and API should complement each other rather than compete.

------------------------------------------------------------------------

## 88. References

Official references reviewed 2026-12-22 (select the installed release and verify the exact operation and role):

- [REST API overview, authentication and errors](https://redis.io/docs/latest/operate/rs/references/rest-api/)
- [REST API permissions](https://redis.io/docs/latest/operate/rs/references/rest-api/permissions/)
- [REST API quick start](https://redis.io/docs/latest/operate/rs/references/rest-api/quick-start/)
- [rladmin overview](https://redis.io/docs/latest/operate/rs/references/cli-utilities/rladmin/)
- [rladmin status](https://redis.io/docs/latest/operate/rs/references/cli-utilities/rladmin/status/)
- [rladmin info](https://redis.io/docs/latest/operate/rs/references/cli-utilities/rladmin/info/)
- [Network port configurations](https://redis.io/docs/latest/operate/rs/networking/port-configurations/)
- [Management role permissions](https://redis.io/docs/latest/operate/rs/security/access-control/create-cluster-roles/)
- [Cluster requests](https://redis.io/docs/latest/operate/rs/references/rest-api/requests/cluster/)
- [Database requests, fields and dry run](https://redis.io/docs/latest/operate/rs/references/rest-api/requests/bdbs/)
- [Node requests](https://redis.io/docs/latest/operate/rs/references/rest-api/requests/nodes/)
- [Shard requests](https://redis.io/docs/latest/operate/rs/references/rest-api/requests/shards/)
- [Proxy requests](https://redis.io/docs/latest/operate/rs/references/rest-api/requests/proxies/)
- [Action status requests v1/v2](https://redis.io/docs/latest/operate/rs/references/rest-api/requests/actions/)
- [Database REST object](https://redis.io/docs/latest/operate/rs/references/rest-api/objects/bdb/)
- [Node REST object](https://redis.io/docs/latest/operate/rs/references/rest-api/objects/node/)
- [Shard REST object](https://redis.io/docs/latest/operate/rs/references/rest-api/objects/shard/)
- [Proxy REST object](https://redis.io/docs/latest/operate/rs/references/rest-api/objects/proxy/)
- [Database memory limits](https://redis.io/docs/latest/operate/rs/databases/memory-performance/memory-limit/)
- [Database clustering and shard scaling](https://redis.io/docs/latest/operate/rs/databases/durability-ha/clustering/)
- [Metrics and alerts](https://redis.io/docs/latest/operate/rs/monitoring/)
- [Cluster maintenance mode](https://redis.io/docs/latest/operate/rs/clusters/maintenance-mode/)
- [Rack-zone awareness](https://redis.io/docs/latest/operate/rs/clusters/configure/rack-zone-awareness/)
- [Replica high availability](https://redis.io/docs/latest/operate/rs/databases/configure/replica-ha/)
- [Certificate-based authentication](https://redis.io/docs/latest/operate/rs/security/certificates/certificate-based-authentication/)
- [Logging events](https://redis.io/docs/latest/operate/rs/clusters/logging/)
- [Certificates](https://redis.io/docs/latest/operate/rs/security/certificates/)
- [Redis Software 7.8.4-18 release notes](https://redis.io/docs/latest/operate/rs/release-notes/rs-7-8-releases/rs-7-8-4-18/)
- [curl command options](https://curl.se/docs/manpage.html)
- [jq manual](https://jqlang.org/manual/)

The offline code and static review do not establish working access to any real cluster, live API compatibility, actual permissions or successful changes.

------------------------------------------------------------------------

# Next Chapter

**[Chapter 10 --- Architecture Inspection & Foundation Acceptance Lab](10-architecture-inspection-foundation-acceptance-lab.md)**

Chapter 10 will close Part 1 with a comprehensive production-style
project covering:

-   cluster inventory
-   database inventory
-   endpoint validation
-   node topology
-   shard topology
-   proxy topology
-   replication mapping
-   failure domains
-   hash-slot/key-distribution review
-   configuration baseline
-   API inspection
-   capacity observations
-   failure table-top exercises
-   troubleshooting
-   production readiness scorecard
-   Part 1 acceptance checklist
