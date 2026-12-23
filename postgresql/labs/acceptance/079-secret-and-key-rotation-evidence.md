# Chapter 079 — Secret and Key Rotation Evidence

**Initial status — NOT VERIFIED**

Record only redacted references. Exclude passwords, verifier strings, tokens, private keys, sensitive data, raw configuration dumps and connection strings.

| Assessment | Record |
|---|---|
| Run ID, UTC window, approval, owner and observer | |
| Service, PostgreSQL and client versions, regions and test scope | |
| Independent administration and rollback procedure | |
| Visibility limits and simulated controls | |

## Credential transition

| Evidence | Record |
|---|---|
| Method, identity aliases and affected consumers | |
| Previous and replacement secret version references | |
| Authentication method and confirmed replacement login | |
| Retired credential rejection reason on same path | |
| Old and new pool session identifiers and drain evidence | |
| Effective permissions, tenant access and client health | |
| Recovery exercise and exceptions | |

## TLS transition

Repeat per application, proxy and replication hop.

| Evidence | Record |
|---|---|
| Endpoint alias, observer, UTC, protocol and cipher | |
| Previous and served replacement fingerprints and expiry | |
| Verified hostname and trust bundle versions | |
| Wrong hostname and unrelated CA rejection diagnostics | |
| Trust overlap, retirement and rollback observations | |
| Fresh session and server reload evidence references | |

## Storage and recovery

Repeat per resource and retained backup generation.

| Resource or generation | Encryption evidence | Key reference | Authorized recovery identity and region | Result |
|---|---|---|---|---|
| Primary, tablespaces, WAL and temporary storage | | | | |
| Replicas, snapshots and exported data | | | | |
| Backup and archived WAL before transition | | | | |
| Backup and archived WAL after transition | | | | |

Record independent restore evidence including manifest verification where applicable, timeline, expected and observed marker, retrieval time, recovery duration and retained key dependencies.

## Signoff

Record SQL and host review findings, unresolved controls, remediation owner, retest date, reviewer and decision timestamp. Keep the overall decision NOT VERIFIED until all mandatory controls have supporting evidence.
