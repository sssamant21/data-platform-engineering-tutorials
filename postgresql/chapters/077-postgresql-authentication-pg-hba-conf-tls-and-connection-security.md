# Chapter 077 — PostgreSQL Authentication, pg_hba.conf, TLS and Connection Security

**Track:** PostgreSQL DBRE/SRE | **Baseline:** PostgreSQL 18 | **Status:** [Partial PostgreSQL 18.7 evidence](../REVIEW-071-080.md)

## 1. Mission

Protect PostgreSQL connections with narrowly scoped host-based authentication, SCRAM-SHA-256, TLS server identity validation, protected credentials, controlled certificate rotation and auditable connection tests. Builds on [Chapter 076 — Security Architecture](076-postgresql-security-architecture-roles-and-privileges.md).

**Security invariant:** a valid password must not bypass a requirement for an encrypted, authenticated connection to the intended server.

## 2. Connection security layers

```text
Application / libpq
    -> DNS + network allowlist + firewall
    -> TLS negotiation + certificate validation
    -> pg_hba.conf FIRST matching record
    -> authentication method (SCRAM / certificate / other approved)
    -> LOGIN role and database CONNECT
    -> schema/object grants and optional RLS
```

Authentication is distinct from authorization. TLS encryption without server identity verification does not establish that the client connected to the correct server.

## 3. pg_hba.conf: first match wins

PostgreSQL evaluates records in order. The **first** record matching connection type, database, user and address is selected. If authentication then fails, PostgreSQL does **not** fall through to a later record.

Adapt this TCP fragment to one disposable lab client.

```conf
# TYPE     DATABASE   USER        ADDRESS          METHOD
hostnossl  ch077_lab  all         0.0.0.0/0        reject
hostnossl  ch077_lab  all         ::/0             reject
hostssl    ch077_lab  ch077_app   10.77.0.25/32    scram-sha-256
host       ch077_lab  all         0.0.0.0/0        reject
host       ch077_lab  all         ::/0             reject
```

Only the listed IPv4 app client can use TLS here. IPv6 TCP traffic to this database is denied unless a reviewed IPv6 hostssl exception precedes the terminal rejects. A host rule matches TLS and non-TLS traffic. Earlier records, including included files, can shadow the entire block. Preserve an independent administrative route. Local sockets, other databases and physical replication connections need their own policies. A proxy can change the source address seen by PostgreSQL. Check provider controls for managed services.

### Inspect and validate safely

```sql
SHOW hba_file;
SELECT rule_number,file_name,line_number,type,database,user_name,address,netmask,auth_method,error IS NOT NULL AS parse_error
FROM pg_hba_file_rules ORDER BY rule_number NULLS LAST,file_name,line_number;
```

Inspect parse errors before and after an approved reload. `pg_reload_conf()` signals a reload; verify active behavior using fresh client connections and server logs. Avoid edits that lock out all administrators. Keep an existing privileged session and an independently tested rollback path.

The inspection returns a parse_error flag. If it is true, inspect the raw error privately and keep unredacted file details out of shared evidence. The view reads files currently on disk. It can differ from the last successfully loaded configuration. Follow rule_number across includes and review errors separately because invalid entries can have a null rule number. On Windows, HBA edits apply to subsequent connections immediately. Use offline review before replacing a file. On other systems request a reload through the supported service and check the outcome.

## 4. SCRAM-SHA-256

Use `password_encryption='scram-sha-256'` when creating or rotating password verifiers, then require `scram-sha-256` in HBA for relevant TCP clients. Merely changing `password_encryption` does **not** rewrite existing stored verifiers. Rotate legacy MD5 passwords and confirm driver compatibility before enforcement.

```sql
SET password_encryption = 'scram-sha-256';
\password ch077_app
RESET password_encryption;
```

Use the above in a dedicated interactive psql administrator session on the verified lab. The psql command prompts for the secret. PostgreSQL 18 deprecates MD5 password support. An md5 HBA rule can negotiate SCRAM for a SCRAM verifier, so protocol success alone cannot establish the configured rule.

Never put a real password into repository SQL, terminal history, URLs, logs or screenshots. Prefer a secrets manager and rotation automation. Use `\password` interactively in psql when appropriate to avoid placing plaintext passwords in SQL command history.

## 5. TLS and identity verification

Server-side TLS requires `ssl=on`, a valid private key/certificate and secure filesystem permissions. Validate certificate hostname/SAN, trust chain, expiry and key custody. Prefer client `sslmode=verify-full` with an explicit trusted root CA; `require` encrypts but does not provide the same reliable hostname verification.

Example libpq connection:

```bash
psql -X "host=db.example.internal port=5432 dbname=ch077_lab user=ch077_app sslmode=verify-full sslrootcert=/secure/path/ca.crt gssencmode=disable require_auth=scram-sha-256"
```

The certificate must match the **host** in the connection string. Do not silently downgrade to `sslmode=prefer` or `require` to bypass a verification failure. For local Unix sockets, TLS mode is not a substitute for local peer/OS authentication policy.

For this TLS-specific lab, gssencmode=disable prevents an available GSS-encrypted connection from taking precedence. PostgreSQL 18 libpq's require_auth setting checks the completed authentication exchange. For DNS names verify-full checks DNS SAN entries and falls back to the common name only if there is no DNS SAN. Use explicit SANs. A client using require may also check the chain when a root file exists, but does not verify the hostname.

## 6. Certificate-based client authentication

With ssl_ca_file on the server, a hostssl rule using scram-sha-256 and clientcert=verify-full requires both a trusted, identity-matched client certificate and SCRAM. The cert authentication method uses a trusted client certificate without a password challenge. By default PostgreSQL compares the client certificate's common name with the requested database user, optionally through a map. With clientname=DN it uses the full distinguished name. This is separate from the client's DNS SAN check on the server certificate.

## 7. Connection-string and secret hygiene

- Use dedicated service identities, short-lived credentials where supported, rotation and revocation.
- Avoid `PGPASSWORD` for persistent automation; use managed secrets or a tightly permissioned `PGPASSFILE`.
- Restrict `.pgpass` / passfile permissions; libpq ignores Unix passfiles with group or world access.
- When both host and hostaddr are set, libpq looks up the password by host. Put the exact host, port, database and user ahead of wildcard passfile entries. The first matching line supplies the password.
- Protect certificates, private keys and CA bundles separately.
- Avoid secrets in shell command arguments, environment dumps, connection URIs and CI logs.
- Ensure proxies and connection pools enforce TLS **on each hop**, not just client-to-proxy.
- Monitor session counts, authentication failures and certificate expiry.

## 8. Runtime verification

From an authorized session:

```sql
SELECT a.pid,a.usename,a.client_addr,s.ssl,s.version,s.cipher
FROM pg_stat_activity a
JOIN pg_stat_ssl s USING(pid)
WHERE a.datname=current_database();
```

`pg_stat_ssl.ssl` confirms TLS for the backend connection; it does not prove that the **client** validated the server certificate hostname. Validate client-side `verify-full` separately using trusted/untrusted CA and wrong-hostname tests.

For a direct connection, correlate the fresh backend PID and UTC time with approved authentication logging. Record the method, HBA file and source line when logged. Compare with the ordered rule inventory and actual peer. If logs cannot establish the exact record, label it inferred. With a pooler, test and document each TLS termination point separately.

## 9. Authentication troubleshooting

| Symptom | Likely cause | Safe next step |
|---|---|---|
| No pg_hba.conf entry | Missing matching host/db/user/CIDR/TLS record | Inspect rule order and client source address |
| Password authentication failed | Wrong secret, disabled login or verifier mismatch | Check role LOGIN, rotation and SCRAM compatibility |
| SSL off but hostssl only | Client did not negotiate TLS | Use explicit verify-full; check server SSL |
| Certificate verify failed | Wrong CA, expired cert or hostname mismatch | Repair trust chain/hostname, do not downgrade |
| Peer authentication failed | OS user does not map to database user | Check local HBA and identity mapping |
| Connection refused / timeout | Listener, firewall, DNS or proxy | Check transport before HBA |
| TLS works but query denied | Authorization failure | Audit role membership, CONNECT, schema/table grants |

Do not expose secrets while collecting logs. Review `log_connections`, `log_disconnections` and authentication error logs under approved retention controls.

## 10. Safe change and rollback runbook

1. Inventory current HBA/TLS policy, client drivers, service identities and certificates.
2. Confirm rollback access and preserve the original config securely.
3. Validate certificate chain, hostname and client trust distribution in staging.
4. Add narrow HBA rules **before** removing old ones, with reviewed ordering and expiry plan.
5. Check `pg_hba_file_rules.error`, reload if appropriate, test **new** connections.
6. Verify TLS and authentication from each application/proxy path; test deliberate denials.
7. Rotate passwords/certificates through approved procedures, accounting for connection pools.
8. Remove temporary rules, capture evidence and update the runbook.

## 11. Lab and acceptance

Use [Chapter 077 lab](../labs/077-postgresql-authentication-pg-hba-conf-tls-and-connection-security-lab.md), [read-only SQL](../labs/sql/077-authentication-tls-inspect.sql), [example HBA policy](../labs/config/077-pg-hba-example.conf) and [acceptance scorecard](../labs/acceptance/077-authentication-tls-scorecard.csv).

**PASS requires:** successful approved SCRAM+TLS login; plaintext TCP rejection; invalid CA and hostname rejection; correct first-match HBA ordering; least-privilege role permissions; TLS session visibility; and documented rollback. Full acceptance remains pending.

## References

- <https://www.postgresql.org/docs/18/functions-info.html>

- <https://www.postgresql.org/docs/18/auth-pg-hba-conf.html>
- <https://www.postgresql.org/docs/18/auth-password.html>
- <https://www.postgresql.org/docs/18/ssl-tcp.html>
- <https://www.postgresql.org/docs/18/libpq-ssl.html>
- <https://www.postgresql.org/docs/18/monitoring-stats.html>

- <https://www.postgresql.org/docs/18/view-pg-hba-file-rules.html>
- <https://www.postgresql.org/docs/18/libpq-connect.html>
- <https://www.postgresql.org/docs/18/auth-cert.html>
- <https://www.postgresql.org/docs/18/runtime-config-logging.html>
- <https://www.postgresql.org/docs/18/app-psql.html>
- <https://www.postgresql.org/docs/18/libpq-pgpass.html>

[Previous · 076](076-postgresql-security-architecture-roles-and-privileges.md) · [Course index](../README.md) · [Lab 077](../labs/077-postgresql-authentication-pg-hba-conf-tls-and-connection-security-lab.md) · [Next · 078 — PostgreSQL Row-Level Security, Data Protection and Audit Controls](078-postgresql-row-level-security-data-protection-and-audit-controls.md)
