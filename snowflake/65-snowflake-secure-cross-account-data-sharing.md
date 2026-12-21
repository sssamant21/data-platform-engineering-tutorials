# Chapter 65 — Snowflake Secure Cross-Account Data Sharing

## 65.1 Overview

A provider stores cases for two partners. Partner A needs counts by status and must never see Partner B’s cases. This chapter shows how to bind a secure view to the querying account, test the filter before authorization and independently verify the imported result.

**Lab route.** Use two approved nonproduction Snowflake accounts in the same region. Run §§65.11–29 on the provider unless indicated, §§65.34–48 on the consumer, and §§65.49–54 across both. Use §65.58 for planned withdrawal. The other change procedures are alternatives. Run blocks separately, replace angle-bracket placeholders and stop on any mismatch.

## 65.2 Why Cross-Account Sharing Matters

Traditional cross-account data delivery often uses export files, object
storage, transfer processes, and consumer-side loading. This creates
duplicate storage, synchronization delays, additional security
boundaries, operational complexity, and more failure points.

Secure sharing simplifies this architecture.

## 65.3 Three access decisions

| Decision | Enforced by | Evidence |
| --- | --- | --- |
| Which account can import the share? | Provider share targets | Outbound recipient list |
| Which records can that account read? | Secure view and private entitlement table | Known positive and negative records |
| Which users can run queries? | Consumer role assignments and warehouse usage | Tests under the actual analyst role |

A successful import establishes the first condition only. An empty result can mean the account has no mapped records even though it can query the view.

## 65.4 Provider and Consumer

The **provider** owns and exposes the data. The **consumer** is the
Snowflake account authorized to access it.

## 65.5 Ownership Boundary

The provider retains control of source objects and sharing
authorization. The consumer queries shared data and controls local RBAC
and query compute.

## 65.6 Compute Boundary

The consumer normally uses its own warehouse. This separates provider
data ownership from consumer query compute.

## 65.7 Common Use Cases

Cross-account sharing can support business partners, customers,
subsidiaries, separate organizational accounts, analytics partners,
vendors, data-product consumers, cross-business-unit access, and
controlled external reporting.



## 65.8 Lab architecture

| Location | Object | Purpose |
| --- | --- | --- |
| Provider | CH65_LAB.PRIVATE_DATA.CASES | Synthetic events for two partners |
| Provider | CH65_LAB.PRIVATE_DATA.ACCESS_MAP | Approved account locator and partner |
| Provider | CH65_LAB.PUBLISHED.CASE_COUNTS_V1 | Two-column secure view |
| Provider | CH65_CASES | Direct share exposing only the view |
| Consumer | CH65_INBOUND | Read-only imported database |
| Consumer | CH65_ANALYST and CH65_WH | Local role and approved query compute |

The private objects stay in the same database as the secure view. For a different design spanning databases, review REFERENCE_USAGE requirements before sharing.

## 65.9 Cross-Account Sharing Is a Contract

Treat the share as a provider data contract covering schema, columns,
semantics, freshness, security, and lifecycle. Consumers may build
production systems on this interface.



## 65.10 Prerequisites

Use an existing isolated CH65_LAB database and approved provider warehouse. Verify privileges to create schemas, tables and secure views, grant access to the selected objects and create the share. The share owner also needs global MANAGE SHARE TARGET for recipient changes. Confirm an operator can perform emergency removal.

The consumer needs an importer with IMPORT SHARE and CREATE DATABASE, a grants administrator, an existing CH65_WH warehouse and a named test user. Reserve unused object names. Review future, inherited and PUBLIC grants. Do not substitute a production dataset.

## 65.11 Confirm both account contexts

Run this separately in each account using fresh sessions. Exchange the results through the approved onboarding channel.

```sql
SELECT CURRENT_ORGANIZATION_NAME(), CURRENT_ACCOUNT_NAME(),
       CURRENT_ACCOUNT(), CURRENT_REGION(), CURRENT_ROLE(), CURRENT_WAREHOUSE();
```

Verify that the accounts differ and that CURRENT_REGION() matches. Use the region-specific alternative in §65.66 if regions differ.

## 65.12 Distinguish account identifiers

CURRENT_ACCOUNT() returns the account locator. Copy the exact consumer value into the mapping and simulation placeholders. For ALTER SHARE use the independently verified organization and account names separated by a dot. Confirm both identify the same recipient. Never substitute an account URL for a locator.

## 65.13 Consumer Inventory

Record consumer organization, Snowflake account identifier, environment,
business purpose, owners, technical contact, classification, approval
date, review date, and expiration.



## 65.14 Avoid Sharing Raw Operational Schemas

Avoid exposing RAW, STAGING, TEMP, INTERNAL, or PIPELINE_METADATA unless
explicitly required. Prefer source → sharing schema → secure consumer
views → share.

## 65.15 Provider — build the private fixture

```sql
CREATE SCHEMA CH65_LAB.PRIVATE_DATA;
CREATE SCHEMA CH65_LAB.PUBLISHED;

CREATE TABLE CH65_LAB.PRIVATE_DATA.CASES (
    case_id NUMBER, partner_code VARCHAR, status VARCHAR, internal_note VARCHAR
);
CREATE TABLE CH65_LAB.PRIVATE_DATA.ACCESS_MAP (
    account_locator VARCHAR NOT NULL, partner_code VARCHAR NOT NULL
);

INSERT INTO CH65_LAB.PRIVATE_DATA.CASES
    (case_id, partner_code, status, internal_note)
VALUES (1, 'A', 'OPEN', 'a1'),
       (2, 'A', 'OPEN', 'a2'),
       (3, 'A', 'CLOSED', 'a3'),
       (4, 'B', 'REVIEW', 'b1'),
       (5, 'B', 'OPEN', 'b2');
```

REVIEW occurs only for Partner B. OPEN exists for both partners, so counting OPEN also detects leakage that a simple status check would miss.

## 65.16 Provider — map the approved consumer

Use the consumer locator from §65.11. Only the designated entitlement owner should be able to change ACCESS_MAP. A change to this table can change shared results immediately.

```sql
INSERT INTO CH65_LAB.PRIVATE_DATA.ACCESS_MAP (account_locator, partner_code)
VALUES ('<CONSUMER_LOCATOR>', 'A');

SELECT account_locator, partner_code, COUNT(*) AS mapping_rows
FROM CH65_LAB.PRIVATE_DATA.ACCESS_MAP
GROUP BY account_locator, partner_code;
```

Require exactly one result with the verified locator, partner A and one mapping row. Stop on a second partner, another account or a duplicate. The provider must remain unmapped.

## 65.17 Publish only the two required columns

The contract contains STATUS and CASE_COUNT. Keep case identifiers, internal notes, partner codes and the account mapping private. A new field requires a separate exposure review.

## 65.18 Minimum Necessary Data

Only share columns the consumer actually needs. Data availability is not
authorization to share it.

## 65.19 Provider — filter before aggregation

```sql
CREATE SECURE VIEW CH65_LAB.PUBLISHED.CASE_COUNTS_V1 AS
SELECT c.status, COUNT(*) AS case_count
FROM CH65_LAB.PRIVATE_DATA.CASES AS c
WHERE EXISTS (
    SELECT 1 FROM CH65_LAB.PRIVATE_DATA.ACCESS_MAP AS m
    WHERE m.account_locator = CURRENT_ACCOUNT()
      AND m.partner_code = c.partner_code
)
GROUP BY c.status;
```

EXISTS prevents duplicate matching rows from multiplying counts. An unmapped identity sees no groups. An incorrect second partner mapping would still expand access, so audit the mapping independently. SECURE alone does not restrict rows.

## 65.20 Provider — test both identities before sharing

In a fresh provider session, query the secure view without simulation. The unmapped provider should see no rows through this view.

```sql
SELECT status, case_count FROM CH65_LAB.PUBLISHED.CASE_COUNTS_V1
ORDER BY status;
```

Next simulate the approved consumer for the secure view only. Use the same locator value stored in ACCESS_MAP.

```sql
ALTER SESSION SET SIMULATED_DATA_SHARING_CONSUMER = '<CONSUMER_LOCATOR>';
SELECT status, case_count FROM CH65_LAB.PUBLISHED.CASE_COUNTS_V1
ORDER BY status;
ALTER SESSION UNSET SIMULATED_DATA_SHARING_CONSUMER;
```

Expect CLOSED = 1 and OPEN = 2, with no REVIEW. Always unset the session parameter, including after a query error, or close that session. Verify the unsimulated result is empty again. Simulation tests view logic. It cannot verify real target authorization or consumer role grants.

## 65.21 Sensitive Data

Review PII, PHI, PCI, financial data, internal identifiers, security
metadata, secrets, and restricted business data before sharing.



## 65.22 Create a dedicated share

```sql
CREATE SHARE CH65_CASES;
```

## 65.23 Verify the new share

```sql
SHOW SHARES LIKE 'CH65_CASES';
```

Match the exact outbound name because underscores in LIKE are wildcards. Confirm the target list is empty.

## 65.24 Grant database usage

```sql
GRANT USAGE ON DATABASE CH65_LAB TO SHARE CH65_CASES;
```

## 65.25 Grant published schema usage

```sql
GRANT USAGE ON SCHEMA CH65_LAB.PUBLISHED TO SHARE CH65_CASES;
```

## 65.26 Grant only the tested view

```sql
GRANT SELECT ON VIEW CH65_LAB.PUBLISHED.CASE_COUNTS_V1 TO SHARE CH65_CASES;
```

## 65.27 Review the published objects

```sql
SHOW GRANTS TO SHARE CH65_CASES;
DESCRIBE VIEW CH65_LAB.PUBLISHED.CASE_COUNTS_V1;
```

Verify only database USAGE, published schema USAGE and SELECT on the two-column view. Never grant SELECT on CASES or ACCESS_MAP to resolve an empty result.

## 65.28 Provider approval before authorization

Compare the approved organization, account and locator against the exact mapping, simulation output and share grants. Confirm the role can remove recipients. Stop if any check is inconclusive.

## 65.29 Authorize only Partner A

```sql
ALTER SHARE CH65_CASES ADD ACCOUNTS = <CONSUMER_ORG>.<CONSUMER_ACCOUNT>;
SHOW SHARES LIKE 'CH65_CASES';
```

Keep sharing restrictions enabled. Confirm the exact outbound share has one intended target in the `to` field. SHOW GRANTS OF SHARE lists only accounts that have imported the share. Check that separately after §65.36.

## 65.30 Multiple consumers

Do not add another target to this exercise. In a shared contract, every target can potentially reach every directly granted view. Each additional mapping and each new view needs an independent test against every affected audience.

## 65.31 Different Consumer Requirements

If consumers need different data contracts, use separate views/shares
such as `CUSTOMER_DETAIL_SHARE` and `CUSTOMER_AGGREGATE_SHARE`.

## 65.32 Why Separate Shares

Separate shares improve access boundaries, auditing, revocation,
lifecycle management, and consumer-specific contract enforcement.



## 65.33 Consumer Receives Share Information

Provide the provider account identifier, share name, dataset
description, schema documentation, support contact, freshness
expectation, and change policy.

## 65.34 Consumer — verify the session

```sql
SELECT CURRENT_ORGANIZATION_NAME(), CURRENT_ACCOUNT_NAME(),
       CURRENT_ACCOUNT(), CURRENT_REGION(), CURRENT_ROLE(), CURRENT_WAREHOUSE();
```

Match the approved locator and region from §65.11. Leave the simulation parameter unset.

## 65.35 Discover the inbound share

```sql
SHOW SHARES;
SHOW DATABASES LIKE 'CH65_INBOUND';
```

Confirm the exact inbound provider and share name. Check for existing imports and name conflicts. A share can be consumed only once per account.

## 65.36 Import once

Use an authorized importer. Replace the entire placeholder with the full share identifier shown in the inbound listing, including its provider prefix. Skip creation for an existing verified import.

```sql
CREATE DATABASE CH65_INBOUND FROM SHARE <FULL_INBOUND_SHARE_NAME>;
```

## 65.37 Verify origin and consumption

In the consumer account check the database origin.

```sql
SHOW DATABASES LIKE 'CH65_INBOUND';
```

In the separate provider account confirm the expected consumer has imported it.

```sql
SHOW GRANTS OF SHARE CH65_CASES;
```

## 65.38 Consumer — inspect schemas

```sql
SHOW SCHEMAS IN DATABASE CH65_INBOUND;
```

Confirm that PUBLISHED is available and PRIVATE_DATA is inaccessible.

## 65.39 Inspect the interface

```sql
SHOW VIEWS IN SCHEMA CH65_INBOUND.PUBLISHED;
```

Confirm CASE_COUNTS_V1. Check visibility with the imported database owner if the inspecting role lacks access.

## 65.40 Define the acceptance test

The test user needs the imported role privileges and an active warehouse. Defer the data query until §65.48. An administrator’s successful query does not establish end-user access.

## 65.41 Inspect existing consumer compute

```sql
SHOW WAREHOUSES LIKE 'CH65_WH';
```

Verify the approved warehouse, resource controls, auto-suspend and cost owner. Do not provision compute implicitly during access troubleshooting.

## 65.42 Compute Ownership

The provider owns the data. The consumer controls its warehouse,
concurrency, and query cost.

## 65.43 Query Cost

Consumers should monitor warehouse runtime, credits, concurrency, query
efficiency, auto-suspend, and warehouse sizing.



## 65.44 Create the local analyst role

```sql
CREATE ROLE CH65_ANALYST;
```

## 65.45 Delegate the direct share grants

```sql
GRANT IMPORTED PRIVILEGES ON DATABASE CH65_INBOUND TO ROLE CH65_ANALYST;
```

Use the imported database owner or an authorized grant administrator. This delegates the direct grant bundle, including later additions. For a provider using shared database roles, follow [Chapter 62](62-snowflake-provider-consumer-configuration.md).

## 65.46 Grant separate warehouse access

```sql
GRANT USAGE ON WAREHOUSE CH65_WH TO ROLE CH65_ANALYST;
```

## 65.47 Assign the named test user

```sql
GRANT ROLE CH65_ANALYST TO USER <CONSUMER_USER>;
SHOW GRANTS TO ROLE CH65_ANALYST;
SHOW GRANTS OF ROLE CH65_ANALYST;
```

Verify the intended test user, imported privileges and warehouse grant. Review inherited roles and PUBLIC access separately.

## 65.48 Query as the consumer analyst

```sql
USE ROLE CH65_ANALYST;
USE SECONDARY ROLES NONE;
USE WAREHOUSE CH65_WH;
SELECT CURRENT_ACCOUNT(), CURRENT_USER(), CURRENT_ROLE(), CURRENT_WAREHOUSE();
SELECT status, case_count FROM CH65_INBOUND.PUBLISHED.CASE_COUNTS_V1
ORDER BY status;
```

Expect exactly CLOSED = 1 and OPEN = 2. Confirm the consumer locator and record the query ID and UTC time.

## 65.49 Provider — compute an independent baseline

```sql
SELECT status, COUNT(*) AS expected_cases
FROM CH65_LAB.PRIVATE_DATA.CASES
WHERE partner_code = 'A'
GROUP BY status ORDER BY status;
```

Compare this restricted source calculation with the actual consumer result. An ordinary provider query against the account-filtered view returns zero groups because the provider is unmapped.

## 65.50 Consumer — reconcile totals

```sql
SELECT COUNT(*) AS status_groups, SUM(case_count) AS total_cases
FROM CH65_INBOUND.PUBLISHED.CASE_COUNTS_V1;
```

Require two groups and three total cases. Compare individual statuses as well. Totals can match even when the wrong records are included.

## 65.51 Consumer — check excluded data

```sql
SELECT status, case_count FROM CH65_INBOUND.PUBLISHED.CASE_COUNTS_V1
WHERE status = 'REVIEW' OR (status = 'OPEN' AND case_count <> 2);
```

Expect zero rows. This test alone would also pass for an empty view, so require the positive results in §§65.48–50.

## 65.52 Consumer — confirm the schema

```sql
DESCRIBE VIEW CH65_INBOUND.PUBLISHED.CASE_COUNTS_V1;
```

Require STATUS as text and CASE_COUNT as a number. No other columns belong in this contract.

## 65.53 Consumer — verify private object and column denial

Run each query separately as the same working analyst. The first two should fail with unavailable or unauthorized objects. The last should fail because the column is absent.

```sql
SELECT COUNT(*) FROM CH65_INBOUND.PRIVATE_DATA.CASES;
```

```sql
SELECT COUNT(*) FROM CH65_INBOUND.PRIVATE_DATA.ACCESS_MAP;
```

```sql
SELECT internal_note FROM CH65_INBOUND.PUBLISHED.CASE_COUNTS_V1;
```

A warehouse failure is inconclusive. Even a successful private-table query returning zero is a failure of the access boundary. Confirm the summary remains usable and record each outcome.

## 65.54 Validate freshness

The lab fixture is static. For a live feed agree on the latest expected source batch and delivery deadline. Compare provider completion with an independently verified consumer result for the same release. A current query timestamp alone cannot prove that ingestion succeeded.

## 65.55 Review a new shared object

An additional view can introduce a second route to the same source. Check its account filter and projection before granting access. Test the unmapped account, every approved mapping and the analyst role in isolation. Reconcile all share recipients before adding the view. Skip change examples during initial validation.

## 65.56 Add Column

Treat every new consumer-facing column as possible new exposure. Review
classification, consumer need, compatibility, security, and
documentation.

## 65.57 Withdraw one object from every target

Use only when the whole view is being withdrawn or contained. This affects all users who rely on the direct grant. Skip it when testing removal of a single consumer.

```sql
REVOKE SELECT ON VIEW CH65_LAB.PUBLISHED.CASE_COUNTS_V1 FROM SHARE CH65_CASES;
SHOW GRANTS TO SHARE CH65_CASES;
```

Check for alternative grants and verify the affected view is inaccessible to existing consumers.

## 65.58 Withdraw one account and verify denial

For planned teardown, complete the positive and negative tests first. Verify the target identity and approval. As the provider, remove the account while leaving the lab view and consumer test role intact.

```sql
ALTER SHARE CH65_CASES REMOVE ACCOUNTS = <CONSUMER_ORG>.<CONSUMER_ACCOUNT>;
SHOW SHARES LIKE 'CH65_CASES';
```

Confirm the dedicated share has no targets. In a fresh consumer analyst session with working compute run a new query.

```sql
SELECT MAX(case_count) AS largest_group
FROM CH65_INBOUND.PUBLISHED.CASE_COUNTS_V1;
```

Require an access or object-resolution failure. Successful execution with no data indicates that a query path remains. A disabled login or warehouse error cannot establish revocation. After recording the denial, retire the matching private entitlement under change control and verify that simulating the former recipient returns no groups. Review downstream copies separately.

## 65.59 Share retirement

DROP SHARE immediately disrupts all recipients and cannot be undone. Use it only for separately approved retirement after checking targets, dependencies and audit requirements. A replacement with the same name does not reconnect existing consumer databases. Follow §65.89 for accidental loss.

## 65.60 Shared Objects Are APIs

Consumers depend on object names, columns, data types, semantics,
freshness, and availability.

## 65.61 Additive Change

Even additive changes require review because new fields may expose
sensitive information.

## 65.62 Breaking Change

Dropping/renaming columns, changing types, grain, filtering, or semantic
meaning requires consumer-impact analysis.

## 65.63 Versioning

For a change to the grouping or access rule, prepare CASE_COUNTS_V2 separately. Run both positive and negative tests against V2 before exposing it to the approved audience. Document migration and rollback criteria.

## 65.64 Deprecation

Create V2 → notify consumers → migration period → validate migration →
retire V1.



## 65.65 Same-region direct sharing

The direct share in this lab requires both accounts to be in the same Snowflake region. Confirm the actual CURRENT_REGION() values before granting any target. Matching cloud provider names alone are insufficient.

## 65.66 Cross-region sharing

For another region evaluate a listing with cross-cloud auto-fulfillment or a supported replication design with local sharing. Verify eligible objects, destination authorization, replication lag, transfer and storage costs, and data residency. See [Chapter 64](64-snowflake-listings-marketplace.md) for listing operations.

## 65.67 Cross-cloud identity review

Do not reuse a regional locator mapping unchanged across deployments. Verify the identity seen by each destination, rebuild the approved entitlement set where appropriate and retest the secure view. Validate revocation in every destination, including the time until a replicated mapping change takes effect.

## 65.68 Why This Matters

Cross-account does not necessarily mean same region, cloud, or
organization. Verify architecture before implementation.



## 65.69 Least Privilege

The provider shares minimum necessary data. The consumer grants minimum
necessary local access.

## 65.70 Provider Security

Provider controls objects, rows, columns, consumer authorization, and
share lifecycle.

## 65.71 Consumer Security

Consumer controls local roles, users, warehouses, downstream access, and
applications.

## 65.72 Shared Data Is Still Sensitive

Sharing does not change classification. PHI remains PHI, PII remains
PII, and confidential data remains confidential.

## 65.73 Auditability

Maintain evidence of approval, shared data, consumer account, start
date, contract changes, and access termination.



## 65.74 Provider monitoring

Compare share targets, object grants and private entitlement changes with the approval record. SHOW SHARES displays up to three outbound targets. For a larger inventory, use a role authorized to query the following provider view.

```sql
SELECT name, target_accounts, modified_on
FROM SNOWFLAKE.ACCOUNT_USAGE.SHARES
WHERE deleted_on IS NULL AND name = 'CH65_CASES';
```

This inventory can lag by up to three hours. Use live checks for immediate incident decisions. Compare authorized accounts with actual imports from SHOW GRANTS OF SHARE and investigate stale mappings separately.

## 65.75 Consumer Monitoring

Monitor imported database availability, query failures, warehouse
health, freshness, schema changes, and downstream failures.

## 65.76 Share Inventory

Maintain share, consumer, data product, owner, classification, and
review cadence.

## 65.77 Access Review

Periodically verify consumer approval, purpose, dataset requirement,
sensitive fields, ownership, contract status, and expiration.



## 65.78 Consumer cannot find the share

Check the region, authorized outbound target and exact inbound share name under a role with IMPORT SHARE. Do not infer that an account is unauthorized just because it has not imported the share yet.

## 65.79 Import fails

Check IMPORT SHARE and CREATE DATABASE, verify whether the account already imported the share, then check for a local database name collision. Preserve existing consumer dependencies.

## 65.80 Database exists but view is missing

```sql
SHOW GRANTS TO SHARE CH65_CASES;
```

Run this as the provider. Verify the database and schema USAGE, view SELECT and dependency health. On the consumer, compare the imported database origin and the role’s privileges.

## 65.81 Consumer Permission Error

Check imported privileges, consumer role, role hierarchy, and warehouse
usage. Do not solve normal access issues with excessive admin
privileges.

## 65.82 No active warehouse

```sql
USE WAREHOUSE CH65_WH;
```

Confirm USAGE, auto-resume and available credit quota. Resolve compute errors before interpreting any denial test.

## 65.83 The view returns no rows

Compare the consumer’s CURRENT_ACCOUNT() value to the exact approved locator. Verify the partner mapping, confirm the source contains qualifying rows and repeat §65.20 from an isolated provider session. A new account name, incorrect locator or missing mapping should trigger investigation. Never remove the filter to restore availability.

## 65.84 Stale Data

Check source ingestion, provider transformation, secure-view logic,
freshness timestamp, and pipeline/task failures.

## 65.85 Query Slowness

Inspect consumer warehouse size, queueing, concurrency, query profile,
scan volume, and pruning before provider-side data design.

## 65.86 Consumer sees another partner’s data

Treat this as a potential security incident. Contain the affected target or withdraw the faulty view across recipients. Review mapping history, alternate shares, newly added views and the last verified safe result. Preserve restricted evidence and notify security through the incident process.

## 65.87 Cross-Account Sharing Incidents

Examples include inaccessible, stale, incorrect, or overexposed data;
schema breaks; accidental consumer removal; accidental share drops; and
provider source failures.

## 65.88 Accidental account removal

Confirm that the removal was unintended and approval remains valid. Verify the correct locator and mapping before restoring only that target. Inspect the consumer’s existing import and grants. Retest the expected groups and denied queries before restarting jobs.

## 65.89 Accidental share drop

1. Identify affected consumers and pause dependent jobs. Preserve grants, change records, approvals and query IDs.
2. Reconstruct the definition from version control. Validate the secure view and account mapping before restoring access.
3. Recreate the share, restore only approved grants, review them and reauthorize verified targets.
4. Each consumer must create a new database from the new share. Use a fresh destination name and preserve the previous configuration for investigation.
5. Reapply the required local permissions to the new import, test the analyst role and update dependent references under change control.
6. Confirm data, exclusions and freshness before resuming workloads. Record the outage and prevention actions.

## 65.90 Unauthorized Exposure

Contain → revoke/correct → preserve evidence → identify consumers →
assess exposure → engage security/compliance → controlled restoration.



## 65.91 Provider onboarding runbook

1. Verify both identities, region, purpose, approvals, contract and review date.
2. Restrict write access to the private mapping. Verify the approved locator and partner.
3. Create the secure view and test the unmapped and simulated identities.
4. Create the share, review exact object grants and verify removal authority.
5. Add only the intended target. Confirm authorization, then consumption after import.
6. Compare actual consumer results against the independent source baseline and retain evidence.

## 65.92 Consumer onboarding runbook

1. Verify the provider, inbound share, region and availability of an existing import.
2. Confirm the database origin and published view.
3. Delegate the imported grant bundle and approved warehouse to the test role.
4. Confirm the actual consumer locator, effective role, positive results and all three expected failures.
5. Record the support owner, freshness target and downstream dependencies.

## 65.93 Offboarding and lab cleanup

For planned withdrawal, notify the consumer and stop scheduled jobs. Perform §65.58 before removing test-user access. Verify the mapping has been retired and review any retained exports.

After cleanup approval, remove only this run’s lab grants, imported database and local analyst role. Confirm the provider share is unused before retiring it. Remove the lab view, fixture, entitlement table and empty schemas after checking dependencies. Preserve the existing database, warehouse and named test user.

## 65.94 Emergency Revocation Runbook

Declare incident → identify share/consumer → remove authorization/object
access → validate containment → preserve evidence → assess exposure →
engage security/compliance → correct root cause → re-authorize only
after approval → validate → monitor.



## 65.95 Healthcare partner request

A healthcare partner requests patient identifiers, status and state for reporting. Determine whether a summary meets the purpose. An identifier can remain sensitive even after names are removed. Document the approved population and purpose with data, security and privacy owners before any release.

## 65.96 Define the approved population

Verify that the authoritative source associates each record with the intended partner. State of residence alone does not establish entitlement. Test two patients in the same state assigned to different partners and a patient with no authorized assignment.

## 65.97 Choose the minimum contract

For aggregate reporting, agree on the business unit, time window and status definitions. Counting cases can overcount patients. Apply the partner restriction first, then count at the approved grain. Review small groups, overlapping categories and repeated releases for disclosure risk.

## 65.98 Bind the approved recipient

Reconcile the partner agreement, environment and region with the consumer locator. Require review for any entitlement change. One account containing multiple business units still has a single account locator, so add separate access boundaries where needed.

## 65.99 Validate the imported product

Use a synthetic release before sensitive onboarding. Verify the consumer database origin, effective analyst role and absence of private objects. Confirm the data contract matches the approved population even when unrelated partners share the same statuses.

## 65.100 Separate reporting from record-level access

For an independently authorized follow-up workflow, isolate the detail contract and its users. Reassess linkage risk for partner-specific identifiers. Do not add patient columns to a summary share to accommodate one exception.

## 65.101 Document privacy tests

Review queries, schema metadata, previews and downstream extracts for unintended identifiers. Include tests for wrong-account access, expired entitlements and rare-group disclosure. The synthetic case-count exercise demonstrates filtering only and cannot establish healthcare privacy compliance.

## 65.102 Record end-to-end evidence

| Lab checkpoint | Required result |
| --- | --- |
| Provider without mapping | Empty view |
| Simulated and actual Partner A | CLOSED = 1 and OPEN = 2 |
| Partner B controls | No REVIEW group and no extra OPEN case |
| Private tables and internal note | Inaccessible |
| After target removal | New query denied |

Record observed results separately with UTC times, role names, query IDs, approver and follow-up owner. Never include raw patient records in the validation log.

## 65.103 Common Mistakes

Avoid wrong consumer identifiers, raw operational sharing, `SELECT *`,
unnecessary PII/PHI, missing usage/object privileges, adding consumers
before grant review, overly broad shares, missing
contracts/versioning/reviews/expiration/inventory/revocation procedures,
assuming all cross-region/cloud topologies work identically, and blaming
provider storage before investigating consumer compute.

## 65.104 Production Standards

Every consumer should have documented justification and independently
verified identifiers. Every shared dataset should have an owner. Prefer
dedicated sharing layers, explicit columns, minimum necessary data,
classification, secure views, grant review, separate shares for
different contracts, controlled consumer RBAC, documented freshness,
API-like schema management, versioning, notifications, periodic access
reviews, topology validation, emergency revocation, and end-to-end
validation.

## 65.105 SRE/DBRE Cross-Account Sharing Checklist

Validate business purpose, provider/consumer accounts, consumer
identifier, owners, classification, security/compliance review, sharing
schema, secure view, explicit columns, filters, sensitive exclusions,
share and grants, consumer authorization, imported database, consumer
role/warehouse, row counts, schema, representative records, freshness,
security boundary, monitoring, inventory, review date, offboarding, and
emergency revocation.

## 65.106 Operational Quick Reference

Provider: verify consumer → classify → sharing schema → secure view →
share → grants → review → authorize.

Consumer: discover share → create imported database → local role →
imported privileges → warehouse → query → validate → monitor.

## 65.107 Key Takeaways

1.  Secure Cross-Account Data Sharing provides governed
    account-to-account access.
2.  Traditional export/import pipelines are not required for standard
    secure sharing.
3.  The provider retains source-data control.
4.  The consumer generally supplies query compute.
5.  Provider and consumer security responsibilities are separate.
6.  Verify provider and consumer account context.
7.  Never guess account identifiers.
8.  Maintain consumer inventory.
9.  Prefer a dedicated sharing schema.
10. Prefer curated secure consumer-facing views.
11. Avoid `SELECT *`.
12. Share minimum necessary data.
13. Use row filtering where required.
14. Use aggregation where detail is unnecessary.
15. Classification remains applicable after sharing.
16. Review grants before authorization.
17. Separate shares when contracts differ.
18. Consumers should use controlled RBAC.
19. Validate provider/consumer row counts.
20. Validate schema and representative records.
21. Define freshness expectations.
22. Treat shared schemas as APIs/data contracts.
23. Review new columns as potential exposure.
24. Version breaking changes.
25. Use controlled deprecation.
26. Validate cross-region/cloud topology.
27. Troubleshoot consumer performance from consumer compute/query layers
    first.
28. Unauthorized exposure is a security incident.
29. Maintain onboarding, offboarding, and emergency-revocation runbooks.
30. Perform end-to-end validation after significant sharing changes.

## 65.108 Chapter completion checklist

- [ ] Distinguish account authorization, private entitlement and consumer role access.
- [ ] Verify the account locator and test both mapped and unmapped behavior.
- [ ] Reconcile the approved groups and demonstrate denial of private objects.
- [ ] Verify audience, import, withdrawal and downstream retention separately.
- [ ] Explain the consumer-side recovery steps after a share is dropped.

### Snowflake documentation

- [Secure Data Sharing overview](https://docs.snowflake.com/en/user-guide/data-sharing-intro)
- [Create and configure shares](https://docs.snowflake.com/en/user-guide/data-sharing-provider)
- [Consume imported data](https://docs.snowflake.com/en/user-guide/data-share-consumers)
- [ALTER SHARE](https://docs.snowflake.com/en/sql-reference/sql/alter-share)
- [Sharing across databases](https://docs.snowflake.com/en/user-guide/data-sharing-multiple-db)
- [Secure views and simulated consumers](https://docs.snowflake.com/en/user-guide/data-sharing-secure-views)
- [SHOW GRANTS](https://docs.snowflake.com/en/sql-reference/sql/show-grants)
- [DROP SHARE](https://docs.snowflake.com/en/sql-reference/sql/drop-share)
- [CURRENT_ACCOUNT](https://docs.snowflake.com/en/sql-reference/functions/current_account)
- [Delegating sharing privileges](https://docs.snowflake.com/en/user-guide/security-access-privileges-shares)
- [SHOW SHARES](https://docs.snowflake.com/en/sql-reference/sql/show-shares)
- [Account Usage share inventory](https://docs.snowflake.com/en/sql-reference/account-usage/shares)

Next chapter — [Snowflake Database Replication](66-snowflake-database-replication.md)
