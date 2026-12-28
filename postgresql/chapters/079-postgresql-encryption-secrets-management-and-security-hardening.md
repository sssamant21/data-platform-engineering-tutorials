# Chapter 079 — PostgreSQL Encryption, Secrets Management and Security Hardening

**Track:** PostgreSQL DBRE/SRE | **Baseline:** PostgreSQL 18 | **Status:** [Partial PostgreSQL 18.7 evidence](../REVIEW-071-080.md)

## 1. Mission

Design and verify PostgreSQL security across **data in transit, data at rest, credentials, encryption keys, backups, hosts and administrative operations**. Extend [Chapter 076 — Roles](076-postgresql-security-architecture-roles-and-privileges.md), [Chapter 077 — TLS and Authentication](077-postgresql-authentication-pg-hba-conf-tls-and-connection-security.md) and [Chapter 078 — RLS and Audit](078-postgresql-row-level-security-data-protection-and-audit-controls.md).

## 2. Threat model and control boundaries

| Threat | Primary controls | Residual risk |
|---|---|---|
| Network interception | TLS, verify-full, trusted CA, strict HBA | Compromised client or CA |
| Stolen disks/snapshots | Volume/snapshot encryption and key access control | DB sessions still see plaintext |
| Backup theft | Encrypted backups and offsite key isolation | Lost keys make recovery impossible |
| Secret exposure | Vault/Secrets Manager, least privilege, rotation | Secrets in logs/process environment |
| Privilege escalation | Role separation, patching, safe extensions | Superuser and host compromise |
| Ransomware | Immutable copies, separate backup identity, PITR | Shared admin/control plane |
| Host compromise | OS hardening, private networking, service account controls | Root can inspect DB processes/data |

**Important:** Standard community PostgreSQL does not offer a general-purpose built-in transparent data encryption feature for all heap/index/WAL files. Encryption at rest is normally provided by storage/cloud/OS layers, or by carefully designed application/column encryption for particular fields. Verify any provider- or extension-specific TDE claims separately.

## 3. Encryption in transit

Enable TLS on PostgreSQL and every application/proxy/replication hop. Prefer `sslmode=verify-full` on libpq clients and validate SAN/hostname and trust chain. `pg_stat_ssl` proves TLS was negotiated, **not** that the client verified the server identity. Monitor certificate expiry, cipher/protocol policy and key permissions.

```sql
SHOW ssl;
SHOW ssl_min_protocol_version;
SELECT a.usename,a.client_addr,s.ssl,s.version,s.cipher
FROM pg_stat_activity a JOIN pg_stat_ssl s USING(pid)
WHERE a.datname=current_database();
```

For TLS termination at a proxy, inspect **both** client-to-proxy and proxy-to-PostgreSQL legs. Do not silently downgrade to `sslmode=require` after certificate failures.

SHOW ssl reports server capability. Match a fresh connection by PID and check the actual client trust policy. A Unix socket has no TLS session. A physical WAL sender can have a null database name, so the database-filtered example above cannot inventory replication. Use the full inspection script to review senders on each upstream server and check receiver-side verification independently.

## 4. Encryption at rest

Evaluate data directory, WAL, temporary files, snapshots, crash dumps and replica volumes. Encrypt disks/volumes and backups with keys governed independently from the database administrator. Document cloud KMS/Key Vault policy, key rotation, revocation, recovery and disaster-region availability. Storage encryption does not replace SQL permissions, RLS or column controls.

For highly sensitive fields, application-side envelope encryption can reduce plaintext exposure inside the database; assess indexing/queryability, key access, rotation and application error paths. `pgcrypto` offers cryptographic functions but does not transparently encrypt all PostgreSQL storage, and server-side decryption can expose plaintext to database processes.

### Build a storage inventory

Map each primary and replica data directory, separate WAL mount, user tablespace, temporary tablespace and spill location to its actual backing device. Check swap, crash dumps, exports, log destinations and snapshot copies separately. For each store record the resource identifier, encryption setting, authorized decrypt identity, key reference and observation date. A volume setting cannot establish how a copied logical dump is protected. A mounted encrypted disk still exposes data to an authorized database or host process.

## 5. Backup encryption and key recovery

Encrypt backup artifacts and copied WAL, including cross-region copies. Restrict decrypt permissions and maintain key version/identifier metadata. Test an isolated restore using the exact key path required after loss of the primary region. Verify backup integrity, WAL archive continuity, key availability, restore duration and retention. A backup whose decryption key cannot be recovered is **not** an accepted backup.

Key rotation can change which key protects new writes while older artifacts still depend on previous material. Check the storage provider's exact rewrap or re-encryption behavior. Before retiring a key, map every retained backup, snapshot and archived WAL segment to a recoverable key reference. Restore samples from both sides of the rotation. Never disable a live key to demonstrate a missing-key scenario.

For supported physical backups with a manifest, use pg_verifybackup against the accessible backup in the appropriate format. PostgreSQL 18 can check a tar backup with `--no-parse-wal`. Record that WAL parsing was skipped. To include WAL parsing, use a properly extracted plain backup with the required WAL and the matching major version of the verification tools. Separately start an isolated recovery from a copy, replay through a known post-backup marker and verify application data. Record the identity used for retrieval and decryption. A manifest check cannot establish regional key access or successful startup.

## 6. Secrets management

Use a managed secret store or approved vault with separate application, migration, replication, monitoring and backup identities. Avoid plaintext passwords in Git, container images, IaC state, URLs, terminal history and incident logs. Prefer short-lived or automatically rotated credentials where supported, and limit secret-reader permissions to the relevant workload identity.

### Choose a rotation method

Inventory application pools, replicas, monitoring, migration jobs and backup agents. Confirm independent administration, a delivery plan and recovery credentials. Separate planned renewal from emergency revocation.

| Method | Sequence | Verification |
|---|---|---|
| Single LOGIN | Stage the new secret securely, coordinate a cutover window, replace the verifier and activate the new consumer version | Fresh connections must use the replacement immediately. A failed rollout can interrupt new logins. |
| Two LOGIN roles | Give a new identity the reviewed runtime bundle, validate it, migrate consumers, drain old sessions and retire the old login | Verify equivalent grants, HBA, identity-dependent policies and application behavior before switching. |
| Managed rotation | Follow the service's version and activation semantics | Verify the effective login and client refresh directly. |

PostgreSQL keeps one password verifier per login. Changing password_encryption only affects subsequent password assignments. Use the secure interactive procedure in Chapter 077 when rotating manually. Test rejection through a password-authenticated route. Certificate-only or peer authentication cannot establish that a password was retired.

`VALID UNTIL` expires a password. A certificate or other non-password method can still admit the role. Verify every permitted authentication route when retiring a login.

Existing sessions can continue after password replacement or NOLOGIN. Compare pool inventory and backend start times before and after recycling. Match actual workload identities and verify fresh connections. If a secret may be compromised, use a new recovery credential and the incident response plan. Never restore a suspected exposed password.

## 7. Certificate and key rotation

Maintain separate inventories for TLS private keys, CA roots, storage encryption keys and backup encryption keys. A TLS leaf certificate rotation is different from a CA rotation; distribute new trust before replacing the certificate when possible. Validate client hostname verification, replication links, proxy connectivity and rollback. Plan for key compromise: revoke access, rotate credentials, re-encrypt where necessary and assess historical snapshot/backup exposure.

A reload can retain the previous TLS configuration after a certificate error. Inspect server diagnostics and compare the certificate actually served on fresh connections with the expected leaf fingerprint. For a planned CA transition, test the old leaf, distribute overlapping trust, deploy the new leaf and then remove the obsolete root after every dependency has migrated. For a compromised CA use the emergency trust-removal procedure. Existing TLS sessions cannot confirm the new chain.

For a planned CA change, test fresh connections with the old root, the overlap bundle and the new root alone. Record the actual failure reason for each rejection. A renewed leaf signed by the old CA still depends on the old trust path. Test a leaf signed by the new CA before removing the old root.

## 8. Host, container and managed-service hardening

- Run PostgreSQL as a dedicated non-root OS identity with restricted data directory and key permissions.
- Restrict inbound network paths to known application, management and replication sources.
- Apply supported PostgreSQL/OS patches and security advisories; test minor-version upgrades.
- Restrict `shared_preload_libraries`, `CREATE EXTENSION`, untrusted procedural languages and privileged extensions.
- Minimize superusers, `CREATEROLE`, `BYPASSRLS`, `pg_read_server_files`, `pg_write_server_files` and `pg_execute_server_program`.
- Protect audit logs, metrics, core dumps and database error messages from exposing secrets.
- Review `search_path`, `SECURITY DEFINER` functions, public schema CREATE, RLS bypass and default privileges.
- For containers, use read-only root filesystems where compatible, scoped mounts, non-root runtime, admission policy and restricted Kubernetes secrets/RBAC.
- In managed PostgreSQL, document which controls belong to the cloud provider and which remain customer responsibilities.

## 9. Security posture inspection

Use [079 read-only inspection SQL](../labs/sql/079-encryption-secrets-hardening-inspect.sql) for SSL, logging, password encryption, role capabilities, preload libraries and extension inventory. Complement SQL with **external evidence** for storage encryption, KMS policies, secret store access, backup encryption, firewall, OS patches and filesystem permissions. SQL cannot prove those controls.

For a privileged routine, review its owner, effective EXECUTE grants and function-local search_path. Use only trusted writable-by-admin schemas and place pg_temp last. A configured path is a review starting point. Inspect nested calls, dynamic SQL and schema CREATE rights separately. Never export full routine bodies, user mappings or arbitrary configuration values into a shared audit report.

## 10. Hardening runbook

1. Inventory production assets, service accounts, regions, replicas, storage, backups and key stores.
2. Assign risk severity and owner for each gap; never paste secrets into tickets.
3. Verify recovery path before modifying keys, HBA, certificates or storage configuration.
4. Implement changes in staging, test app/proxy/replication connectivity and restore.
5. Apply changes through approved maintenance and rollback windows.
6. Verify expected denies, TLS, credential rotation and backup decryption.
7. Preserve redacted evidence and re-run audits after upgrades or configuration drift.

## 11. Lab and acceptance

Use [Chapter 079 lab](../labs/079-postgresql-encryption-secrets-management-and-security-hardening-lab.md), [inspection SQL](../labs/sql/079-encryption-secrets-hardening-inspect.sql), [hardening checklist](../labs/acceptance/079-security-hardening-checklist.csv) and [rotation evidence template](../labs/acceptance/079-secret-and-key-rotation-evidence.md).

**PASS requires:** encrypted and identity-verified connections; independently evidenced storage/backup encryption; working secret and TLS rotation; secure privileges; backup decryption/restore; and safe rollback. Mark cloud/OS controls NOT VERIFIED if only SQL was inspected. Full acceptance remains pending.

## References

- <https://www.postgresql.org/docs/18/sql-createrole.html>

- <https://www.postgresql.org/docs/18/ssl-tcp.html>
- <https://www.postgresql.org/docs/18/libpq-ssl.html>
- <https://www.postgresql.org/docs/18/auth-password.html>
- <https://www.postgresql.org/docs/18/encryption-options.html>
- <https://www.postgresql.org/docs/18/pgcrypto.html>
- <https://www.postgresql.org/docs/18/predefined-roles.html>

- <https://www.postgresql.org/docs/18/functions-info.html>
- <https://www.postgresql.org/docs/18/sql-alterrole.html>
- <https://www.postgresql.org/docs/18/sql-createfunction.html>
- <https://www.postgresql.org/docs/18/app-pgverifybackup.html>
- <https://www.postgresql.org/docs/18/monitoring-stats.html>
- <https://www.postgresql.org/docs/18/catalog-pg-proc.html>
- [PostgreSQL 18 · `shared_preload_libraries`](https://www.postgresql.org/docs/18/runtime-config-client.html#RUNTIME-CONFIG-CLIENT-PRELOAD)
- [PostgreSQL 18 · `ssl_min_protocol_version`](https://www.postgresql.org/docs/18/runtime-config-connection.html#GUC-SSL-MIN-PROTOCOL-VERSION)

[Previous · 078](078-postgresql-row-level-security-data-protection-and-audit-controls.md) · [Course index](../README.md) · [Lab 079](../labs/079-postgresql-encryption-secrets-management-and-security-hardening-lab.md) · [Next · 080 — PostgreSQL Security Operations, Incident Response and Compliance Acceptance Project](080-postgresql-security-operations-incident-response-and-compliance-acceptance-project.md)
