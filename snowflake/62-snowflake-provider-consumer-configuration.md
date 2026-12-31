# Chapter 62 — Snowflake Provider & Consumer Configuration

## 62.1 Overview

[Chapter 61](61-snowflake-secure-data-sharing.md) used direct grants. Here the provider packages access in **database roles** so the consumer can delegate the summary and detail views independently. A partner account may be authorized for both views while an individual analyst can read only one.

Use two approved same-region nonproduction accounts and synthetic data. Work through §§62.5–25 as provider, §§62.26–44 as consumer, then alternate accounts for §§62.45–56. The later runbooks are references. Run blocks individually and stop on unexpected results. No production datasets are required.

## 62.2 Provider Responsibilities

The provider identifies approved data, creates consumer-facing objects
and shares, grants required privileges, authorizes consumers, protects
sensitive data, manages schema changes, monitors configuration, revokes
access, and supports consumers.

## 62.3 Consumer Responsibilities

The consumer supplies the correct account identifier, creates an
imported database, configures local RBAC and compute, validates shared
data, manages cost/downstream dependencies, and reports sharing issues.

## 62.4 Lab prerequisites

| Environment | Prepare before starting |
| --- | --- |
| Provider | An isolated CH62_LAB database, an approved warehouse and authority to create schemas, tables, views and database roles and grant object access |
| Provider share owner | Global CREATE SHARE for creation and global MANAGE SHARE TARGET plus share ownership for adding and removing recipients |
| Consumer importer | Global IMPORT SHARE and CREATE DATABASE plus an approved warehouse for validation |
| Consumer access administrator | Authority to create and assign account roles, delegate imported database roles and grant warehouse usage |
| Consumer tester | A dedicated non-admin user and an existing CH62_WH warehouse |

Reserve unused names for all new objects. Check existing and future grants, especially PUBLIC. Use separate sessions for the two accounts. Replace angle-bracket placeholders with approved identifiers. Stop on a collision or an account mismatch.

## 62.5 Provider — verify identity

```sql
SELECT CURRENT_ORGANIZATION_NAME(), CURRENT_ACCOUNT_NAME(),
       CURRENT_ACCOUNT(), CURRENT_REGION(), CURRENT_ROLE(), CURRENT_WAREHOUSE();
```

Record the organization, account name, account locator, region and role. Choose an authorized warehouse before running data queries.

## 62.6 Confirm the consumer identity

Have the consumer perform the same identity check. Verify both accounts are in the same region for this direct share. Use the approved organization and account names separated by a dot in ALTER SHARE. CURRENT_ACCOUNT() alone returns the locator.

## 62.7 Step 3 — Validate Sharing Request

Confirm business purpose, consumer approval, dataset approval,
data-owner approval, security/compliance review, minimum rows/columns,
and expected lifecycle.

## 62.8 Provider — prepare the private fixture

A partner may view only its own subscriptions. The internal note is never part of the contract. The fourth record detects missing partner filters.

```sql
CREATE SCHEMA CH62_LAB.PRIVATE_DATA;
CREATE TABLE CH62_LAB.PRIVATE_DATA.SUBSCRIPTIONS (
    subscription_id NUMBER, partner_code VARCHAR,
    status VARCHAR, internal_note VARCHAR
);
INSERT INTO CH62_LAB.PRIVATE_DATA.SUBSCRIPTIONS
    (subscription_id, partner_code, status, internal_note)
VALUES (101, 'A', 'ACTIVE', 'internal'),
       (102, 'A', 'ACTIVE', 'internal'),
       (103, 'A', 'INACTIVE', 'internal'),
       (104, 'B', 'ACTIVE', 'excluded');
```

## 62.9 Inspect the source

```sql
DESCRIBE TABLE CH62_LAB.PRIVATE_DATA.SUBSCRIPTIONS;
```

Verify the types and identify the fields needed to filter, aggregate and validate the contract.

## 62.10 Establish the source baseline

```sql
SELECT partner_code, status, COUNT(*) AS subscriptions
FROM CH62_LAB.PRIVATE_DATA.SUBSCRIPTIONS
GROUP BY partner_code, status ORDER BY partner_code, status;
```

Expect two active and one inactive for A, plus one active for B.

## 62.11 Create a dedicated publication schema

```sql
CREATE SCHEMA CH62_LAB.PUBLISHED;
```

## 62.12 Why Use a Sharing Schema

Benefits include ownership clarity, auditing, reduced accidental
exposure, stable interfaces, lifecycle management, and separation from
operational objects.

## 62.13 Define the versioned summary

```sql
CREATE SECURE VIEW CH62_LAB.PUBLISHED.SUMMARY_V1 AS
SELECT status, COUNT(*) AS subscriptions
FROM CH62_LAB.PRIVATE_DATA.SUBSCRIPTIONS
WHERE partner_code = 'A'
GROUP BY status;
```

The predicate restricts the partner. SECURE alone does not filter records. Do not add another partner to this share unless it is entitled to the same data.

## 62.14 Check the contract output

```sql
SELECT status, subscriptions FROM CH62_LAB.PUBLISHED.SUMMARY_V1 ORDER BY status;
```

Expect precisely ACTIVE = 2 and INACTIVE = 1. An ACTIVE count of 3 means the partner boundary failed.

## 62.15 Review the definition as view owner

```sql
SELECT GET_DDL('VIEW', 'CH62_LAB.PUBLISHED.SUMMARY_V1');
```

Review the filter and projection with the owner and retain the approved definition in version control.

## 62.16 Avoid SELECT \*

Avoid consumer contracts based on `SELECT *`; explicit columns reduce
accidental future exposure and uncontrolled contract changes.

## 62.17 Create the empty share and database role

```sql
CREATE SHARE CH62_PARTNER_A;
CREATE DATABASE ROLE CH62_LAB.SUMMARY_READER;
```

The share controls which accounts can import the contract. The database role controls the subset available to a consumer account role. Use only read privileges and explicit object grants. Shared database roles cannot use future grants.

## 62.18 Grant database usage

```sql
GRANT USAGE ON DATABASE CH62_LAB TO SHARE CH62_PARTNER_A;
GRANT USAGE ON DATABASE CH62_LAB TO DATABASE ROLE CH62_LAB.SUMMARY_READER;
```

## 62.19 Grant schema usage to the database role

```sql
GRANT USAGE ON SCHEMA CH62_LAB.PUBLISHED TO DATABASE ROLE CH62_LAB.SUMMARY_READER;
```

## 62.20 Expose the view through the role

```sql
GRANT SELECT ON VIEW CH62_LAB.PUBLISHED.SUMMARY_V1
    TO DATABASE ROLE CH62_LAB.SUMMARY_READER;
GRANT DATABASE ROLE CH62_LAB.SUMMARY_READER TO SHARE CH62_PARTNER_A;
```

The granting operator must be able to delegate the database role and manage grants on the share. Owning both is sufficient. Do not also grant SELECT directly to the share. Keep dependencies in this database because shared database roles cannot carry REFERENCE_USAGE for multi-database views.

## 62.21 Inspect privileges and recipients

```sql
SHOW GRANTS TO DATABASE ROLE CH62_LAB.SUMMARY_READER;
SHOW GRANTS TO SHARE CH62_PARTNER_A;
SHOW SHARES LIKE 'CH62_PARTNER_A';
```

Confirm the role has only the expected usage and view access. Check the share for database usage and the role, with no direct table or view exposure. Find the exact OUTBOUND name because underscores in LIKE are wildcards. Its target list should be empty.

## 62.22 Provider release check

Require the expected totals, explicit columns, no access to private objects, verified recipient identity and an available operator authorized to revoke access. Hold deployment if any check fails.

## 62.23 Authorize Partner A

```sql
ALTER SHARE CH62_PARTNER_A ADD ACCOUNTS = <CONSUMER_ORG>.<CONSUMER_ACCOUNT>;
```

Keep sharing restrictions enabled. The consumer can delegate every database role included in the share. Approve exposure at the account level before adding any role.

## 62.24 Distinguish authorization from import

```sql
SHOW SHARES LIKE 'CH62_PARTNER_A';
SHOW GRANTS OF SHARE CH62_PARTNER_A;
```

Check the outbound share’s `to` field for the one authorized lab account. The [SHOW GRANTS reference for shares](https://docs.snowflake.com/en/sql-reference/sql/show-grants) describes the consumer-side import condition: a recipient does not appear in this result until it creates a database using the share. Before §62.29 the result may therefore be empty. Repeat it after import. For larger recipient lists see §62.70.

## 62.25 Provider handoff

Record the provider identity, outbound share name, database role, two-column contract, expected results, support owner and revocation contact. Do not exchange credentials.

## 62.26 Consumer Receives Provider Information

Provider supplies provider account identifier, share name, approved
dataset/contract, support contact, and change policy.

## 62.27 Consumer — verify the session

```sql
SELECT CURRENT_ORGANIZATION_NAME(), CURRENT_ACCOUNT_NAME(),
       CURRENT_ACCOUNT(), CURRENT_REGION(), CURRENT_ROLE(), CURRENT_WAREHOUSE();
```

Compare the results with the approved request and confirm the importer privileges from §62.4.

## 62.28 Identify the inbound share

```sql
SHOW SHARES;
SHOW DATABASES LIKE 'CH62_INBOUND';
```

Match the INBOUND entry to the provider handoff. Check whether it has already been imported. A share can be consumed only once per account. Use the existing authorized import if appropriate and reconcile names before continuing.

## 62.29 Import into the consumer account

Only for an unused destination and an unconsumed share, replace the entire placeholder with the full inbound name exactly as Snowflake displays it, including the provider prefix.

```sql
CREATE DATABASE CH62_INBOUND FROM SHARE <FULL_INBOUND_SHARE_NAME>;
```

## 62.30 Verify the import

```sql
SHOW DATABASES LIKE 'CH62_INBOUND';
```

Check the exact name and origin. Ask the provider to confirm consumption using §62.24.

## 62.31 Find the imported role

```sql
SHOW DATABASE ROLES IN DATABASE CH62_INBOUND;
```

Locate SUMMARY_READER. The consumer qualifies this role with the local imported database name.

## 62.32 Understand object visibility

An importer may see the database without having the shared database role needed for its views. Perform object discovery and data checks after the analyst role has been granted access.

## 62.33 Define the analyst test

The analyst must see only STATUS and SUBSCRIPTIONS from SUMMARY_V1. Verify both groups, the absence of raw records and the later denial of detail access. A successful query under an administrator role does not test the analyst’s permissions.

## 62.34 Consumer Needs Compute

The imported database does not provide a warehouse. The consumer
supplies its own query compute.

## 62.35 Inspect an approved warehouse

```sql
SHOW WAREHOUSES LIKE 'CH62_WH';
```

Check the exact warehouse name, size, auto-suspend, auto-resume and budget. If it is unavailable, have the compute owner provide approved capacity before proceeding.

## 62.36 Confirm compute independently

In an authorized consumer session, check warehouse selection. The analyst must repeat this after receiving USAGE.

```sql
USE WAREHOUSE CH62_WH;
SELECT CURRENT_WAREHOUSE();
```

## 62.37 Do Not Give Every User Direct Access

Use consumer-side RBAC rather than unmanaged direct access.

## 62.38 Create a consumer account role

```sql
CREATE ROLE CH62_ANALYST;
```

Use a new lab account role without inherited administrative privileges. Review PUBLIC access as part of the test.

## 62.39 Delegate the imported summary role

```sql
GRANT DATABASE ROLE CH62_INBOUND.SUMMARY_READER TO ROLE CH62_ANALYST;
```

For objects granted directly to a share, IMPORTED PRIVILEGES delegates the direct grant bundle. It does not assign the database roles packaged in a share. This lab uses only the named database role for view access.

## 62.40 Grant compute separately

```sql
GRANT USAGE ON WAREHOUSE CH62_WH TO ROLE CH62_ANALYST;
```

## 62.41 Assign the approved test user

```sql
GRANT ROLE CH62_ANALYST TO USER <LAB_USER>;
SHOW GRANTS TO ROLE CH62_ANALYST;
SHOW GRANTS OF ROLE CH62_ANALYST;
```

Verify the database role, warehouse and approved test user. For production use the organization’s managed role hierarchy.

## 62.42 Test in a separate analyst session

```sql
USE ROLE CH62_ANALYST;
USE SECONDARY ROLES NONE;
USE WAREHOUSE CH62_WH;
SHOW VIEWS IN SCHEMA CH62_INBOUND.PUBLISHED;
SELECT status, subscriptions FROM CH62_INBOUND.PUBLISHED.SUMMARY_V1 ORDER BY status;
```

Require exactly the §62.14 output. Disabling secondary roles does not remove privileges inherited by the primary role or available through PUBLIC.

## 62.43 Trace the permission chain

The provider grants SELECT to SUMMARY_READER and shares that database role. The consumer grants the imported SUMMARY_READER to CH62_ANALYST. The analyst activates CH62_ANALYST and uses a separately authorized warehouse.

## 62.44 Consumer Least Privilege

Use separate roles for separate shared domains where needed rather than
granting every imported database to a universal analytics role.



## 62.45 Provider — count groups and subscriptions

```sql
SELECT COUNT(*) AS groups_found, SUM(subscriptions) AS total_subscriptions
FROM CH62_LAB.PUBLISHED.SUMMARY_V1;
```

Expect two groups representing three Partner A subscriptions.

## 62.46 Consumer — count groups and subscriptions

```sql
SELECT COUNT(*) AS groups_found, SUM(subscriptions) AS total_subscriptions
FROM CH62_INBOUND.PUBLISHED.SUMMARY_V1;
```

Expect two groups representing three Partner A subscriptions.

## 62.47 Compare the actual groups

Compare §62.14 and §62.42 without changing the fixture. Both totals could still match if an active subscription was incorrectly counted as inactive. Require each status and its count to agree.

## 62.48 Inspect the published columns

```sql
DESCRIBE VIEW CH62_INBOUND.PUBLISHED.SUMMARY_V1;
```

Verify STATUS is text and SUBSCRIPTIONS is numeric. No other columns should appear.

## 62.49 Test exclusions from the analyst session

Run each expected failure separately after the successful summary query.

```sql
SELECT COUNT(*) FROM CH62_INBOUND.PRIVATE_DATA.SUBSCRIPTIONS;
```

Expect an unavailable or unauthorized object.

```sql
SELECT internal_note FROM CH62_INBOUND.PUBLISHED.SUMMARY_V1;
```

Expect an invalid column. A warehouse or session error proves neither restriction. Stop and contain any unintended access.

## 62.50 Validate freshness

Use an approved upstream batch marker and the provider’s commit time to compare source and consumer observations. Record UTC times and query IDs. A successful read can still return stale business data if the provider pipeline is delayed. Leave the lab rows unchanged.

## 62.51 Provider — add an independently controlled detail role

Only proceed if Partner A is approved for subscription-level detail. The consumer administrator will be able to assign this role immediately after it is shared. Otherwise skip to §62.56.

```sql
CREATE SECURE VIEW CH62_LAB.PUBLISHED.DETAIL_V1 AS
SELECT subscription_id, status
FROM CH62_LAB.PRIVATE_DATA.SUBSCRIPTIONS
WHERE partner_code = 'A';

SELECT subscription_id, status FROM CH62_LAB.PUBLISHED.DETAIL_V1
ORDER BY subscription_id;
```

Require only IDs 101, 102 and 103. After review, prepare the second database role.

```sql
CREATE DATABASE ROLE CH62_LAB.DETAIL_READER;
GRANT USAGE ON DATABASE CH62_LAB TO DATABASE ROLE CH62_LAB.DETAIL_READER;
GRANT USAGE ON SCHEMA CH62_LAB.PUBLISHED TO DATABASE ROLE CH62_LAB.DETAIL_READER;
GRANT SELECT ON VIEW CH62_LAB.PUBLISHED.DETAIL_V1
    TO DATABASE ROLE CH62_LAB.DETAIL_READER;
SHOW GRANTS TO DATABASE ROLE CH62_LAB.DETAIL_READER;
```

Verify the exact role privileges and the current authorized recipients before publishing.

```sql
GRANT DATABASE ROLE CH62_LAB.DETAIL_READER TO SHARE CH62_PARTNER_A;
```

## 62.52 Consumer — verify isolation before delegation

As the importer, verify DETAIL_READER is now available.

```sql
SHOW DATABASE ROLES IN DATABASE CH62_INBOUND;
```

As CH62_ANALYST with secondary roles disabled, run this test separately.

```sql
SELECT subscription_id, status FROM CH62_INBOUND.PUBLISHED.DETAIL_V1
ORDER BY subscription_id;
```

Expect access denial or an unresolved object while the summary still works. If detail is visible, stop and inspect indirect grants before continuing.

## 62.53 Consumer — temporarily delegate detail in the lab

The lab user must be approved for this temporary test. As the consumer grants administrator, run the following.

```sql
GRANT DATABASE ROLE CH62_INBOUND.DETAIL_READER TO ROLE CH62_ANALYST;
```

Repeat the analyst query in §62.52. Expect (101, ACTIVE), (102, ACTIVE) and (103, INACTIVE). ID 104 must remain excluded. The analyst must still see the original summary.

## 62.54 Consumer — revoke detail and retest

As the consumer grants administrator, withdraw only the temporary assignment.

```sql
REVOKE DATABASE ROLE CH62_INBOUND.DETAIL_READER FROM ROLE CH62_ANALYST;
```

In a fresh analyst session repeat §62.42 and §62.52. Require the original summary to succeed and the detail query to fail. Investigate inherited grants if access persists. This change affects one local account role.

## 62.55 Provider — withdraw the detail role from the share

This step affects all consumers of the role through this share. Coordinate dependencies before withdrawal. Run only if §62.51 was completed.

```sql
REVOKE DATABASE ROLE CH62_LAB.DETAIL_READER FROM SHARE CH62_PARTNER_A;
SHOW GRANTS TO SHARE CH62_PARTNER_A;
```

Confirm SUMMARY_READER remains. Have the importer recheck available roles and the analyst recheck the summary. Withdrawing access cannot erase exported results.

## 62.56 Provider — remove the lab account

After the preceding checks, record the current recipient, successful summary query and approved teardown time. Confirm that the named account is the intended lab target.

```sql
ALTER SHARE CH62_PARTNER_A REMOVE ACCOUNTS = <CONSUMER_ORG>.<CONSUMER_ACCOUNT>;
SHOW SHARES LIKE 'CH62_PARTNER_A';
```

Verify the exact outbound target list is empty. In a fresh consumer session with the same warehouse and role, submit a new summary query.

```sql
SELECT MAX(subscriptions) AS largest_group FROM CH62_INBOUND.PUBLISHED.SUMMARY_V1;
```

Expect access denial or an unavailable object. A successful query returning zero rows or a compute failure is inconclusive. Investigate alternate access immediately if results are returned. Finish the cleanup in §62.81.

## 62.57 Same Dataset

One share can be appropriate when multiple consumers require exactly the
same approved dataset and controls.

## 62.58 Different Dataset Requirements

Separate shares improve governance when consumers require different
data, classifications, contracts, or lifecycle.

## 62.59 Avoid Consumer-Specific Logic Everywhere

Prefer a clear consumer-specific contract layer rather than scattered
conditions across operational objects.



## 62.60 Provider — share missing at the consumer

Compare regions and approved identities. Inspect the outbound target list and confirm IMPORT SHARE on the consumer role. An empty SHOW GRANTS OF SHARE result before import is expected.

## 62.61 Provider — missing view

```sql
SHOW GRANTS TO SHARE CH62_PARTNER_A;
SHOW GRANTS TO DATABASE ROLE CH62_LAB.SUMMARY_READER;
```

Check role membership in the share, database and schema USAGE, view SELECT and dependency health. Check for a replacement object with the same name.

## 62.62 Consumer — cannot import

Confirm both IMPORT SHARE and CREATE DATABASE on the executing role. Check inbound identity, an existing import and local name collisions before retrying.

## 62.63 Consumer — view inaccessible

Check the active role and warehouse. Compare SHOW DATABASE ROLES IN DATABASE CH62_INBOUND with SHOW GRANTS TO ROLE CH62_ANALYST. Check provider grants only after identifying the missing role or privilege. Avoid granting unrelated imported privileges as a workaround.

## 62.64 Consumer — warehouse unavailable

```sql
SHOW WAREHOUSES LIKE 'CH62_WH';
```

Check warehouse usage, suspension, auto-resume and resource limits. Resolve compute failures before interpreting any negative access test.

## 62.65 Consumer — data missing

Compare the source groups in §62.10 with the filtered output in §62.14 and the consumer result in §62.42 at the same data version. Four private rows should become three approved subscriptions represented by two summary rows. Comparing the raw source count directly with the summary count would trigger a false alarm.

## 62.66 Consumer — Unexpected Data

Check secure-view definition, row filters, masking behavior, source
data, provider deployments, and consumer query filters.

## 62.67 Consumer — Query Slow

Check consumer warehouse sizing/queueing, query profile, scan volume,
pruning, concurrency, provider data design, and data growth.

## 62.68 Provider — View Broken

Treat consumer-facing views as production interfaces. Base-table changes
can break consumer access.

## 62.69 Provider — Accidental Revocation

Confirm incident, determine consumers, preserve evidence, restore
approved privileges, validate access, monitor, and perform RCA when
warranted.



## 62.70 Provider monitoring

Check the live share and role grants after each change. SHOW SHARES displays at most three recipients in the outbound target field. For a full inventory, use an authorized reporting role.

```sql
SELECT name, target_accounts, modified_on
FROM SNOWFLAKE.ACCOUNT_USAGE.SHARES
WHERE deleted_on IS NULL AND name = 'CH62_PARTNER_A';
```

Account Usage can lag by up to three hours. Use direct checks and a fresh consumer test for immediate incident validation. Reconcile the inventory after the reporting delay.

## 62.71 Consumer Monitoring

Monitor imported-database availability, query failures, warehouse
health/queueing, freshness, schema changes, and downstream failures.

## 62.72 Provider Inventory

Maintain share, consumer, object, owner, classification, and review
cadence.

## 62.73 Consumer Inventory

Maintain imported database, provider, purpose, local role, owner, and
dependencies.

## 62.74 Provider Access Review

Review consumer approval, business purpose, required objects,
sensitive-data appropriateness, view definition, owner, and expiration.

## 62.75 Consumer Access Review

Review local user need, role appropriateness, warehouse access,
downstream dependencies, and ongoing provider-contract requirement.



## 62.76 Provider Security Principles

Use minimum necessary data, secure views, explicit columns, approved
consumers, least privilege, ownership, recertification, and emergency
revocation.

## 62.77 Consumer Security Principles

Imported-data access still requires RBAC, least privilege, auditing,
user lifecycle, warehouse controls, data-use policy, and regulatory
compliance.

## 62.78 Production Data Boundary

Treat the secure consumer-facing view as an external data boundary.
Anything exposed through it should be intentional.



## 62.79 Provider onboarding runbook

1. Verify recipient identity, region, scope, approvals and ownership.
2. Test the versioned secure view with included and excluded records.
3. Create the share and read-only database role. Review each grant and all recipients.
4. Add the approved target and independently verify authorization.
5. Confirm import with the consumer, then validate role isolation and expected results.
6. Record contract version, review date, escalation contact and removal authority.

## 62.80 Consumer onboarding runbook

1. Verify the inbound provider and approved roles before import.
2. Import once and inspect the database origin and available roles.
3. Delegate only the needed database roles and warehouse access to local account roles.
4. Test permitted and denied queries as the intended user.
5. Record evidence and monitor dependencies, schema drift, errors, freshness and cost.

## 62.81 Consumer offboarding and lab cleanup

For planned withdrawal, stop dependent jobs and coordinate §62.56. Capture the denied query before removing the test user’s local access. Inventory downstream copies and apply the agreed disposition rules.

After confirming ownership and cleanup approval, remove the lab-only role assignments, imported database and dedicated analyst role. The provider can retire the empty share and remove the dedicated database roles, published views, fixture and empty lab schemas after checking dependencies. Preserve the existing database, warehouse, test user and unrelated grants. Record any retained objects and their cleanup owner.

## 62.82 Emergency Revocation Runbook

Declare security incident → identify share/consumers → remove affected
access → revoke objects if required → validate containment → preserve
evidence → determine exposure → engage security/compliance → restore
access only after approval.



## 62.83 Healthcare reporting example

A partner needs aggregate care-program counts for reporting. A separate authorized team may need a restricted follow-up queue. Treat the detail request as a distinct exposure decision. Even a pseudonymous record key can permit linkage.

## 62.84 Provider decision

If the receiving account is authorized for aggregates only, publish only the summary role. Evaluate small-group disclosure risks. If detail belongs to another account, use a separate share and separately verified recipient. Do not put both roles in a share and rely on the recipient administrator to enforce a contractual account boundary.

## 62.85 Consumer decision

When the account is approved for both, assign summary access to reporting staff and detail access only to the reviewed follow-up group. Record who can delegate each database role. Include inherited access, exports and service identities in the review.

## 62.86 End-to-end acceptance matrix

| Test point | Summary | Detail |
| --- | --- | --- |
| Analyst before local detail grant | Two groups | Denied |
| Approved lab user during temporary grant | Two groups | Three authorized records |
| After local detail revocation | Two groups | Denied |
| After provider removes account | Denied | Denied |

Use synthetic controls for rehearsal. Record actual results separately, including query IDs, UTC time, account, active role and observed error category. Never infer a pass from an unrelated warehouse failure.

## 62.87 Failure scenario

If summary works but detail is unexpectedly visible, confirm the effective account role, secondary roles, PUBLIC grants, inherited roles and any direct share grants. Contain exposure at the narrowest effective scope and test again. Recreating the share can disrupt unrelated consumers.

## 62.88 Common Configuration Mistakes

Avoid wrong provider/consumer identifiers, unnecessary raw-table
sharing, missing hierarchy/object grants, unvalidated secure-view
dependencies, `SELECT *`, missing consumer warehouse, missing imported
privileges, excessive local access, unannounced contract changes,
accidental consumer removal, missing ownership/review dates, missing
emergency revocation, and skipped end-to-end validation.

## 62.89 Production Standards

Verify provider/consumer identifiers, approve every request, prefer a
dedicated sharing layer, expose minimum necessary data, use explicit
columns, classify sensitive data, review grants before authorization,
explicitly validate consumer authorization, use consumer RBAC/least
privilege, maintain inventories, treat shared interfaces as production
contracts, control breaking changes, monitor both sides, recertify
access, document emergency revocation, and validate every significant
change end to end.

## 62.90 Provider Checklist

Validate consumer, purpose, classification, source, sharing schema,
secure view, explicit columns, sensitive exclusions, view output, share
creation, database/schema/object grants, grant review, consumer
authorization, authorization verification, ownership, review date, and
consumer notification.

## 62.91 Consumer Checklist

Validate provider/share identity, imported database/schemas/objects,
consumer role, imported privileges, warehouse/access, local users/roles,
successful query, row counts, columns, representative records,
sensitive-data expectations, dependencies, and monitoring.

## 62.92 Provider and consumer quick reference

The provider chooses the maximum data available to an account. The consumer chooses who inside that account can use each imported role. Check recipient authorization, completed import, local delegation and query results independently.

## 62.93 Key Takeaways

1.  Secure Data Sharing requires provider and consumer configuration.
2.  Verify account context before production changes.
3.  Never guess consumer identifiers.
4.  Validate requests before implementation.
5.  Dedicated sharing schemas provide a strong contract layer.
6.  Explicit projections and filters limit the rows and columns exposed.
7.  Avoid `SELECT *`.
8.  Understand the consumer contract before creating the share.
9.  Database/schema hierarchy privileges are required.
10. Explicit object privileges are required.
11. Review grants before authorizing consumers.
12. Consumers create imported databases from provider shares.
13. Imported databases do not provide compute.
14. Consumers use their own warehouses.
15. Consumer access should use RBAC.
16. Delegate database roles separately from direct imported privileges.
17. Validate provider/consumer row counts.
18. Validate columns and representative records.
19. Validate sensitive-data exclusions.
20. Treat shared objects as production contracts.
21. Version breaking changes when appropriate.
22. Separate shares when requirements differ.
23. Troubleshoot sharing layer by layer.
24. Consumer slowness may be a compute/query issue.
25. Monitor both provider and consumer environments.
26. Periodically review access.
27. Maintain emergency revocation.
28. Document onboarding/offboarding.
29. Validate significant changes end to end.
30. Provider and consumer operational ownership is essential.

## 62.94 Chapter completion checklist

- [ ] Verify both account identities, regions, warehouses and administrative permissions.
- [ ] Explain the differences between authorization, import and local delegation.
- [ ] Compare authorized groups and confirm the excluded partner stays out.
- [ ] Demonstrate detail denial, temporary delegation and independent withdrawal.
- [ ] Confirm account revocation, preserve evidence and close lab cleanup.

### Snowflake documentation

- [Create and configure shares](https://docs.snowflake.com/en/user-guide/data-sharing-provider)
- [Consume imported data](https://docs.snowflake.com/en/user-guide/data-share-consumers)
- [ALTER SHARE](https://docs.snowflake.com/en/sql-reference/sql/alter-share)
- [Multi-database limitations](https://docs.snowflake.com/en/user-guide/data-sharing-multiple-db)
- [SHOW GRANTS](https://docs.snowflake.com/en/sql-reference/sql/show-grants)
- [Delegating share administration](https://docs.snowflake.com/en/user-guide/security-access-privileges-shares)
- [Grant a database role to a share](https://docs.snowflake.com/en/sql-reference/sql/grant-database-role-share)
- [Grant a database role](https://docs.snowflake.com/en/sql-reference/sql/grant-database-role)
- [Revoke a database role from a share](https://docs.snowflake.com/en/sql-reference/sql/revoke-database-role-share)
- [SHOW DATABASE ROLES](https://docs.snowflake.com/en/sql-reference/sql/show-database-roles)
- [SHOW SHARES](https://docs.snowflake.com/en/sql-reference/sql/show-shares)
- [Revoke a database role](https://docs.snowflake.com/en/sql-reference/sql/revoke-database-role)
- [Account Usage share inventory](https://docs.snowflake.com/en/sql-reference/account-usage/shares)

Next chapter — [Snowflake Reader Accounts](63-snowflake-reader-accounts.md)
