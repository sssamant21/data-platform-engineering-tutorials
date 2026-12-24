# Chapter 054 — Auditing, Logging and Security Monitoring Lab

**PostgreSQL 18** · [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-051-060.md)

Can you find evidence of a privilege change after the transaction has rolled back? Follow the event from the database to the alert and record what each stage proves. Review [Chapter 054](../chapters/054-postgresql-auditing-logging-and-security-monitoring.md) first.

## 1. Prepare the exercise

Use the reserved Chapter 004 disposable Linux primary as its non-root OS owner. Keep PG_LAB_ROOT exported and credentials.pgpass private. Use Python 3.11+ and psql 18. The runner uses lab_admin on ops_lab at 127.0.0.1 port 55432. It uses loopback SCRAM with TLS disabled. Never use it on a shared or production server. Reserve the ch054 schema and cluster-wide ch054_auditor role name. Confirm there are no concurrent changes or custom event triggers with external side effects.

Before the run, locate the authoritative server log or provider stream. Arrange read access and set a delivery time objective. Use synthetic data only. If pgAudit is in scope, prepare ROLE and DDL coverage as described in the chapter. The runner does not install extensions or change persistent settings.

## 2. Generate evidence

Run the offline tests from the repository root. They simulate SQL output and failures.

~~~bash
python3 -m unittest discover -s postgresql/tests -p test_054_audit.py
~~~

On the reserved primary, run the [event generator](../scripts/054-audit-lab.py).

~~~bash
python3 postgresql/scripts/054-audit-lab.py --reserved-disposable-lab
~~~

The [transaction](sql/054-events.sql) checks the primary identity and rejects collisions. It includes a [read-only snapshot](sql/054-inspect.sql) before raising log_statement from none to ddl for this transaction only. Broader settings stay in effect. The drill creates a NOLOGIN role, schema and table, adds a column, grants schema usage and grants then revokes table SELECT. It checks effective privileges after both changes and rolls back. Run the SQL through the wrapper so the server identity and cleanup checks apply.

## 3. Reconcile local evidence

Open the printed private directory. Require a zero exit code and empty checks.err. The first line of checks.out contains the settings snapshot, timestamp, backend PID and unique application tag. The following lines must be grant-ok, revoke-ok and rollback-ok. The runner writes generation.json only after a fresh connection confirms the role and schema are gone.

Use the timestamp, cluster, PID and session identifier to find the matching records. Use the tag when available. Native ddl logging may omit transaction control statements. The SQL checks document the observed rollback and final state. Finding the GRANT text alone cannot establish durable access.

On failure preserve diagnostics, confirm the session closed and inspect the reserved names before retrying. Never remove an existing role or schema to clear a collision. Retain evidence under the lab retention policy.

## 4. Verify each remaining stage

Record a timestamp, sanitized evidence reference, expected result, observed result and status for each row. Leave untested checks pending. Mark optional coverage out of scope only with a documented reason.

| Stage | Verification |
| --- | --- |
| Native events | Locate CREATE ROLE, CREATE SCHEMA, CREATE TABLE, ALTER TABLE, both GRANTs and REVOKE in the same session. Distinguish executed commands from text embedded in other statements. |
| pgAudit | Match ROLE and DDL records independently of native statement lines. Check command, session, statement and substatement identifiers and available DDL object details. One command may emit several records. |
| Failed authentication | In a separate authorized lab test use one disposable account and one incorrect password via a secure prompt. Confirm a server-side rejection with source, attempted user, time and SQLSTATE. A client timeout proves nothing about authentication. |
| TLS | Use a separate TLS-enabled lab connection with certificate and hostname verification. Inspect ssl, version and cipher in pg_stat_ssl for its own pg_backend_pid(). The runner's plaintext loopback connection cannot pass this check. |
| Central delivery | Match the source records and destination records using session and event identifiers. Compare ingestion time with source time on synchronized clocks. Investigate gaps, duplicates and delays beyond the agreed objective. |
| Alert routing | Replay sanitized events in a test rule environment with and without matching change approval. Require the unapproved case to reach the test responder and retain evidence for the approved case. |
| Retention | Check restricted read access, archive retrieval and expiry using a dated test record. Document any untested retention interval. |

Keep generation, capture, delivery and detection results separate. A successful local run leaves the other stages pending.

[Return to Chapter 054](../chapters/054-postgresql-auditing-logging-and-security-monitoring.md) · [Course index](../README.md)
