# Chapter 077 — Authentication, HBA, TLS and Connection Security Lab

**PostgreSQL 18 server and libpq 18 · Disposable private network · [Partial PostgreSQL 18.7 evidence](../REVIEW-071-080.md)**

## 1. Preserve administration

Use a fresh, isolated PostgreSQL 18 cluster and an independently verified local administration path. Create a fresh administrator-owned ch077_lab database and a dedicated unprivileged ch077_app LOGIN with no memberships. Restrict access to the lab before assigning a secret. Never test this policy on a shared cluster. Preserve original configuration, include files, certificate paths and permissions securely. Keep an administrator connected and confirm a second administrator can reconnect independently.

In ch077_lab as the lab administrator, create the read-only fixture once. Stop on any collision.

~~~sql
BEGIN;
REVOKE ALL ON DATABASE ch077_lab FROM PUBLIC;
GRANT CONNECT ON DATABASE ch077_lab TO ch077_app;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
CREATE SCHEMA app077;
CREATE TABLE app077.probe(id integer PRIMARY KEY);
INSERT INTO app077.probe VALUES (77);
GRANT USAGE ON SCHEMA app077 TO ch077_app;
GRANT SELECT ON app077.probe TO ch077_app;
COMMIT;
~~~

Use the [chapter's interactive password procedure](../chapters/077-postgresql-authentication-pg-hba-conf-tls-and-connection-security.md) to set a temporary SCRAM secret. Prepare a server certificate with a matching DNS SAN, private key restricted to the server and a trusted lab CA. Verify validity dates, name, chain and leaf fingerprint. Use a separate valid, unrelated CA for the negative test.

## 2. Inspect and apply the policy

Run [administrator inspection](sql/077-authentication-tls-inspect.sql) before and after the approved change. Record the listener, TLS settings, rule order across included files and parse errors. Redact sensitive details. Adapt the [TCP fragment](config/077-pg-hba-example.conf) to one known IPv4 source. Keep the separate administration route outside these rules. Review any earlier host records. The final rejects prevent later broad rules from admitting other TCP clients to ch077_lab.

Use the platform's supported reload procedure. On Windows review the staged file before replacement because subsequent connections see HBA edits immediately. Verify reload logs, fresh administration and the fresh application session. Never deliberately install a broken rule. Practice invalid syntax recovery on an offline copy.

## 3. Positive control

Use Bash from the postgresql directory on the authorized client. Set LAB_IP to the literal server IPv4 address, LAB_DNS to the certificate DNS name, LAB_PORT to the port and CLIENT_IP to the source seen by PostgreSQL. Set TRUSTED_CA and OTHER_CA to absolute paths. Use an isolated client profile with no inherited connection service or credentials. APP_PASSFILE must point to a protected passfile for this exact host, port, database and login. On Unix use mode 0600. EMPTY_PASSFILE is a separate empty private file. Never print either file.

~~~bash
unset PGPASSWORD PGSERVICE PGSERVICEFILE
export PGHOSTADDR="${LAB_IP:?}" PGHOST="${LAB_DNS:?}" PGPORT="${LAB_PORT:?}"
export PGDATABASE=ch077_lab PGUSER=ch077_app PGCONNECT_TIMEOUT=5
export PGSSLMODE=verify-full PGSSLROOTCERT="${TRUSTED_CA:?}" PGGSSENCMODE=disable
export PGPASSFILE="${APP_PASSFILE:?}" PGAPPNAME=ch077_probe
psql -X -w -d "require_auth=scram-sha-256" -v server_ip="$LAB_IP" \
  -v port="$LAB_PORT" -v client_ip="${CLIENT_IP:?}" -f labs/sql/077-session.sql
~~~

Require a zero exit from the [session check](sql/077-session.sql). Save the redacted connection settings, UTC timestamp, PID, observed address, TLS version and cipher. Match the PID to the server authentication log and the HBA file and line if available. Confirm SCRAM succeeded using the required client method. The probe checks the server-reported SCRAM method, rejects direct role memberships and administrative attributes, and disallows CONNECT with grant option. It also rejects column-only INSERT, UPDATE or REFERENCES rights, TRIGGER, MAINTAIN and permission to delegate schema USAGE or column SELECT. A successful read demonstrates only the tested grants. Review additional rights separately via Chapter 076.

## 4. Negative controls

Keep the exported profile above. Run each command individually, inspecting its exit status and specific error. These three probes use no password. PGHOSTADDR keeps the same network destination while PGHOST supplies the identity under test. Confirm wrong.invalid is outside the certificate names.

~~~bash
PGPASSFILE="${EMPTY_PASSFILE:?}" PGSSLMODE=disable psql -X -w -c 'SELECT 1'
PGPASSFILE="$EMPTY_PASSFILE" PGSSLROOTCERT="${OTHER_CA:?}" psql -X -w -c 'SELECT 1'
PGPASSFILE="$EMPTY_PASSFILE" PGHOST=wrong.invalid psql -X -w -c 'SELECT 1'
~~~

| Test | Required observation |
|---|---|
| Plain TCP | Explicit HBA rejection with no encryption. A password prompt or missing password fails this check. |
| Unrelated CA | Certificate chain verification error. A missing CA file is a setup error. |
| Wrong name | Name mismatch against the same reachable server. DNS failure cannot satisfy this gate. |
| Incorrect secret | Use a single deliberate invalid lab secret through a separate protected passfile with the original TLS settings. Require password authentication failure and correlate the matched rule. |
| Other source | From a second authorized lab host outside the allowed address, use trusted TLS without a password. Require HBA rejection. A firewall timeout leaves HBA unverified. |
| IPv6 | On an IPv6-capable lab route repeat with the verified IPv6 destination and same DNS identity. Require the designed rejection. Otherwise leave the gate unverified. |

Record SQLSTATE when available and the specific libpq diagnostic otherwise. Authentication against the selected record ends on failure. Never add a permissive fallback for this exercise. Repeat the positive control after each change.

## 5. Rotation, rollback and cleanup

Rotate the lab secret interactively and update the protected passfile. Confirm a new session works and one fresh connection using the retired secret fails. Existing sessions may persist. Replace the leaf certificate using the supported service procedure, verify the served fingerprint changed and repeat full verification. If replacing the CA, deploy overlapping trust before switching and retire old trust only after clients migrate.

Restore the original lab configuration through the independent admin route while network isolation remains enforced. Check errors and fresh approved access. Keep redacted evidence in the [scorecard](acceptance/077-authentication-tls-scorecard.csv). Retire the disposable cluster and temporary credentials. Mark skipped or ambiguous cases NOT VERIFIED.

[Return to Chapter 077](../chapters/077-postgresql-authentication-pg-hba-conf-tls-and-connection-security.md) · [Course index](../README.md)
