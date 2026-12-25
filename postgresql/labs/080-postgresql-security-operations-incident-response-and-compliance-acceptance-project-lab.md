# Chapter 080 — Security Operations and Incident Response Acceptance Lab

**PostgreSQL 18 · Disposable fixtures · [Partial PostgreSQL 18.7 evidence](../REVIEW-071-080.md)**

## 1. Prepare the assessment

Use independent, fresh fixtures for Chapters 076–079. Several exercises own their own schema, login and cleanup lifecycle. Run this chapter's checks before each fixture is retired. Use synthetic data, restricted log collection and a separate evidence store. Record versions, scope, authorization, owners, clock uncertainty, response deadlines, rollback, independent administration and recovery targets. Never inject faults into production.

From the postgresql tutorial directory run [inspection SQL](sql/080-security-incident-inspect.sql) in a fresh authorized session per fixture before and after each case. Set ADMIN_SERVICE to a verified direct TLS service. Require appropriate access to HBA and monitoring views. A provider restriction leaves a gap that requires equivalent external evidence.

~~~bash
psql -X "service=${ADMIN_SERVICE:?}" -f labs/sql/080-security-incident-inspect.sql
~~~

Restrict raw output. HBA inventory reflects files on disk. Confirm active behavior with fresh sessions. This script reports policy metadata only. Review full expressions securely in Chapter 078. Capture UTC time, database and instance identity with each snapshot.

## 2. Authentication and privilege incidents

**A — Authentication.** Use the [Chapter 077 controls](077-postgresql-authentication-pg-hba-conf-tls-and-connection-security-lab.md) to correlate one rejected disposable login and a successful authorized connection with the receiver. Check the actual rejection reason and independently confirm that no secret reached the evidence pack. Use synthetic alert inputs for a repeated-failure scenario.

**B — Privilege drift.** Use the empty administrator-owned app.other_creator control table in the [Chapter 076 fixture](076-postgresql-security-architecture-roles-and-privileges-lab.md). Verify the dedicated analyst has schema access, both control_read and control_column_read false and expected_read true. Confirm there are no pre-existing table or column SELECT grants to the analyst. A table-level REVOKE can also remove corresponding direct column grants. Stop if these conditions differ. Use the verified ch076_lab administrator with a second recovery session. Apply only this approved test change.

~~~sql
GRANT SELECT ON app.other_creator TO ch076_analyst_login;
~~~

Capture the drift alert and rerun inspection. Require control_read and control_column_read both true. Immediately restore the original grant state even if detection fails.

~~~sql
REVOKE SELECT ON app.other_creator FROM ch076_analyst_login;
~~~

Require control_read and control_column_read both false again. On the same empty control table, test a narrower change separately. Confirm there are no pre-existing column grants. Commit the grant, rerun inspection in a fresh session and require control_read false with control_column_read true. Restore the baseline immediately even if the observation fails.

~~~sql
GRANT SELECT (id) ON app.other_creator TO ch076_analyst_login;
~~~

After the observation run the cleanup as the same administrator.

~~~sql
REVOKE SELECT (id) ON app.other_creator FROM ch076_analyst_login;
~~~

Verify both flags are false again. Run fresh analyst and application login tests from Chapter 076. Verify expected denials and permitted CRUD. Investigate any surviving access path and keep the fixture isolated.

## 3. Tenant isolation and credential containment

**C — Isolation.** Run both independent [Chapter 078 login tests](078-postgresql-row-level-security-data-protection-and-audit-controls-lab.md). Each tenant sees its sole seed and modifies its own probe. Targeting hidden rows with UPDATE or DELETE must affect zero rows. A cross-tenant INSERT or reassignment must produce 42501 for the intended policy reason. Verify column denial separately. Stop and mark FAIL on cross-tenant exposure. Preserve redacted evidence and independently check both seeds.

**D — Rotation.** Follow the [Chapter 079 workflow](079-postgresql-encryption-secrets-management-and-security-hardening-lab.md). Verify a fresh authorized connection, the retired version's rejection on the same authentication path, pool recycling and existing session disposition. Test the trusted TLS path and distinct wrong-host and untrusted-CA errors. Record effective containment time separately from approval time. Never restore an exposed secret.

## 4. Audit delivery interruption

**E — Delivery.** Use an isolated test receiver with an independent heartbeat and timed restoration. Keep source logging active. Generate one uniquely labeled synthetic event before, during and after a bounded interruption of the lab forwarding path. Record the alert, delivery recovery, queue drain and clearance. Save one source record per probe independently. Filter the receiver export to the same test stream and event type. Preserve duplicates. Use receipt time from the destination, since copied source timestamps cannot establish delivery delay.

Use the following example as source.csv. Use receiver.csv with the same columns and actual arrival times. Use only opaque run IDs and synthetic labels. UTC timestamps have one-second precision. Separate the three stages by at least one second.

~~~csv
run_id,event_id,utc
lab080,before-001,2026-01-01T10:00:00Z
lab080,during-001,2026-01-01T10:00:10Z
lab080,after-001,2026-01-01T10:00:20Z
~~~

Example receiver.csv with a delayed event.

~~~csv
run_id,event_id,utc
lab080,before-001,2026-01-01T10:00:01Z
lab080,after-001,2026-01-01T10:00:21Z
lab080,during-001,2026-01-01T10:00:42Z
~~~

~~~bash
python3 scripts/audit_delivery_080.py source.csv receiver.csv 30
~~~

The [offline comparison](../scripts/audit_delivery_080.py) flags during-001 because 32 seconds exceeds this illustrative 30-second budget. Replace it with the approved threshold. Exit 0 means no discrepancies in the supplied sample, 1 indicates findings and 2 indicates invalid input. The earliest receipt determines delay. Investigate missing, unexpected, duplicated, late or clock-conflicting records separately. Record the observation cutoff. A missing event may still be queued. Incomplete source logs or uncertain clocks prevent a definitive claim. Synthetic comparisons alone cannot verify coverage of actual database events.

## 5. Restore and close

**F — Encrypted recovery.** Use Chapter 079's independent recovery identity and isolated target. Verify a known marker after replay, historical key access, WAL continuity and integrity. Never disable a key to simulate loss. Compare approved objectives with the supported recovery point and sustained application recovery. A restore duration alone cannot establish end-to-end RTO.

Complete the [scorecard](acceptance/080-security-acceptance-scorecard.csv) and [incident evidence record](acceptance/080-security-incident-evidence-template.md). Document containment, residual risks, failed attempts and owners. Leave unexecuted or tabletop-only controls NOT VERIFIED. Obtain human signoff only for evidenced results. Retire isolated fixtures after preserving evidence.

[Return to Chapter 080](../chapters/080-postgresql-security-operations-incident-response-and-compliance-acceptance-project.md) · [Course index](../README.md)
