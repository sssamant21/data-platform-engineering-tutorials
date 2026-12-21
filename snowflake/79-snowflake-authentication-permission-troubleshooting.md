# Chapter 79 — Snowflake Authentication & Permission Troubleshooting

## 79.1 Identify the first failed operation

A service can reach Snowflake, authenticate and still fail its first query. Conversely, an application can label a failure during role selection as a login failure. Start with a single failing request and find the last operation that succeeded.

| Symptom | Collect first | Next step |
| --- | --- | --- |
| No established session | Client stage, target account, UTC time and login event | §§79.16–21 |
| Service stopped after credential rotation | New connection result, secret version and public-key fingerprints | §§79.22–26 |
| Browser or OAuth flow fails | Issuer, client, integration and policy decision | §§79.27–32 |
| Login succeeds but SQL fails | Query ID and original effective session context | §§79.33–51 |
| Only newly deployed objects fail | Existing grants, creation history and future-grant scope | §§79.53–58 |
| Need practice without an account | Synthetic decision exercise | §79.124 |

Use the [production administration runbook](75-snowflake-production-administration-runbook.md) to verify the target and authorization. Names are illustrative. Replace angle-bracket placeholders with approved identifiers. Never run the chapter as one script. Record evidence before changing session state. Run privileged inspections in a separate authorized session. Keep raw errors, identity metadata and source addresses in restricted tooling.

## 79.2 Authentication

Authentication establishes which identity is signing in. The approved method can include federated sign-in, key-pair authentication, OAuth or workload identity. Confirm the method the affected client actually used.

## 79.3 Authorization

Authorization determines whether the authenticated identity may perform a specific operation. Evaluate the active role hierarchy, secondary roles, applicable direct grants, object type and policies in the affected session.

## 79.4 Critical Difference

If a user cannot authenticate, granting `SELECT` will not solve the
problem.

If authentication succeeds but the user cannot query a table, resetting
the password will not solve the problem.

## 79.5 Choose the evidence source

When login fails there is no application session in which to run context SQL. An authorized operator checks login history separately. When login succeeds, capture §§79.9–10 through the affected application connection before changing the role, database, schema or warehouse. For a pooled client, correlate the same physical session with the failing request.

## 79.6 Build a restricted incident record

| Record | Include |
| --- | --- |
| Scope | Environment, account, region, workflow, impact and owner |
| Timeline | Last known success, first failure and deployment times in UTC |
| Identity | User object, login name, client version and authentication method |
| Session | Primary and secondary roles, warehouse, database and schema |
| Operation | Object type, fully qualified name, requested privilege and query ID if issued |
| Evidence | Sanitized error code, login event reference and restricted evidence location |

Exclude tokens, passwords, secrets, private keys, raw SQL values and patient identifiers.

## 79.7 Patient360 example

A production API uses key-pair authentication as SVC_PATIENT360. Its expected primary role is PATIENT360_APP_ROLE and its warehouse is PATIENT360_APP_WH. The last confirmed fresh connection was at 13:45 UTC. New connections begin failing at 14:00 UTC. Sections 79.99–106 cover this scenario. The new-table incident in §79.107 is independent.

## 79.8 Never Start by Granting ACCOUNTADMIN

Do not troubleshoot access by giving the user `ACCOUNTADMIN` or broad
privileges. This can hide the real problem and violate least privilege.

## 79.9 Verify Session Context

```sql
SELECT
    CURRENT_USER(),
    CURRENT_ROLE(),
    CURRENT_SECONDARY_ROLES(),
    CURRENT_WAREHOUSE(),
    CURRENT_DATABASE(),
    CURRENT_SCHEMA();
```

## 79.10 Verify Account

```sql
SELECT
    CURRENT_ORGANIZATION_NAME(),
    CURRENT_ACCOUNT_NAME(),
    CURRENT_REGION();
```

Always verify the correct account and environment.

## 79.11 Find the intended user object

```sql
SHOW USERS LIKE 'SVC_PATIENT360';
```

Underscores in LIKE match single characters. Confirm the exact NAME and LOGIN_NAME. Missing or redacted properties can reflect limited visibility. Request evidence from the identity owner before concluding that the account was removed.

## 79.12 Specific User

Confirm that the user object exists and review login name, type, disabled/lock state, authentication configuration, default role and default warehouse using an authorized role:

```sql
DESC USER SVC_PATIENT360;
SHOW PARAMETERS IN USER SVC_PATIENT360;
```

The login name and user object identifier can differ. Inspect results within the secure incident workspace; do not share raw authentication configuration or personal metadata.

## 79.13 User Disabled

If the identity is disabled or restricted, determine why before
re-enabling it. Do not automatically enable a disabled production
identity.

## 79.14 Password-related failures

For an approved human password workflow, verify the account identifier, login name, lock status, password expiry, authentication policy, MFA enrollment and driver support. Stop automated retries when a credential is rejected repeatedly. Check the user type before considering any reset.

## 79.15 Do Not Log Passwords

Never ask users to paste passwords into Slack, incident tickets, email,
chat, logs, or shell history.

## 79.16 Login History

Snowflake login history is one of the most useful sources for
authentication investigations.

Use the appropriate `LOGIN_HISTORY` interface for the incident window.

## 79.17 Compare recent and historical login events

For immediate investigation replace OPS_DB with an authorized database. Use the verified login identifier for the affected client. This example assumes the login and user object share the same spelling.

```sql
SELECT event_timestamp, event_id, is_success, error_code, reported_client_type
FROM TABLE(OPS_DB.INFORMATION_SCHEMA.LOGIN_HISTORY_BY_USER(
    USER_NAME => 'SVC_PATIENT360',
    TIME_RANGE_START => DATEADD('hour', -1, CURRENT_TIMESTAMP()),
    RESULT_LIMIT => 1000
))
ORDER BY event_timestamp DESC
LIMIT 50;
```

If Snowflake could not identify the user, a user-specific filter can miss the attempt. In a restricted monitoring session inspect recent unresolved failures without exporting IP addresses or error messages.

```sql
SELECT error_code, COUNT(*) AS unresolved_attempts
FROM TABLE(OPS_DB.INFORMATION_SCHEMA.LOGIN_HISTORY(
    TIME_RANGE_START => DATEADD('minute', -15, CURRENT_TIMESTAMP()),
    RESULT_LIMIT => 10000
))
WHERE user_name IS NULL AND is_success = 'NO'
GROUP BY error_code
ORDER BY unresolved_attempts DESC;
```

These table functions cover up to seven days. Results depend on privileges and the function limit applies before the outer filter. An unresolved event cannot be assigned to a particular service from this count alone. For comparison, use the delayed view over a closed 24-hour window.

```sql
SELECT DATE_TRUNC('hour', event_timestamp) AS event_hour,
       is_success, error_code, COUNT(*) AS attempts
FROM SNOWFLAKE.ACCOUNT_USAGE.LOGIN_HISTORY
WHERE user_name = 'SVC_PATIENT360'
  AND event_timestamp >= DATEADD('hour', -26, CURRENT_TIMESTAMP())
  AND event_timestamp < DATEADD('hour', -2, CURRENT_TIMESTAMP())
GROUP BY DATE_TRUNC('hour', event_timestamp), is_success, error_code
ORDER BY event_hour DESC;
```

Account Usage can lag up to two hours. Record the reporting time zone. Compare client and identity-provider timestamps before interpreting an empty result.

## 79.18 Authentication Investigation

Determine whether login was attempted, whether Snowflake received it,
whether it succeeded, which client and source IP were used, the error
code/message, and whether failures began suddenly. For supported failed External OAuth, SAML or key-pair logins, capture the failure UUID from the client error and use an authorized administrator with MONITOR privilege:

```sql
SELECT SYSTEM$GET_LOGIN_FAILURE_DETAILS('<failure-uuid>');
```

The failure UUID is not the query ID or numeric login EVENT_ID. Restrict error JSON access; it may include sensitive identity/network information.

## 79.19 Source IP

If the same user succeeds from one network and fails from another,
investigate network policy, private connectivity, proxy, NAT, VPN,
firewall, and DNS.

## 79.20 Check the policy for the actual request

For ordinary network-policy evaluation, a policy on the security integration takes precedence over the user policy, which takes precedence over the account policy. Snowflake OAuth token requests normally consider the integration and account policies. The built-in `SNOWFLAKE$LOCAL_APPLICATION` integration also enforces the user policy for token requests. Identify which request failed before recommending a policy change. Review private endpoint rules where applicable. Preserve an independently tested administrative path and a rollback plan. Do not detach a policy for troubleshooting.

## 79.21 Compare successful and failed paths

Compare the expected egress address or private endpoint with the actual route from each affected deployment. A NAT, proxy or DNS change can alter the observed path. Share only the scope and decision in general incident updates.

## 79.22 Key-pair authentication

The application uses a private key held in its protected runtime. Snowflake verifies the signed authentication token against a registered public key for the intended user. A successful pooled query can continue after a credential change. Test a newly established connection to verify rotation.

## 79.23 Identify the failing stage

If the client cannot read or decrypt the key, check secret delivery, file permissions, supported encoding and passphrase configuration with the service owner. If Snowflake rejects the submitted token, correlate the failure UUID with the target account, user, registered public key and clock. Avoid printing credentials or signed tokens.

## 79.24 Plan an overlapping rotation

1. Inventory all consumers and inspect both public-key slots with DESC USER. Stop if neither slot is available and coordinate with the credential owner.
2. In an approved change, register the new public key in the vacant slot. Retain the existing trusted key while clients migrate.
3. Deploy the new secret version to a canary instance and establish a fresh connection from its normal runtime. Confirm the expected role and an approved read.
4. Move remaining instances and scheduled jobs. Check each new connection and watch for errors across a complete workload cycle.
5. Remove only the obsolete public key after confirming migration. Reconcile the deployment record and credential inventory.

For suspected compromise follow Security-led containment immediately. The overlap procedure assumes both credentials remain trusted.

## 79.25 Key Verification

Confirm expected user/public key, application secret version, deployment
version, rotation timestamp, last successful login, and first failed
login.

Correlate failures with credential rotation. Inspect the `RSA_PUBLIC_KEY_FP` and `RSA_PUBLIC_KEY_2_FP` properties from DESC USER and compare with the SHA-256 fingerprint derived from the application's public key following the official key-pair guide. Do not export the private key or send it through tickets. If compromise is suspected, follow security incident containment instead of extending use of a compromised key.

## 79.26 Secret Manager

When credentials are stored in a secret manager, investigate secret
path/version, rotation, application access, deployment synchronization,
environment variables, and mount/injection behavior.

Do not expose secret values.

## 79.27 OAuth Failure

Potential causes include expired/invalid tokens, wrong audience or
issuer, incorrect integration, unauthorized role, clock skew, token
scope, or client configuration. Distinguish Snowflake OAuth from External OAuth; validate issuer, audience, expiry, signature/key set, integration enablement, mapping and permitted role/scope in the appropriate issuer configuration. Do not paste bearer tokens into online decoders or logs.

## 79.28 Trace OAuth stages

Separate token issuance at the authorization server, acceptance by Snowflake, role selection and SQL execution. Record the first failure with its timestamp and sanitized error code. A token issued successfully can still request a role outside the permitted integration scope.

## 79.29 SSO Failure

Possible causes include identity-provider outage, federation
configuration, certificate issue, user mapping, MFA, browser/session
issue, incorrect account URL, and network policy.

## 79.30 SSO Scope

If one user fails, investigate user-specific configuration. If all SSO
users fail, investigate federation, IdP, or account-wide configuration.

## 79.31 MFA Investigation

Determine authentication method, client compatibility, enrollment state,
policy, and recent policy changes.

Do not bypass MFA controls merely to restore convenience.

## 79.32 Match identity type and authentication policy

Use TYPE = PERSON for human identities and follow the account’s MFA and SSO requirements. Under Snowflake’s enforced strong-authentication policy, passwords alone cannot authenticate human users. Use TYPE = SERVICE for machine identities and an approved noninteractive method supported by the client. SERVICE users cannot authenticate with passwords. Check the account’s Strong Authentication Hub and user type when investigating legacy credential failures. Do not introduce LEGACY_SERVICE as a recovery path.

## 79.33 Classify a post-login failure

A successful login establishes authentication. The subsequent error might involve role activation, a missing object, warehouse availability, invalid SQL or authorization. Identify the actual failed operation before proposing any grant.

## 79.34 Capture effective roles

```sql
SELECT CURRENT_ROLE(), CURRENT_SECONDARY_ROLES();
```

Inspect both the requested setting and the active roles. CURRENT_SECONDARY_ROLES lists activated directly granted roles. It does not enumerate their descendants. Compare with the approved application configuration and the hierarchy below.

## 79.35 Find the expected account role

```sql
SHOW ROLES LIKE 'PATIENT360_APP_ROLE';
```

Verify the exact name. A visible role can still be unavailable to the service user.

## 79.36 Inspect the user’s grants

```sql
SHOW GRANTS TO USER SVC_PATIENT360;
```

Check which roles are directly available and whether direct object grants exist. PUBLIC is implicit. Direct user privileges contribute to authorization only when secondary roles are set to ALL. Record the actual setting. Enabling every available role to make a query pass can conceal the missing application permission.

## 79.37 Inspect grant direction

```sql
SHOW GRANTS TO ROLE PATIENT360_APP_ROLE;
SHOW GRANTS OF ROLE PATIENT360_READ_ROLE;
```

TO shows what the application role receives. OF shows which principals receive the reader role. Look for the approved edge from the reader role to its parent application role.

## 79.38 Follow inherited privileges

```sql
SHOW GRANTS TO ROLE PATIENT360_APP_ROLE INCLUDE HIERARCHY;
```

If PATIENT360_READ_ROLE is granted to PATIENT360_APP_ROLE, the application role inherits the reader’s privileges. Inspect the grantee on each relevant row, including any nested database roles. If the client or account does not support hierarchy expansion, follow the grants to each child role individually. A hierarchy listing alone cannot prove which roles the failed session activated.

## 79.39 Default Role

A user may authenticate successfully but begin with a role that lacks
required privileges.

## 79.40 Isolate a role in a disposable session

**Optional lab only.** First preserve the original role settings. Use an existing authorized training identity in a fresh connection outside the application pool.

```sql
USE ROLE <LAB_APPLICATION_ROLE>;
USE SECONDARY ROLES NONE;
SELECT CURRENT_ROLE(), CURRENT_SECONDARY_ROLES();
```

Repeat the approved synthetic read and close the connection. NONE leaves inherited privileges of the primary role available. A change in outcome points to a different effective privilege set. Investigate the intended model before modifying any grants. CREATE authorization comes from the primary role and its hierarchy.

## 79.41 Warehouse Privilege

For a warehouse-backed SELECT use USAGE on the warehouse, directly or through the effective role hierarchy. OPERATE is for operational control and is not a routine application requirement. Some metadata operations do not require warehouse compute.

## 79.42 Warehouse Failure

If a user can connect and see the database but cannot use the warehouse,
investigate warehouse grants.

## 79.43 Show Warehouse Grants

```sql
SHOW GRANTS ON WAREHOUSE PATIENT360_APP_WH;
```

## 79.44 Trace the read path

For a warehouse-backed table read, inspect each layer separately. The next checks are read-only. Use a grant reviewer with authorized visibility. A role missing from a direct object grant list may still have access through a child role.

## 79.45 Inspect database access

```sql
SHOW GRANTS ON DATABASE DAP;
```

Look for USAGE through an approved role path or privileges that already provide the required access. Verify the object belongs to the intended account.

## 79.46 Inspect schema access

```sql
SHOW GRANTS ON SCHEMA DAP.L2;
```

Verify access to the exact parent schema. Check managed access status before choosing the grant administrator.

## 79.47 Inspect table access

```sql
SHOW GRANTS ON TABLE DAP.L2.EMPI;
```

Check for SELECT through the approved reader role. If the object is a view, inspect SHOW GRANTS ON VIEW for the exact view. Avoid granting access to underlying tables simply to make a view query succeed.

## 79.48 Evaluate a minimal reader role

| Resource | Common privilege | Check |
| --- | --- | --- |
| PATIENT360_APP_WH | USAGE | Role path, warehouse state and monitor |
| DAP | USAGE | Intended database |
| DAP.L2 | USAGE | Intended schema and grant authority |
| DAP.L2.EMPI | SELECT | Object type and active role path |

These are typical grants for a minimal reader. Evaluate equivalent effective access, including inheritance, before requesting a change. If required, the authorized grantor should add only the missing privilege to the approved role. Capture the before-state so rollback removes only the new change.

## 79.49 Object Does Not Exist or Not Authorized

Snowflake may intentionally avoid revealing object existence when the
active role lacks access.

Therefore, an "object does not exist or not authorized" message does not
always mean the object is absent.

## 79.50 Check Context

Verify database, schema, object name, and role.

## 79.51 Use a zero-row authorization check

Run only against a verified, authorized target in the intended application context. The example requests no records.

```sql
SELECT 1 AS access_probe
FROM DAP.L2.EMPI
WHERE 1 = 0;
```

Successful completion with zero rows is expected. A constant predicate can avoid data access. Verify warehouse execution, masking, row policies and the required business workflow separately with an approved synthetic record. Never infer data correctness from this check.

## 79.52 Check identifier case without creating objects

Under default identifier handling, unquoted EmpiData resolves to EMPIDATA. A quoted mixed-case identifier such as `"EmpiData"` preserves case. Compare deployed DDL and the exact client SQL. Inspect QUOTED_IDENTIFIERS_IGNORE_CASE if behavior differs. Avoid changing account-wide identifier settings to repair one query.

## 79.53 Future Grants

A role may access existing tables but fail on newly created tables when
future grants are missing or incorrect.

## 79.54 Typical Future-Grant Symptom

```text
Yesterday's tables work.
Today's newly created table fails.
```

Investigate future grants and ownership.

## 79.55 Compare existing and future grants

```sql
SHOW FUTURE GRANTS IN DATABASE DAP;
SHOW FUTURE GRANTS IN SCHEMA DAP.L2;
SHOW FUTURE GRANTS TO ROLE PATIENT360_APP_ROLE INCLUDE HIERARCHY;
SHOW GRANTS ON TABLE DAP.L2.EMPI_V2;
```

Compare the object type, creation time, actual grants and intended recipient. Schema-level future grants for the same object type take precedence over database-level future grants, even when they target different roles. A future grant does not repair an existing object retroactively. Review whether the application is supposed to read every future table before proposing a scope change.

## 79.56 Managed Access Schema

Managed access schemas centralize grant management. In a managed access schema, only its owner or a role with MANAGE GRANTS can administer object grants/future grants, not solely the individual object's owner. Inspect schema configuration before granting.

## 79.57 OWNERSHIP

Ownership is powerful. Do not transfer ownership simply to fix a SELECT
failure.

## 79.58 Ownership Investigation

Determine who owns the database, schema, and object, and who is
authorized to grant access.

## 79.59 Views

A role with SELECT on a standard view and appropriate parent access normally does not need direct SELECT on underlying tables. Investigate view-owner access, valid dependencies and masking/row-access policies. Do not grant underlying-table access just to bypass the view boundary.

## 79.60 Secure Objects

Do not weaken secure-view or secure-sharing controls merely to
troubleshoot access.

## 79.61 Stored Procedures

The object privilege for calling a Snowflake stored procedure is USAGE (not EXECUTE). Inspect the exact procedure signature, parent access and execution mode. Caller-rights procedures use the caller's privileges; owner-rights procedures generally use the owner's privileges; restricted caller rights may further limit the effective rights. Do not switch the execution mode merely to bypass an authorization error.

## 79.62 Functions

Verify USAGE on the specific UDF/external-function signature and appropriate parent access. The function owner needs access to referenced objects; callers generally do not need direct privileges on those objects. Verify any integration-specific requirements.

## 79.63 Stage Authorization

For loading/unloading, distinguish USAGE on external stages from READ/WRITE on internal stages (as applicable), named file-format USAGE, target/source privileges and warehouse USAGE. Integration usage may be required for creating or configuring an external stage; do not automatically grant integration USAGE to a role that only uses an existing stage. Check cloud permissions separately.

## 79.64 Task Authorization

Task failures may be caused by execution-role privileges even when the
task owner can manually execute similar SQL under another role.

Always identify the actual automation context. For owner-run tasks, the owner requires EXECUTE TASK at account level, appropriate object privileges, and USAGE on user-managed warehouse or EXECUTE MANAGED TASK for serverless tasks as applicable. Check the actual task execution identity if configured differently.

## 79.65 Document each service identity

Record the service owner, environment, authorized workload, identity type, approved roles, warehouse, necessary objects, authentication method, rotation schedule and escalation contact. Keep credentials and private material in approved secret storage.

## 79.66 Avoid Shared Service Users

Shared credentials make it difficult to determine who used the account,
which application/deployment/secret was involved, and who rotated the
credential.

## 79.67 Constrain the remediation

A reader of DAP.L2.EMPI needs an approved read path. Avoid granting administrative roles, object ownership, schema creation rights or global grant management for this workload.

## 79.68 Troubleshooting Least Privilege

Determine the missing privilege and grant only that privilege through
the approved role model.

## 79.69 Reproduce safely

Use an owner-operated canary from the same deployment environment with equivalent identity, network path, role settings and warehouse. Never request a copy of an application credential. Compare a permitted synthetic read with an approved negative control on a dedicated lab object. Stop if the negative control unexpectedly succeeds.

## 79.70 Application Context

An engineer successfully querying `DAP.L2.EMPI` as an administrator does
not prove `SVC_PATIENT360` using `PATIENT360_APP_ROLE` can execute it.

## 79.71 Query History

Use query history to identify user, role, warehouse, query, error, and
time for failed operations.

## 79.72 Find recent failed operations

Use an approved monitoring role and replace OPS_DB with an accessible database. Look for a failed statement in the same session and time window as the application trace.

```sql
SELECT query_id, session_id, role_name, warehouse_name,
       start_time, error_code,
       CASE WHEN error_message ILIKE '%SQL execution canceled%' THEN 'CANCELED'
            WHEN LOWER(execution_status) = 'failed_with_incident' THEN 'INCIDENT'
            ELSE 'REVIEW_ERROR' END AS review_category
FROM TABLE(OPS_DB.INFORMATION_SCHEMA.QUERY_HISTORY_BY_USER(
    USER_NAME => 'SVC_PATIENT360',
    END_TIME_RANGE_START => DATEADD('hour', -1, CURRENT_TIMESTAMP()),
    END_TIME_RANGE_END => CURRENT_TIMESTAMP(),
    RESULT_LIMIT => 10000
))
WHERE LOWER(execution_status) IN ('failed_with_error', 'failed_with_incident')
   OR error_message ILIKE '%SQL execution canceled%'
ORDER BY start_time DESC
LIMIT 50;
```

Inspect the sanitized failure reason in restricted tooling. A failed SQL statement alone cannot establish a missing grant. The table function applies its result limit before the outer filter. For older evidence use SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY with its own fail and incident status labels and allow up to 45 minutes of latency.

## 79.73 Last Successful Query

Identify the last successful and first failed query, then correlate with
grant/role/key/deployment/network/policy/object/ownership changes.

## 79.74 Check object identity after replacement

A new table can have the same fully qualified name as the previous table while carrying a different grant set. Inspect the deployed statement, object identity, creation time, grant-copy behavior where applicable and the actual grants on the current object.

## 79.75 Deployment-Induced Access Failure

A deployment may create/swap/recreate objects or change ownership
without restoring required grants.

## 79.76 Reconcile emergency access with infrastructure code

For managed privileges use the [Terraform workflow](73-snowflake-terraform-infrastructure-as-code.md). Preserve the original grant path. After emergency restoration, decide whether the change should expire or enter reviewed configuration. Verify the resulting plan and test both allowed and denied operations.

## 79.77 Privilege Revocation

If access suddenly stops, investigate REVOKE operations, role hierarchy
changes, ownership transfers, object recreation, future-grant changes,
IaC deployments, and security remediation.

## 79.78 Use timing to test a hypothesis

An infrastructure deployment at 13:55 UTC and authorization failures at 14:00 UTC establish an investigation window. Inspect the applied change, affected object and grant differences. If the deployment changed an unrelated role, continue investigating. Record the root cause only after the evidence connects the change to the failing operation.

## 79.79 Wrong Environment

Always verify the expected production account rather than accidentally
troubleshooting staging.

## 79.80 Wrong Role

The connection can succeed while the session uses an unexpected role.
Log non-sensitive session context for important service connections.

## 79.81 Wrong Warehouse

If the role has access to `PATIENT360_APP_WH` but configuration
specifies `PATIENT360_ETL_WH`, authorization may fail despite otherwise
correct grants.

## 79.82 Wrong Database or Schema

Applications that depend on session context rather than fully qualified
names can produce misleading object errors when database/schema context
is wrong.

## 79.83 Connection String

Validate account identifier, username, authentication method, role,
warehouse, database, schema, region, and private endpoint where
applicable.

Never log secret values.

## 79.84 Client Version

Capture driver, version, runtime, and authentication method. Old or
incompatible clients can occasionally contribute to authentication
problems.

## 79.85 Clock

Token-based mechanisms depend on correct time. Significant clock skew
can break authentication.

## 79.86 Network

If recent login history and client/IdP telemetry show no corresponding attempt, investigate DNS, firewall, proxy, routing, private connectivity, TLS and client behavior. Rule out history delay, role visibility and unresolved login names first. Do not disable TLS certificate validation.

## 79.87 Private Connectivity

Verify DNS, endpoint, routing, security rules, network policy, and TLS
behavior.

## 79.88 Authentication Incident

Examples: user cannot log in, token rejected, key-pair failure, SSO
failure, network-policy block.

## 79.89 Authorization Incident

Examples: login works but warehouse/object/CREATE/DML access is denied.

## 79.90 Authentication First 10 Minutes

1.  Capture exact error.
2.  Identify user and authentication method.
3.  Verify account/region.
4.  Check login history.
5.  Determine whether Snowflake received the request.
6.  Compare source IP.
7.  Check user state.
8.  Check recent credential rotation.
9.  Check network/policy changes.
10. Check application deployment.
11. Avoid changing privileges.

## 79.91 Authorization First 10 Minutes

1.  Capture exact failing SQL.
2.  Identify user and active role.
3.  Identify warehouse/database/schema/object.
4.  Reproduce with equivalent context.
5.  Review grants to user and role.
6.  Review warehouse grant.
7.  Review database/schema/object privileges.
8.  Check role hierarchy.
9.  Check recent grant/object changes.

## 79.92 Authentication Runbook

1.  Record environment/account/region.
2.  Capture user/authentication method/error/timestamp.
3.  Review login history.
4.  Confirm request reached Snowflake.
5.  Review source IP and user state.
6.  Check network/authentication policies.
7.  Check key/token/SSO configuration.
8.  Check credential rotation and secret deployment.
9.  Check client configuration/version.
10. Check recent changes.
11. Correct the minimum issue.
12. Retest and confirm successful login.
13. Monitor, document root cause, and add prevention.

## 79.93 Key-Pair Runbook

1.  Identify service account/account/username.
2.  Review login-history error.
3.  Confirm expected public-key configuration.
4.  Confirm application secret/key version.
5.  Check rotation/deployment timeline.
6.  Validate private-key format/configuration safely.
7.  Test replacement credential through approved process.
8.  Restore service and complete rotation.
9.  Remove obsolete credential only after validation.
10. Document.

## 79.94 OAuth Runbook

1.  Capture error/integration.
2.  Confirm token issuance/expiration.
3.  Validate issuer/audience/role mapping.
4.  Check integration/client configuration and clock.
5.  Retest, monitor, and document.

## 79.95 SSO Runbook

1.  Determine one user vs many.
2.  Verify account URL.
3.  Check IdP availability/federation/certificates/user
    mapping/MFA/network policy.
4.  Review login history.
5.  Test a controlled user.
6.  Restore and document.

## 79.96 Authorization Runbook

1.  Capture user/active role/failing
    operation/warehouse/database/schema/object.
2.  Verify object exists with authorized administrative context.
3.  Review grants to user/role and role hierarchy.
4.  Review warehouse/database/schema/object privileges.
5.  Check ownership, managed access, future grants, and object
    recreation.
6.  Check recent IaC/grant changes.
7.  Identify minimum missing privilege.
8.  Obtain approval and grant through intended role.
9.  Retest using application context.
10. Reconcile IaC and document.

## 79.97 Warehouse Access Runbook

1.  Confirm active role and configured warehouse.
2.  `SHOW WAREHOUSES`.
3.  Review warehouse grants.
4.  Verify warehouse/environment.
5.  Ensure resource-monitor/state issues are not confused with
    privileges.
6.  Correct minimum grant/configuration.
7.  Retest and document.

## 79.98 Object Access Runbook

1.  Capture fully qualified object.
2.  Confirm object and active role.
3.  Check database/schema USAGE and object privilege.
4.  Check ownership, future grants, managed access, and object
    recreation.
5.  Correct through approved RBAC model.
6.  Retest and document.

## 79.99 Patient360 service connection exercise

This synthetic incident concerns fresh key-pair connections by SVC_PATIENT360. Use the identity and timing from §79.7. Existing pooled sessions may continue to work during the incident.

## 79.100 Incident

At 14:00 UTC fresh Patient360 connections fail across the affected deployment. The last confirmed fresh login was at 13:45 UTC. Establish which instances are affected and pause aggressive reconnect loops.

## 79.101 First Check

Application logs show authentication failure. Do not start with table
grants.

## 79.102 Login evidence

In this exercise Snowflake records key-pair authentication failures for the expected service identity after the rotation. The deployment log confirms the intended account and no network change. Verify the rotation sequence before deciding what failed.

## 79.103 Compare both registered slots

The application deployment still references the previous secret version. The approved inventory maps that version to the old public-key fingerprint. DESC USER shows the new fingerprint in one slot and an empty second slot. Neither contains the previous fingerprint. Confirm the mismatch independently of existing pooled sessions.

## 79.104 Confirm the cause

The change record confirms the old public key was removed before the client rollout completed. A canary using the approved replacement version establishes a new connection and passes its read check. This evidence links the rotation sequence to the outage.

## 79.105 Immediate Mitigation

Restore a valid credential pairing through the approved rotation/recovery process. If a compromised key is involved, prioritize revocation and Security-led containment; do not restore compromised credentials.

## 79.106 Prevent recurrence

Make retirement of the old trusted key conditional on fresh connections from every deployment group and scheduled job. Track migration by secret version, review failures and require owner sign-off. Use §79.24 for the overlap procedure.

## 79.107 New Table Authorization Scenario

The application successfully queries `DAP.L2.EMPI` but fails against
`DAP.L2.EMPI_V2`.

## 79.108 Compare two objects in one session

In the same fresh application session, EMPI succeeds and EMPI_V2 fails. Confirm both are ordinary tables in DAP.L2 with the intended spelling. The reviewer checks §79.55, examines the inherited role path and compares creation timestamps with deployment records.

## 79.109 Trace the missing permission

In this separate exercise, a database-level future SELECT grant targets PATIENT360_READ_ROLE. A schema-level future grant on tables in DAP.L2 targets a different role. The older table retains its reader grant. The new table has no SELECT path through the active application roles.

## 79.110 Explain the new-table failure

The schema-level future table rule took precedence at creation. The intended database-level reader grant was therefore absent on EMPI_V2. Verify that the data owner actually approves application access to the new object before treating this as a defect.

## 79.111 Repair the approved scope

Have the authorized grant administrator restore the approved read path on the existing table. Review the future-grant policy separately. If access is limited to selected objects, manage explicit grants in deployment code. Retest from the application and verify an unrelated lab object remains inaccessible.

## 79.112 Access incident review

| Field | Required evidence |
| --- | --- |
| Scope | Environment, impact, identity owner and UTC interval |
| Failed stage | Connection, authentication, session setup or SQL operation |
| Evidence | Restricted event reference, query ID, error category and verified role path |
| Change | Rotation, deployment or policy change with supporting observations |
| Restoration | Approval, minimum correction, reversal owner and expiry |
| Validation | Fresh login, intended operation, negative control and failure trend |
| Prevention | Credential or infrastructure update, action owner and review date |

## 79.113 Authentication Monitoring

Monitor failed logins, failure spikes, service-account failures,
unexpected source IPs, authentication-method changes, and credential
rotation/expiration.

## 79.114 Authorization Monitoring

Track important GRANT/REVOKE operations, ownership changes, role
hierarchy changes, privileged roles, and service-account role changes
using approved security/audit mechanisms.

## 79.115 Credential Rotation Monitoring

Maintain credential owner, rotation schedule, last/next rotation,
application dependency, rollback procedure, and validation procedure.

## 79.116 Break-Glass Access

Break-glass access should be rare, approved, audited, time-bounded,
documented, and reviewed.

## 79.117 Production RBAC Standard

Use a deliberate hierarchy such as functional roles inheriting
appropriate object-access roles according to the organization's
Snowflake RBAC model.

## 79.118 Service Identity Standard

Every service identity should have a dedicated user/role, documented
owner/application, approved authentication, only required
warehouse/object access, rotation process, monitoring, and runbook.

## 79.119 Access Request Standard

Include user/service, environment, role, database, schema, object,
required privilege, business reason, owner approval, and duration.

## 79.120 Temporary Access

Temporary elevated access should have a planned removal mechanism: record intended role, exact grants, approval, expiry, tracked revocation automation or owner, and verify removal. Do not revoke grants that predated the emergency request. Reconcile IaC and audit evidence.

## 79.121 Common Mistakes

Avoid granting ACCOUNTADMIN to troubleshoot, resetting passwords for
authorization problems, adding table grants for authentication problems,
ignoring login history/source IP/network policy/key rotation, logging
secrets, sharing private keys, ignoring OAuth/SSO/MFA state, testing
only as admin, ignoring current role/warehouse/database/schema
privileges/role hierarchy/future grants/managed access, transferring
ownership to fix SELECT, ignoring object recreation/IaC drift, leaving
permanent manual grants, using shared service credentials, or operating
without credential-rotation/access-monitoring runbooks.

## 79.122 Authentication Checklist

-   [ ] Exact error/timestamp captured
-   [ ] Environment/account/region/user verified
-   [ ] Authentication method identified
-   [ ] Login history/source IP/user state checked
-   [ ] Network/authentication policy checked
-   [ ] Credential rotation/secret deployment checked
-   [ ] OAuth/SSO/key configuration checked
-   [ ] Client version checked
-   [ ] Recent changes reviewed
-   [ ] Root cause established
-   [ ] Successful authentication validated

## 79.123 Authorization Checklist

-   [ ] Authentication succeeds
-   [ ] User/active role/warehouse/database/schema/object/operation
    captured
-   [ ] Fully qualified object tested
-   [ ] Grants to user/role reviewed
-   [ ] Role hierarchy reviewed
-   [ ] Warehouse privilege reviewed
-   [ ] Database/schema USAGE reviewed
-   [ ] Object privilege reviewed
-   [ ] Ownership/managed access/future grants reviewed
-   [ ] Object recreation/recent IaC changes reviewed
-   [ ] Minimum missing privilege identified
-   [ ] Approved remediation applied
-   [ ] Application-context test successful
-   [ ] IaC reconciled

## 79.124 Practice deciding the next check

This read-only exercise uses synthetic observations. Each row represents a separate attempt. A value of 1 means confirmed success, 0 means confirmed failure and NULL means unknown. Use the first unresolved stage to route the investigation.

```sql
WITH evidence AS (
    SELECT 1 AS case_id, 0 AS login_ok, NULL AS role_ok,
           NULL AS warehouse_ok, NULL AS object_ok
    UNION ALL SELECT 2, 1, 0, NULL, NULL
    UNION ALL SELECT 3, 1, 1, 0, NULL
    UNION ALL SELECT 4, 1, 1, 1, 0
    UNION ALL SELECT 5, 1, 1, 1, 1
    UNION ALL SELECT 6, NULL, NULL, NULL, NULL
    UNION ALL SELECT 7, 1, NULL, 1, 0
)
SELECT case_id,
       CASE WHEN login_ok IS NULL THEN 'VERIFY_LOGIN'
            WHEN login_ok = 0 THEN 'AUTHENTICATION'
            WHEN role_ok IS NULL THEN 'VERIFY_ROLE'
            WHEN role_ok = 0 THEN 'ROLE_SELECTION'
            WHEN warehouse_ok IS NULL THEN 'VERIFY_WAREHOUSE'
            WHEN warehouse_ok = 0 THEN 'WAREHOUSE'
            WHEN object_ok IS NULL THEN 'VERIFY_OBJECT'
            WHEN object_ok = 0 THEN 'OBJECT_ACCESS'
            ELSE 'CHECK_WORKFLOW' END AS next_check
FROM evidence
ORDER BY case_id;
```

| Case | Expected next check | Reason |
| --- | --- | --- |
| 1 | AUTHENTICATION | A failed login was observed |
| 2 | ROLE_SELECTION | The requested role could not be activated |
| 3 | WAREHOUSE | Verify access, state and monitor actions |
| 4 | OBJECT_ACCESS | Confirm existence, naming and effective grants |
| 5 | CHECK_WORKFLOW | Validate data visibility and application behavior |
| 6 | VERIFY_LOGIN | Check the request path and telemetry coverage |
| 7 | VERIFY_ROLE | Resolve the missing role evidence before requesting grants |

This exercise models a warehouse-backed read. It cannot calculate effective Snowflake privileges or authorize a change.

## 79.125 Read-only quick reference

Use §§79.9–10 in the original session. For failed logins use §§79.17–18 in a separate monitoring session. For a denied read use §§79.36–38 and 79.43–48. For new objects check §79.55. Keep role changes and remediation outside the evidence collection step.

## 79.126 Verify recovery

Confirm fresh authentication through the actual deployment path. Verify the intended operation, denied negative control and service error trend. Review any temporary access and verify its removal at expiry. Record remaining uncertainty and assign follow-up work.

## 79.127 Chapter completion checklist

- [ ] Distinguish a failed connection from failed authentication and denied SQL.
- [ ] Explain the scope of a failure UUID, login event ID and SQL query ID.
- [ ] Trace an inherited reader role and identify the effect of secondary roles.
- [ ] Explain why existing and newly created tables can have different grants.
- [ ] Reproduce the seven offline decisions and track live validation separately.

## Official references

- [Strong authentication rollout](https://docs.snowflake.com/en/user-guide/security-mfa-rollout), [key-pair authentication and rotation](https://docs.snowflake.com/en/user-guide/key-pair-auth), [DESCRIBE USER](https://docs.snowflake.com/en/sql-reference/sql/desc-user)
- [Recent login history](https://docs.snowflake.com/en/sql-reference/functions/login_history), [login failure details](https://docs.snowflake.com/en/sql-reference/functions/system_get_login_failure_details), [network policies](https://docs.snowflake.com/en/user-guide/network-policies)
- [Access control privileges](https://docs.snowflake.com/en/user-guide/security-access-control-privileges), [configuring RBAC and future grants](https://docs.snowflake.com/en/user-guide/security-access-control-configure), [SHOW GRANTS](https://docs.snowflake.com/en/sql-reference/sql/show-grants), [secondary roles](https://docs.snowflake.com/en/sql-reference/functions/current_secondary_roles)
- [Procedure rights](https://docs.snowflake.com/en/developer-guide/stored-procedure/stored-procedures-rights), [task security](https://docs.snowflake.com/en/user-guide/tasks-intro)
- [Historical login events](https://docs.snowflake.com/en/sql-reference/account-usage/login_history)
- [Recent query history](https://docs.snowflake.com/en/sql-reference/functions/query_history)
- [Using secondary roles](https://docs.snowflake.com/en/sql-reference/sql/use-secondary-roles)
- [User inventory](https://docs.snowflake.com/en/sql-reference/sql/show-users)
- [Access control overview](https://docs.snowflake.com/en/user-guide/security-access-control-overview)
- [Privilege grants and precedence](https://docs.snowflake.com/en/sql-reference/sql/grant-privilege)
- [Identifier handling](https://docs.snowflake.com/en/sql-reference/identifiers-syntax)
- [Role inventory](https://docs.snowflake.com/en/sql-reference/sql/show-roles)
- [Historical query status](https://docs.snowflake.com/en/sql-reference/account-usage/query_history)
- [Parameter inspection](https://docs.snowflake.com/en/sql-reference/sql/show-parameters)

[Previous — Data loading and Snowpipe](78-snowflake-data-loading-snowpipe-troubleshooting.md) · [Next — Production incident investigation](80-snowflake-production-incident-investigation-runbook.md)
