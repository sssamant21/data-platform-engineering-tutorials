# Chapter 079 — Encryption, Secrets Management and Security Hardening Lab

**PostgreSQL 18 · Disposable environment · [Partial PostgreSQL 18.7 evidence](../REVIEW-071-080.md)**

## 1. Prepare and inventory

Use an isolated lab with synthetic records, two independent administration paths, dedicated client profiles, test-only trust roots, encrypted backup storage and a separate recovery identity. Preserve original settings and a rollback path. Never change production secrets, trust stores or encryption keys. Assign an operator and observer. Use opaque references in the [evidence record](acceptance/079-secret-and-key-rotation-evidence.md).

From the postgresql directory set ADMIN_SERVICE to a direct verified TLS monitoring profile. Run [inspection SQL](sql/079-encryption-secrets-hardening-inspect.sql) on each node and in each in-scope database. Keep raw output restricted.

~~~bash
psql -X "service=${ADMIN_SERVICE:?}" -f labs/sql/079-encryption-secrets-hardening-inspect.sql
~~~

Confirm node, database and UTC time. Distinguish cluster-wide roles from per-database extensions, schemas and routines. Record visibility restrictions. A null or hidden field is unknown. Review sensitive role paths, PUBLIC CREATE, individual CREATE rights and owner-privileged routines. For any routine callable by PUBLIC or lacking a safe fixed search path, record the owner, intended callers and review decision. Check effective caller grants individually.

## 2. Establish client and network evidence

Use [Chapter 077](077-postgresql-authentication-pg-hba-conf-tls-and-connection-security-lab.md) for fresh SCRAM and verify-full connections, wrong-host and unrelated-CA controls. Repeat at each TLS termination point. Match new backend PIDs and start times to client observations. A WAL sender row describes the connection at the upstream server. Verify the receiver's trust configuration separately without printing its connection string. Treat local sockets separately.

## 3. Rotate a disposable credential

Select one method in the [chapter](../chapters/079-postgresql-encryption-secrets-management-and-security-hardening.md). Record an approved change window and the affected pool, exporter, replica or job identities. Start with a working direct login and one retained pooled connection. Record their backend PIDs and effective roles.

- For one login, stage an inactive secret version. Coordinate verifier replacement and consumer activation. Use an independent administrator and the interactive password procedure in Chapter 077. Expect no overlap.
- For two logins, verify equivalent roles, HBA, default settings and actual tenant access with both identities before moving traffic. A policy bound to current_user may reject a renamed or replacement identity. Recycle consumers before retiring the old login.

Verify fresh application transactions and one controlled rejection using the retired lab version on the same password-authenticated route. A network or certificate failure cannot establish retirement. Observe the retained session, drain the test pool and confirm replacement backends. If the new version fails, stop migration and use an approved recovery credential. Never restore an exposed secret.

## 4. Rotate TLS trust

Record the fingerprint of the certificate actually served. Renew the leaf under the existing lab CA and check the new fingerprint, hostname and fresh application and replication sessions. Verify reload logs even if connections succeed.

For a separate planned CA replacement, verify the following matrix on fresh sessions using two independent lab roots and no cross-signing.

| Trust bundle | Old leaf | New leaf under new CA |
|---|---|---|
| Old CA only | Accepted | Untrusted |
| Both CAs | Accepted | Accepted |
| New CA only | Untrusted | Accepted |

Keep hostname checks enabled throughout. Test the wrong hostname against the new leaf. During overlap, rehearse rollback only to an authorized, valid leaf and verify the served identity again. Retire old trust after migration. The offline exercise below checks certificate files locally and leaves server reload, clients and replication unverified.

~~~bash
python3 -m unittest discover -s tests -p test_079_hardening.py
~~~

## 5. Verify storage and historical recovery

Map the data directory, each tablespace, WAL, temporary storage, snapshots, replicas, exports and archives to actual storage resources. Obtain independent encryption status, scoped key references, access policy and recovery-region evidence. Record process identity, key permissions, patch baseline, container boundaries and network policy outside SQL. Never infer disk encryption from ssl or password_encryption.

Use the supported backup system to create encrypted lab backups before and after a test key transition. Keep all historical key material available. For each generation, write a distinct synthetic marker after the backup, ensure its WAL is archived, then recover a copy through that marker in isolated storage following [Chapter 066](066-postgresql-backup-and-disaster-recovery-acceptance-lab.md). Use the recovery identity and region-specific access path. Verify marker contents, WAL timeline, integrity and elapsed time. Keep restored nodes away from live clients, jobs and archive destinations. Discuss a missing-key scenario on paper only.

## 6. Close and score

Complete the [checklist](acceptance/079-security-hardening-checklist.csv). Record actual resource coverage and evidence for each gate. A simulated inventory cannot establish secret-store enforcement or disaster-region key availability. Leave absent or untested controls NOT VERIFIED. Preserve redacted results, retire lab clients and dispose of temporary credentials and test resources through the approved lab workflow.

[Return to Chapter 079](../chapters/079-postgresql-encryption-secrets-management-and-security-hardening.md) · [Course index](../README.md)
