# Chapter 052 — PostgreSQL Authentication, pg_hba.conf and TLS Security

**Track:** PostgreSQL DBRE/SRE · **Baseline:** PostgreSQL 18 · **Status:** [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-051-060.md)

## 1. Mission

Secure PostgreSQL client connections with explicit host-based authentication, SCRAM-SHA-256 password verification, TLS server identity validation and a reversible change procedure. This chapter follows [Chapter 051 — Security Architecture, Roles and Privilege Boundaries](051-postgresql-security-architecture-roles-and-privilege-boundaries.md).

## 2. Authentication architecture

A TCP client first reaches a listening endpoint. With sslmode=verify-full and GSS encryption disabled, libpq negotiates TLS and checks the certificate chain and server identity before password authentication. Encryption alone gives no assurance that the client verified the hostname. PostgreSQL selects a host-based authentication (HBA) rule for the connection and authenticates the requested identity. Role LOGIN, database CONNECT and object permissions remain distinct checks.

| Question | Evidence | Limitation |
|---|---|---|
| Did the client verify the server? | Trusted CA, expected DNS name and enforced verify-full on a fresh client | A server-side TLS flag cannot reveal the client’s verification policy |
| Is the session encrypted? | Current backend row in pg_stat_ssl | A connection pool can terminate TLS on a different hop |
| Which method authenticated the session? | Required libpq method and the method portion of system_user | A password storage default does not prove authentication |
| What may the role do? | Role membership, effective grants and allowed and denied operations | A successful login alone establishes no table grant |

With a pooler, validate application-to-pooler and pooler-to-database connections separately. The server sees its immediate peer. Use a direct endpoint when testing PostgreSQL HBA behavior.

## 3. pg_hba.conf matching rules

PostgreSQL processes HBA records **in order**, using the first record matching connection type, database, user and client address. If that rule's authentication fails, PostgreSQL does **not** fall through to a later permissive rule. File includes and their ordering matter.

| Connection type | Purpose |
|---|---|
| `local` | Unix-domain socket connections (not ordinary TCP localhost) |
| `host` | TCP, with or without TLS |
| `hostssl` | TCP using SSL/TLS |
| `hostnossl` | TCP without TLS |
| `hostgssenc` / `hostnogssenc` | GSSAPI encryption distinction |

Windows installations generally use TCP for local client connections. A `hostssl` entry requires PostgreSQL server TLS enabled; otherwise it cannot match TLS connections.

**First-match example.** A broad host rule for all users placed before a narrow hostssl rule can accept the same client without TLS. An earlier reject can block the intended TLS client. Check every earlier matching rule, including those in included files. The following fragment applies only to two example identities and assumes the intended policy is TLS-only for appdb.

```conf
# TYPE     DATABASE    USER          ADDRESS           METHOD
hostssl    appdb       app_runtime   10.20.0.0/16      scram-sha-256
hostssl    appdb       app_readonly  10.30.0.0/16      scram-sha-256
host       appdb       app_runtime,app_readonly  0.0.0.0/0  reject
host       appdb       app_runtime,app_readonly  ::/0       reject
```

The final two rules reject other IPv4 and IPv6 TCP attempts for those roles in appdb. They leave other databases, users and local socket access to separate policy. The example allows only the listed IPv4 source ranges. The database keyword replication matches physical replication, while logical replication connects to a named database. Review both paths and preserve independent administrator access.

## 4. SCRAM-SHA-256 and password lifecycle

PostgreSQL 18 deprecates MD5 password support. Check all drivers, poolers, maintenance clients and replication consumers for SCRAM compatibility before rotating passwords. An HBA entry specifying md5 automatically negotiates SCRAM when the role has a SCRAM verifier. An old client can therefore fail immediately after password rotation, before the HBA method changes.

Use `scram-sha-256` for password authentication. Set `password_encryption = 'scram-sha-256'` **before setting/rotating passwords** so new stored verifiers use SCRAM. Merely changing the setting does not convert existing MD5 verifiers; affected roles must rotate their passwords. Avoid `trust`, plaintext `password`, and broad access rules for production.

```sql
SHOW password_encryption;
SELECT rolname,rolcanlogin,rolvaliduntil FROM pg_roles WHERE rolcanlogin ORDER BY rolname;
```

The role validity timestamp limits password authentication. The account can still have other authentication paths. Use managed secret storage and rotation. Never commit database passwords, place secrets directly in command histories or expose `pg_authid.rolpassword` to logs. Password rotation should be tested with connection pools and rolling application restarts.

## 5. TLS server identity and client options

```sql
SHOW ssl;
SHOW ssl_min_protocol_version;
SHOW ssl_cert_file;
SHOW ssl_key_file;
```

For a direct TCP connection, specify a trusted CA bundle and require `sslmode=verify-full`. Use a DNS name present in the certificate’s dNSName subject alternative names. For DNS names, libpq falls back to the common name only when no dNSName SAN is present. Prefer explicit SANs. Supplying host and hostaddr together lets a lab connect to a fixed address while verifying the intended name.

| libpq mode | What the client requires |
|---|---|
| verify-full | TLS, a trusted certificate chain and matching server identity |
| verify-ca | TLS and a trusted chain, with no hostname check |
| require | TLS. A root CA file can also trigger chain verification for compatibility, but hostname checking is absent |
| prefer or allow | An unencrypted connection can be accepted |

When TLS specifically is required, use `gssencmode=disable` to prevent GSS encryption taking precedence. SSL mode does not govern Unix sockets. The lab requires `require_auth=scram-sha-256` and `channel_binding=require` so a successful fresh session must negotiate channel-bound SCRAM over TLS. Check client and server compatibility before requiring this in an application.

**Client certificates.** The client’s sslrootcert authenticates the server. For mutual TLS the server also needs a trusted client CA. On hostssl rules, clientcert=verify-ca checks the client chain, while clientcert=verify-full also checks the client identity against the database role or mapping. Either can be paired with SCRAM. The separate cert authentication method uses a client certificate for authentication. The lab deliberately disables client certificates to isolate the SCRAM test.

## 6. Observability and diagnostics

```sql
SELECT session_user, current_user, split_part(system_user, ':', 1) AS auth_method,
       ssl, version, cipher, bits
FROM pg_stat_ssl WHERE pid=pg_backend_pid();

-- Administrator inspection only. Avoid exporting options or raw error text.
SELECT rule_number, file_name, line_number, type, database, user_name,
       address, netmask, auth_method, error IS NOT NULL AS parse_error
FROM pg_hba_file_rules
ORDER BY rule_number NULLS LAST, file_name, line_number;
```

Rule numbers record evaluation order across included files. Line numbers restart in each file. Invalid rows can have null rule numbers. Inspect the flagged file privately and resolve every parse error. Treat full paths, role lists and network information as sensitive.

The view reads files currently on disk. A clean parse cannot establish what the server last loaded or which rule a session matched. Confirm the intended rule with a fresh connection, the observed source address and protected server authentication logs where available. A successful reload request only confirms that a signal was sent.

## 7. Controlled change procedure

1. Inventory active client paths, poolers, both replication types, administrators, include files and independent recovery access. Preserve known-good files with ownership and permissions.
2. Rehearse the complete candidate configuration on a disposable instance. Test permitted and denied connections from representative networks before deployment. Record the expected differences from baseline.
3. Under an approved change, install the reviewed files. On Unix-like systems inspect the current files for parse errors before reloading. **On Windows, new connections immediately use changed HBA files.** Complete validation before installation there.
4. On Unix-like systems request an approved reload and inspect the logs. Verify the TLS and server settings separately. Some changes such as listen_addresses require restart.
5. Test fresh sessions for administration, replication, monitoring, applications and poolers. Existing connections do not repeat authentication when HBA changes.
6. If required access fails or an unintended path succeeds, restore the complete known-good set through independent access. Reload where required, review logs and repeat both positive and negative controls. File rollback does not reverse a password rotation.

**Abort conditions:** administrative lockout, unknown HBA parse error, certificate mismatch, replication connection failure, widespread authentication errors or unapproved CIDR expansion.

## 8. Common incidents

| Symptom | Possible cause | Investigation |
|---|---|---|
| `no pg_hba.conf entry` | Missing/misordered source, DB or user rule | Check client IP, HBA first match and TLS mode |
| `password authentication failed` | Incorrect secret, verifier mismatch, expired password | Verify role and SCRAM rotation path |
| `certificate verify failed` | CA trust or hostname mismatch | Verify chain, SAN and sslrootcert |
| TLS expected but disabled | Server `ssl=off` or client sslmode | Check server and session `pg_stat_ssl` |
| Replication breaks after change | Replication HBA rule omitted | Inspect walreceiver logs and replication identity |
| Authentication errors after rotation | Stale pooler/application credentials | Roll out secret updates and recycle connections |
| HBA edits appear ignored | File not reloaded or wrong include order | Inspect hba_file and parse diagnostics |

## 9. Lab and acceptance

[Chapter 052 lab](../labs/052-postgresql-authentication-pg-hba-conf-and-tls-security-lab.md) includes read-only SQL diagnostics, a fixed loopback client probe with PowerShell and Bash examples and an HBA/TLS change acceptance checklist. HBA edits and certificate creation remain controlled, manual exercises in a disposable PostgreSQL 18 environment.

**Acceptance:** verified TLS hostname, SCRAM identity, expected HBA match, unauthorized connection rejection, and successful rollback test.

## Official references

- [Client authentication](https://www.postgresql.org/docs/18/client-authentication.html)
- [pg_hba.conf](https://www.postgresql.org/docs/18/auth-pg-hba-conf.html)
- [HBA rule inspection](https://www.postgresql.org/docs/18/view-pg-hba-file-rules.html)
- [Password authentication](https://www.postgresql.org/docs/18/auth-password.html)
- [Connection options](https://www.postgresql.org/docs/18/libpq-connect.html)
- [Password file matching](https://www.postgresql.org/docs/18/libpq-pgpass.html)
- [Session identity](https://www.postgresql.org/docs/18/functions-info.html)
- [TLS session statistics](https://www.postgresql.org/docs/18/monitoring-stats.html)
- [SCRAM](https://www.postgresql.org/docs/18/sasl-authentication.html)
- [SSL support](https://www.postgresql.org/docs/18/ssl-tcp.html)
- [libpq SSL](https://www.postgresql.org/docs/18/libpq-ssl.html)

### Additional primary sources

- [PostgreSQL 18 · pg_roles](https://www.postgresql.org/docs/18/view-pg-roles.html)
- [PostgreSQL 18 · `split_part`](https://www.postgresql.org/docs/18/functions-string.html#FUNCTIONS-STRING-OTHER)

[Previous · 051](051-postgresql-security-architecture-roles-and-privilege-boundaries.md) · [Course index](../README.md) · [Lab 052](../labs/052-postgresql-authentication-pg-hba-conf-and-tls-security-lab.md) · [Next · 053 — PostgreSQL Row-Level Security and Secure Application Access](053-postgresql-row-level-security-and-secure-application-access.md)
