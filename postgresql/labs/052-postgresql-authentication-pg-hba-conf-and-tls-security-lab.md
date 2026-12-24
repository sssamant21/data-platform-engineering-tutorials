# Chapter 052 — Authentication, pg_hba.conf and TLS security lab

**PostgreSQL 18 · Dedicated loopback server only** · [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-051-060.md)

## 1. Prepare an independent instance

Use a disposable local server with PostgreSQL 18 psql and libpq built with TLS, Python 3.11 or later and a trusted local administrator. Keep Chapter 004 unchanged. This exercise requires a separate TLS-enabled server. The [probe](../scripts/052-tls-probe.py) uses one fixed endpoint and never edits configuration.

| Input | Required lab value |
|---|---|
| TCP address and port | 127.0.0.1 on 55452, direct to PostgreSQL |
| Server identity | db.ch052.test in the server certificate DNS SAN |
| TLS | Enable server TLS, install the certificate chain and protect its private key. Permit TLS 1.2 or 1.3 |
| Database and login | ch052_lab and ch052_app with LOGIN, CONNECT and no administrative attributes |
| Authentication | SCRAM verifier for the lab login, set through a secure administrator workflow |
| Client | Absolute PGSSLROOTCERT and PGPASSFILE paths to protected, regular files |

Use a lab-specific password file entry matching db.ch052.test, port 55452, database ch052_lab and login ch052_app. The hostname controls password file matching even with hostaddr set. Use owner-only permissions of 0600 or 0400 on Unix. Restrict the file to its owner with Windows ACLs. The runner cannot verify Windows ACLs. Never store passwords, server private keys or password files in the repository.

## 2. Inspect and protect the baseline

Maintain a separate, tested administrator path and a protected backup of the HBA file and its includes. Configure an authorized direct libpq service named ch052_admin for this lab. Confirm its endpoint first. Run the [administrator inspection](sql/052-inspect.sql) from the repository root in a private terminal.

~~~bash
psql -X -w -v ON_ERROR_STOP=1 -d 'service=ch052_admin' -f postgresql/labs/sql/052-inspect.sql
~~~

Record the expected access decisions before editing. The query reports rule order, source file, line and a parse error indicator. It exits nonzero for a detected parse error. Review full error details privately. The admin connection’s TLS state is specific to that connection.

## 3. Rehearse the HBA change

For a clear rollback comparison, start with a known-good baseline that rejects this lab login over TCP. Verify the independent administrator path first. Review every earlier matching rule. For the candidate policy, place the following scoped fragment before broader TCP rules. Keep administrator, monitoring and replication paths intact.

~~~conf
hostssl  ch052_lab  ch052_app  127.0.0.1/32  scram-sha-256
host     ch052_lab  ch052_app  0.0.0.0/0     reject
host     ch052_lab  ch052_app  ::/0          reject
~~~

The allowed rule covers IPv4 loopback only. Validate the candidate on a disposable copy before installation. On Unix, inspect the installed file, then use the approved reload procedure and inspect logs. On Windows, new connections immediately reflect HBA edits. Keep recovery access open throughout.

## 4. Verify a fresh application session

Use either shell with the two file paths already configured. The client pins the network destination with hostaddr and verifies db.ch052.test using verify-full. The hostname therefore needs no DNS record for this test. Channel binding and SCRAM are required. GSS encryption and client certificates are disabled for this particular probe.

~~~bash
python3 postgresql/scripts/052-tls-probe.py --reserved-tls-lab
~~~

~~~powershell
python postgresql/scripts/052-tls-probe.py --reserved-tls-lab
if ($LASTEXITCODE -ne 0) { throw "PostgreSQL TLS verification failed" }
~~~

The [session query](sql/052-session.sql) runs in a read-only transaction. Require exit zero, database ch052_lab, login and effective role ch052_app, SCRAM, TLS 1.2 or 1.3 and a negotiated cipher. The runner checks client policy through connection options and server observations through SQL. Record the client version, approved CA identifier and matching HBA evidence separately. The probe suppresses raw client diagnostics. Review failures in a private administrator session and correlate server logs by time.

## 5. Distinguish expected rejection from unrelated failure

Use a separate approved test client profile for each manual control. Keep the positive profile unchanged. Test only this disposable instance. A generic nonzero exit is insufficient evidence.

| Control | Expected result | Exclude these misleading results |
|---|---|---|
| Wrong DNS identity with the same loopback address and trusted CA | Client reports a certificate name mismatch | DNS lookup failure or closed port |
| Unrelated trust root with the correct name | Certificate chain validation fails | Missing or unreadable CA file |
| Non-TLS TCP from loopback with no password, no prompt and no GSS encryption | Explicit HBA rejection before authentication | Missing password, channel-binding requirement or client TLS policy blocking the attempt |
| Unapproved role with a dedicated reject rule | Server rejection for that test identity | Role lacks LOGIN or database CONNECT |
| Baseline restored | A new app session is rejected again and independent admin access still works | Old pooled session continues working |

Do not send credentials over an unencrypted connection. For the non-TLS control use a clean profile without a password source, client certificate, required channel binding or automatic retries. If the client requests credentials, stop and review rule order. Check monitoring, pooler and replication connections separately where present.

## 6. Roll back and retain evidence

Restore every changed file, its owner and its permissions. Reload where required. Check parsing, logs and fresh sessions against the baseline. Record operator, UTC time, endpoint, rule number and file location, expected and observed outcome, protocol, cipher and rollback result. Keep detailed records private. Retire lab secrets and the disposable server through the approved local procedure.

## 7. Offline checks

~~~bash
python3 -m unittest discover -s postgresql/tests -p test_052_tls.py
~~~

The suite stubs psql and checks the connection arguments, session results and failure handling. With OpenSSL available it also creates disposable self-signed certificates, checks a matching name, rejects a wrong name and rejects an unrelated trust root. It deletes the temporary files on exit. This local check does not negotiate a PostgreSQL connection. Require separate evidence for live HBA matching, TLS, channel-bound SCRAM, rejected controls and rollback.

[Return to Chapter 052](../chapters/052-postgresql-authentication-pg-hba-conf-and-tls-security.md) · [Course index](../README.md)
