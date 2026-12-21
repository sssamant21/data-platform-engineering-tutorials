# Chapter 61 — Snowflake Secure Data Sharing

## 61.1 Overview

A partner needs the number of active and inactive subscriptions in its own portfolio. The provider retains the subscription records and exposes only two summary columns through a secure view. The consumer imports the share as a read-only database and grants a local analyst role access.

**Lab route.** Use two approved nonproduction accounts in the same Snowflake region. Follow §§61.6–15 once, then run §§61.75–79. Finish with §61.41 to verify revocation. The other sections explain design choices and separate administrative operations. Never run the chapter as one script.

## 61.2 Why Secure Data Sharing Matters

Traditional data exchange often requires export, file creation,
transfer, copying, loading, and synchronization. Secure Data Sharing
removes much of this operational pipeline.

## 61.3 Provider and Consumer

The provider account exposes data. The consumer account receives
controlled access to the shared data.

## 61.4 Where the data lives

A direct share exposes provider data in the same region without a separate consumer storage copy. For other regions or clouds, evaluate a listing with cross-cloud auto-fulfillment or a supported replication design. Include transfer, replication cost and refresh lag in that design.

## 61.5 Who pays for compute

In this lab, a full consumer account pays for its own query warehouse. A provider-managed reader account has a different billing model in which the provider pays for reader compute. Provider transformations and validation queries can also consume credits.

## 61.6 Prepare the two accounts

Use an existing isolated permanent provider database named CH61_LAB with no broad future grants. Reserve unused schemas CH61_PRIVATE and CH61_API and an unused share CH61_SUMMARY. In the consumer account reserve the unused database CH61_INBOUND, an existing dedicated role CH61_ANALYST and an approved warehouse CH61_WH. Confirm that the test user can assume that role and that it has no inherited administrative access.

| Operator | Required authority |
| --- | --- |
| Provider object administrator | Create schemas, table and secure view, read the source and grant the required object privileges |
| Provider share administrator | Global CREATE SHARE to create the share, then share OWNERSHIP and global MANAGE SHARE TARGET to add or remove accounts |
| Consumer importer | Global IMPORT SHARE and CREATE DATABASE |
| Consumer access administrator | Authority to grant imported privileges and warehouse usage |

Run the identity check separately in each account. Compare the organization, account name, locator and region against the approved request. Stop on a mismatch. Verify names are unused with an administrator who can see the relevant objects. Use separate sessions and stop on any error.

```sql
SELECT CURRENT_ORGANIZATION_NAME(), CURRENT_ACCOUNT_NAME(),
       CURRENT_ACCOUNT(), CURRENT_REGION(), CURRENT_ROLE();
```

The SQL templates use angle-bracket placeholders. Substitute verified values before executing them. Never substitute a production target for the lab.

## 61.7 Provider — create the synthetic source

Use an approved provider warehouse. Partner B has an extra active subscription that must never contribute to Partner A’s totals.

```sql
CREATE SCHEMA CH61_LAB.CH61_PRIVATE;
CREATE SCHEMA CH61_LAB.CH61_API;

CREATE TABLE CH61_LAB.CH61_PRIVATE.SUBSCRIPTIONS (
    subscription_id NUMBER,
    partner_code VARCHAR,
    status VARCHAR,
    internal_note VARCHAR
);

INSERT INTO CH61_LAB.CH61_PRIVATE.SUBSCRIPTIONS
    (subscription_id, partner_code, status, internal_note)
VALUES (1, 'A', 'ACTIVE', 'test-1'),
       (2, 'A', 'ACTIVE', 'test-2'),
       (3, 'A', 'INACTIVE', 'test-3'),
       (4, 'B', 'ACTIVE', 'excluded');
```

## 61.8 Provider — define the partner contract

Filter before aggregation. This view is dedicated to Partner A. Every account added to this share will see the same summary.

```sql
CREATE SECURE VIEW CH61_LAB.CH61_API.SUBSCRIPTION_COUNTS_V1 AS
SELECT status, COUNT(*) AS subscription_count
FROM CH61_LAB.CH61_PRIVATE.SUBSCRIPTIONS
WHERE partner_code = 'A'
GROUP BY status;
```

## 61.9 Provider — verify the view before sharing

```sql
SELECT status, subscription_count
FROM CH61_LAB.CH61_API.SUBSCRIPTION_COUNTS_V1
ORDER BY status;

DESCRIBE VIEW CH61_LAB.CH61_API.SUBSCRIPTION_COUNTS_V1;
```

Expect exactly ACTIVE = 2 and INACTIVE = 1. A count of three ACTIVE subscriptions means the other partner is included. Stop if either count or the two-column contract differs.

## 61.10 Provider — create an empty share

```sql
CREATE SHARE CH61_SUMMARY;
```

Creation and authorization are separate operations. Leave the share without consumer accounts until the object review passes.

## 61.11 Provider — grant the contract only

```sql
GRANT USAGE ON DATABASE CH61_LAB TO SHARE CH61_SUMMARY;
GRANT USAGE ON SCHEMA CH61_LAB.CH61_API TO SHARE CH61_SUMMARY;
GRANT SELECT ON VIEW CH61_LAB.CH61_API.SUBSCRIPTION_COUNTS_V1
    TO SHARE CH61_SUMMARY;
```

## 61.12 Provider — verify both sides of the grant

```sql
SHOW GRANTS TO SHARE CH61_SUMMARY;
SHOW SHARES LIKE 'CH61_SUMMARY';
```

**TO** lists the granted object privileges. Confirm only the database, API schema and approved view from §61.11. Inspect the exact OUTBOUND share’s `to` column for the lab recipient. SHOW GRANTS OF SHARE lists only accounts that have already imported the share. Expect no recipients yet. Stop if the private schema, source table or an unexpected recipient appears.

## 61.13 Provider — authorize the approved account

Adding a target exposes all directly granted objects in this share to that account. Confirm the approved Partner A identity with a second reviewer. Use the Snowflake SQL form `organization.account` with a dot between the names. Keep account sharing restrictions enabled.

```sql
ALTER SHARE CH61_SUMMARY
    ADD ACCOUNTS = <CONSUMER_ORG>.<CONSUMER_ACCOUNT>;
SHOW SHARES LIKE 'CH61_SUMMARY';
```

Verify exactly one intended recipient. If it is wrong, contain the exposure immediately using §61.74.

## 61.14 Consumer — import and delegate access

Switch to the consumer account. Run SHOW SHARES first. Copy the full inbound share identifier, including the provider prefix, exactly as displayed. Replace the entire placeholder in the second block. Do not create a second database if this share is already imported.

```sql
SHOW SHARES;
```

```sql
CREATE DATABASE CH61_INBOUND
    FROM SHARE <FULL_INBOUND_SHARE_NAME>;
```

As the imported database owner or an authorized grants administrator, delegate the directly shared privileges. Have the warehouse administrator grant usage if needed.

```sql
GRANT IMPORTED PRIVILEGES ON DATABASE CH61_INBOUND
    TO ROLE CH61_ANALYST;
GRANT USAGE ON WAREHOUSE CH61_WH TO ROLE CH61_ANALYST;
```

IMPORTED PRIVILEGES exposes the bundle granted directly to the share, including later additions. If a provider instead shares database roles, grant the appropriate imported database role to a local account role. Review both paths when a share mixes them.

## 61.15 Consumer — test as the analyst

Use a dedicated analyst session. Disable secondary roles so unrelated grants cannot hide an access problem. Check inherited privileges separately.

```sql
USE ROLE CH61_ANALYST;
USE SECONDARY ROLES NONE;
USE WAREHOUSE CH61_WH;

SELECT status, subscription_count
FROM CH61_INBOUND.CH61_API.SUBSCRIPTION_COUNTS_V1
ORDER BY status;
```

Require the same two rows as §61.9. Continue with the independent checks in §§61.75–79 before declaring success.

## 61.16 Read-only access and downstream copies

The consumer cannot change the shared source through its imported database. An authorized query can still produce an export or a persistent table in a different writable database. Document permitted uses, retention and disposal. Revocation cannot erase copies already made.

## 61.17 Provider Controls Data Changes

When provider data changes, the consumer's shared view of current
provider data changes accordingly without a traditional export/reload
pipeline.

## 61.18 Sharing a Schema Is Not Automatic

Granting schema `USAGE` does not automatically expose every table.
Required object privileges must also be granted.

## 61.19 Share Only What Is Required

Apply least privilege. If a consumer needs only a customer summary, do
not expose unrelated customer addresses, payment information,
identifiers, or operational data.

## 61.20 What a secure view protects

A secure view limits visibility of its definition and restricts optimizations that could expose protected data indirectly. Its SQL determines which rows and columns appear. In §61.8 the WHERE clause enforces the partner scope. The SECURE keyword alone does not filter rows, mask identifiers or guarantee anonymity.

## 61.21 Why Secure Views Matter

Secure views can control exposed columns, business logic, derived
values, abstraction, and the consumer-facing schema.

## 61.22 Keep the output schema explicit

Declare the projection and aliases explicitly. A wildcard can expose fields during a rebuild or break a view when the underlying schema changes. Test column names, types and row semantics after every relevant source change.

## 61.23 Sharing Sensitive Data

Classify data before sharing: public, internal, confidential, PII, PHI,
PCI, financial, restricted, or other organization-specific classes.

## 61.24 PHI/PII Review

Validate business purpose, approved consumer, required columns/rows,
minimum necessary data, masking/filtering requirements,
legal/compliance/security approval, retention expectations, and
revocation procedures.

## 61.25 Masking policies and shared sessions

Evaluate policies as a real consumer. Provider-side logic that assumes local user and role names can behave differently in a shared session. Verify masked and unmasked expectations using synthetic values. Block release if a restricted value appears or required fields disappear unexpectedly.

## 61.26 Row access and account identity

A static Partner A view is safe only for recipients entitled to Partner A’s data. For multiple partners, use separate contracts or an audited entitlement mapping that denies unknown accounts by default. CURRENT_ACCOUNT() returns an account locator. Do not compare it directly with an organization-qualified account name. Test each allowed account and a nonmatching identity.

## 61.27 Provider Contract Layer

A strong pattern is production data → dedicated sharing schema → secure
views → secure share → consumer.

## 61.28 Private and published schemas

Keep the source and any entitlement mapping in a private schema. Review inherited and future grants before creating objects. The share in §61.11 receives USAGE only on CH61_API within the database.

## 61.29 Design the smallest useful interface

The partner asked for counts by status. A subscription ID would permit individual linkage without improving the answer. Small groups may still reveal information, so evaluate suppression rules and repeated-query risks before sharing real aggregates.

## 61.30 Separate navigation from reading data

Database and schema USAGE let consumers resolve the object hierarchy. SELECT on the approved view supplies the read access. Do not grant the base table to fix an error in a view dependency.

## 61.31 Cross-database dependencies

The lab needs no extra database grants. If the view references another database, grant REFERENCE_USAGE on each additional database to the share **before** granting SELECT on the view. Keep USAGE on the database containing the view. Check indirect dependencies as well.

Database roles cannot carry REFERENCE_USAGE for this multi-database sharing pattern. Use direct share grants and validate access from the consumer. Keep the underlying tables outside the published contract.

## 61.32 Provider Sharing Pattern

Production base data → consumer-facing secure view → share → approved
consumer.

## 61.33 Multiple Consumers

A provider can support multiple consumers, but determine whether each
should receive identical data and controls.

## 61.34 One Share vs. Multiple Shares

Use one share when consumers have the same approved dataset and
lifecycle. Use separate shares when tables, columns, regions, security
policies, contracts, lifecycle, or ownership differ.

## 61.35 Share Naming Standard

Use descriptive names such as:

-   `CUSTOMER_ANALYTICS_SHARE`
-   `PARTNER_CLAIMS_SHARE`
-   `FINANCE_REPORTING_SHARE`
-   `VENDOR_X_PATIENT_SUMMARY_SHARE`

Avoid ambiguous names such as `SHARE1`.

## 61.36 Share Ownership

Every production share should have a business owner, technical owner,
data owner, classification, approved consumers, purpose, review date,
and lifecycle/expiration.

## 61.37 Share Inventory

Maintain an inventory of share, consumer, data, owner, classification,
and review cadence.

## 61.38 Inspect Existing Shares

```sql
SHOW SHARES;
```

## 61.39 Inspect Share Contents

```sql
SHOW GRANTS TO SHARE CH61_SUMMARY;
```

Review for unexpected tables, old schemas, sensitive objects, temporary
objects, and deprecated views.

## 61.40 Review consumer access

SHOW SHARES displays up to three targets. Reconcile the full TARGET_ACCOUNTS field in SNOWFLAKE.ACCOUNT_USAGE.SHARES for the active share (DELETED_ON IS NULL) against the approved inventory. Allow up to three hours for this view to catch up. Ask the consumer owner to review local role membership and inherited grants separately. A provider target list alone cannot establish which analysts have access.

## 61.41 Revoke one consumer and verify denial

For planned lab teardown, finish §§61.75–79 first. Record the successful analyst query and exact target. Run this block as the authorized provider share administrator. Confirm the recipient is absent afterward.

```sql
ALTER SHARE CH61_SUMMARY
    REMOVE ACCOUNTS = <CONSUMER_ORG>.<CONSUMER_ACCOUNT>;
SHOW SHARES LIKE 'CH61_SUMMARY';
```

In a fresh consumer session, repeat the identity and warehouse checks from §61.15 and submit a new query against the imported view.

```sql
SELECT SUM(subscription_count) AS total_subscriptions
FROM CH61_INBOUND.CH61_API.SUBSCRIPTION_COUNTS_V1;
```

Expect an access or object-resolution error. An empty result or a warehouse failure does not prove revocation. If a result is returned, investigate the database origin, alternate shares and account identity immediately. Record both sides of the test and the UTC time. Coordinate the disposal of downstream copies separately.

## 61.42 Revoke an object for every recipient

This alternative provider action affects all recipients using this direct grant. Check other access paths and dependencies before proceeding. Skip it during the single-recipient drill.

```sql
REVOKE SELECT ON VIEW CH61_LAB.CH61_API.SUBSCRIPTION_COUNTS_V1
    FROM SHARE CH61_SUMMARY;
SHOW GRANTS TO SHARE CH61_SUMMARY;
```

Verify denial for the affected view and continued access to any unaffected contracts.

## 61.43 Retire an entire share

DROP SHARE immediately withdraws access for all consumers and cannot be undone. Recreating the same name does not reconnect previous imported databases. Consumers must import the new share again. Use this only for approved retirement after preserving the configuration and checking all dependencies.

```sql
DROP SHARE CH61_SUMMARY;
```

For lab cleanup, first complete §61.41. Confirm that the share belongs to this run and has no remaining recipients. Coordinate removal of the unused imported database, lab-specific grants, view, fixture and empty schemas with their owners. Preserve pre-existing roles, warehouse, database and unrelated grants.

## 61.44 Share Lifecycle

Request → classification → security approval → design → implementation →
consumer validation → production → periodic review → revoke/retire.

## 61.45 Share Request Requirements

Capture consumer, business purpose, requested datasets/columns/rows,
classification, expected duration, consumer account identifier,
business/technical owners, and security approval.

## 61.46 Share Change Management

Treat production share changes like API/data-contract changes. Adding or
removing columns, rows, views, tables, or policies can affect consumers.

## 61.47 Consumer Contract

Document object names, columns, data types, business definitions,
freshness behavior, ownership, support process, change policy, and
deprecation policy.

## 61.48 Schema evolution

A dropped and recreated object has a new identity. Confirm share privileges after deployment, even when its name is unchanged. Review the new definition before regranting any missing access. Test the contract under the consumer role.

## 61.49 Version Consumer Interfaces

For breaking changes, consider parallel interfaces such as
`CUSTOMER_SUMMARY_V1` and `CUSTOMER_SUMMARY_V2` to allow migration.

## 61.50 Do Not Expose Internal Implementation

Avoid exposing staging tables, temporary transformations, internal IDs,
pipeline metadata, debug columns, and operational-only fields unless
explicitly required.

## 61.51 Share Performance

Consumer query performance depends on consumer warehouse sizing, query
design, data volume, pruning, clustering characteristics, concurrency,
and caching behavior.

## 61.52 Provider Compute

Ordinary consumer queries use consumer compute, so the provider does not
need to run an export warehouse for every delivery.

## 61.53 Provider Cost Considerations

Monitor storage, lifecycle, sharing administration, transformation
workloads, replication requirements, and governance overhead.

## 61.54 Consumer Cost Considerations

Consumers should manage warehouse size, auto-suspend, query
optimization, concurrency, workload isolation, and resource monitors.

## 61.55 Shared Data Freshness

Sharing removes separate export/import synchronization delay, but
business freshness still depends on when the provider updates the
underlying data.

## 61.56 Data Sharing Is Not Replication

Sharing provides access to provider data. Replication creates supported
secondary copies. They solve different problems.

## 61.57 Data Sharing Is Not Backup

A consumer's shared access is not automatically a provider backup
strategy.

## 61.58 Data Sharing Is Not DR

Secure Data Sharing alone does not provide region/account/cross-cloud
failover or application continuity.

## 61.59 Sharing and Data Ownership

The provider remains responsible for source data and the sharing
contract. Consumers depend on provider-controlled data and lifecycle.

## 61.60 Consumer Dependency Risk

If a production application depends on shared data, document SLO/SLA
expectations, change process, support contacts, incident escalation, and
deprecation policy.

## 61.61 Provider Incident Impact

Bad ETL, DELETE, schema changes, view failures, policy errors, or
revocation can affect consumers. Include sharing in incident response.

## 61.62 Consumer Incident Investigation

Investigate provider source data, secure view, share grants, consumer
authorization, object changes, policies, upstream pipeline, and consumer
query.

## 61.63 Troubleshooting — missing inbound share

Check CURRENT_REGION() on both sides. Confirm the provider’s target list and the consumer’s organization and account. Verify IMPORT SHARE on the inspecting role and use the inbound name shown by SHOW SHARES. If the database already exists, identify its owner before attempting a new import.

## 61.64 Troubleshooting — analyst cannot query the view

First test warehouse availability and active role. Check the imported database origin, IMPORTED PRIVILEGES or imported database roles, then provider-side USAGE, SELECT and any cross-database dependencies. If an administrator succeeds but the analyst fails, inspect local delegation before widening provider access.

## 61.65 Troubleshooting — Data Missing

Determine whether data is missing from provider base table, secure view,
share, or consumer query result. Test each layer.

## 61.66 Troubleshooting — Unexpected Columns

Check base-table changes, `SELECT *`, view-definition changes, and
whether the wrong shared object is being queried.

## 61.67 Troubleshooting — Access Suddenly Lost

Investigate consumer removal, share drop, privilege revocation, source
changes, secure-view replacement, policy changes, and account-identifier
changes.

## 61.68 Troubleshooting — Query Slow

Check consumer warehouse sizing/queueing, query design, scan size,
pruning, concurrency, provider data model, and data growth before
blaming the share.

## 61.69 Sharing audit

Capture provider configuration with the following commands.

```sql
SHOW SHARES LIKE 'CH61_SUMMARY';
SHOW GRANTS TO SHARE CH61_SUMMARY;
SHOW GRANTS OF SHARE CH61_SUMMARY;
```

On the consumer side, review direct grants to the analyst and the users or roles receiving that role.

```sql
SHOW GRANTS TO ROLE CH61_ANALYST;
SHOW GRANTS OF ROLE CH61_ANALYST;
```

Review inherited roles separately. Configuration shows who can access the contract. For evidence of actual use, request authorized consumer query records. Keep identifiers, approvals, test outcomes and UTC timestamps in the restricted audit record.

## 61.70 Monthly Share Review

Review owner, business purpose, consumer, required objects/columns,
sensitive data, policies, contract, deprecated objects, and expiration.

## 61.71 Security Review

Review PII, PHI, PCI, secrets, internal identifiers, restricted
attributes, masking, row filtering, consumer environment, and regulatory
restrictions.

## 61.72 Share deployment runbook

1. Verify purpose, owners, data classification, recipients, regions and expiration.
2. Confirm that an available operator can revoke access. Record the exact target and escalation contact.
3. Build a versioned secure view and test allowed data, excluded data and sensitive columns.
4. Create an empty share and grant only the approved contract.
5. Review object privileges and existing recipients **before adding an account**. Stop on unexpected access.
6. Add the approved account and verify the resulting recipient list.
7. Import the share in the consumer account and grant the intended local role access and compute.
8. Verify the positive and negative tests in §§61.75–79. Remove the recipient immediately if an exposure is found.
9. Record the evidence, monitor the contract and schedule recertification.

## 61.73 Share Removal Runbook

Confirm approval, consumers, dependencies, communication, removal time,
and current configuration. Then remove the consumer, revoke objects, or
drop the share. Validate access removal and update
inventory/documentation/change records.

## 61.74 Emergency share revocation

Identify the exposure and use the narrowest action that fully contains it. Remove a mistaken recipient under §61.41. If the contract itself leaks data, withdraw the affected object for every impacted consumer and check alternate grants. Preserve timestamps and grants without delaying containment. Verify denial, involve the incident and security leads, and investigate exports or copies. Require renewed authorization before restoring access.

## 61.75 Provider acceptance test

Use the same unmodified fixture as §61.7. Independently calculate expected totals from the private table. Confirm that Partner B has exactly one ACTIVE subscription.

```sql
SELECT partner_code, status, COUNT(*) AS subscription_count
FROM CH61_LAB.CH61_PRIVATE.SUBSCRIPTIONS
GROUP BY partner_code, status
ORDER BY partner_code, status;
```

Compare the published output to the A rows only. Recheck §61.12 and run SHOW GRANTS OF SHARE CH61_SUMMARY after import. The consuming account should now be listed.

## 61.76 Consumer acceptance test

Use the analyst session from §61.15. Verify the two-column projection and data types. Confirm the total is three subscriptions across two statuses.

```sql
DESCRIBE VIEW CH61_INBOUND.CH61_API.SUBSCRIPTION_COUNTS_V1;

SELECT COUNT(*) AS status_groups, SUM(subscription_count) AS subscriptions
FROM CH61_INBOUND.CH61_API.SUBSCRIPTION_COUNTS_V1;
```

Repeat the grouped result check in §61.15. Totals alone can conceal a change in which rows were included.

## 61.77 Negative test — private table

In the same working consumer session, run this expected-failure test separately.

```sql
SELECT COUNT(*) FROM CH61_INBOUND.CH61_PRIVATE.SUBSCRIPTIONS;
```

The private table must be inaccessible. A successful query, even one returning zero, fails the test. Record the error category and confirm the approved view still works.

## 61.78 Negative test — private column

Run this separate expected-failure test as the analyst.

```sql
SELECT internal_note
FROM CH61_INBOUND.CH61_API.SUBSCRIPTION_COUNTS_V1;
```

Expect an invalid column identifier because INTERNAL_NOTE is absent from the view. An unrelated session or permission error is inconclusive. If the query succeeds, contain the exposure under §61.74.

## 61.79 Record acceptance and close the lab

| Check | Expected result |
| --- | --- |
| Provider target audit | One approved account before teardown |
| Analyst output | ACTIVE = 2 and INACTIVE = 1 |
| Private source | Query denied or object unavailable |
| Internal note | Column unavailable |
| After target removal | Target absent and new query denied |

Record account identities, active role, query IDs, expected and observed results, operator and UTC time. These are expected outcomes until executed. Complete §61.41 and review cleanup in §61.43.

## 61.80 Production scenario — healthcare reporting

A partner requests patient IDs, statuses and states for a utilization dashboard. Ask whether grouped counts meet the reporting need. If so, restrict the input to the authorized population, review small groups for disclosure risk and provide only approved aggregates.

If individual follow-up requires a stable key, document why, assess linkage risk and review an approved partner-specific identifier with the data owner and privacy team. Test the actual partner boundary with synthetic records before releasing any sensitive data. A secure view alone cannot establish de-identification.

## 61.81 Production Change Scenario

Adding a sensitive column such as `DATE_OF_BIRTH` to a consumer-facing
view is new data exposure. Review consumer need, classification,
approval, contract, masking, and compliance before deployment.

## 61.82 Sharing Maturity Model

Maturity progresses from ad-hoc sharing → controlled ownership →
governed schemas/views/classification/approval → versioned data products
with monitoring/SLOs → enterprise automation, policy enforcement,
contract validation, usage monitoring, lifecycle automation,
recertification, and incident integration.

## 61.83 Common Secure Data Sharing Mistakes

Avoid unnecessary raw-table sharing, `SELECT *`, sensitive overexposure,
giant universal shares, undocumented consumers/owners, ignored consumer
dependencies, unannounced schema changes, assuming sharing masks data,
treating sharing as backup/DR, leaving former consumers authorized,
leaving deprecated objects exposed, ignoring secure-view dependencies,
skipping validation, and failing periodic review.

## 61.84 Production Standards

Every production share should have an owner, documented business
purpose, explicitly approved consumer, data classification, minimum
necessary rows/columns, curated secure views where appropriate, explicit
columns, sensitive-data review, least privilege, validated account
identifiers, documented configuration, versioned contracts where
appropriate, controlled breaking changes, documented dependencies,
periodic review, prompt removal of former consumers/deprecated objects,
emergency revocation, and separate backup/DR strategy.

## 61.85 SRE/DBRE Secure Sharing Checklist

Validate business purpose, provider owner, consumer identity/account,
data/security/compliance approval, classification, minimum rows/columns,
sensitive controls, sharing schema, secure views, explicit columns,
share/database/schema/object grants, consumer authorization, grant
review, imported database, consumer query, business data, contract,
monitoring, review date, and revocation process.

## 61.86 Operational quick reference

Review the contract and recipient list before authorization. After importing, test the least-privileged role and both denial cases. To offboard, remove the correct target, verify the provider list and require a fresh consumer query to fail. Track downstream copies separately.

## 61.87 Key Takeaways

1.  Secure Data Sharing provides controlled access without traditional
    export/import copying.
2.  The provider owns and manages source data.
3.  Full consumer accounts typically pay for their query compute.
4.  Apply least privilege.
5.  Grant only required objects.
6.  Schema usage does not automatically expose every table.
7.  Secure views provide useful consumer-facing interfaces.
8.  Dedicated sharing schemas improve governance.
9.  Avoid `SELECT *`.
10. Explicit columns reduce accidental exposure.
11. Classify production data before sharing.
12. Apply PII/PHI governance.
13. Sharing does not automatically mask data.
14. Test policy behavior for actual consumers.
15. Different consumers may require separate shares.
16. Every share needs ownership and purpose.
17. Review consumer access periodically.
18. Remove old consumers.
19. Manage shared-object changes carefully.
20. Treat consumer interfaces as data contracts.
21. Version breaking changes where appropriate.
22. Consumer compute still incurs cost.
23. Sharing is not replication.
24. Sharing is not backup.
25. Sharing is not DR.
26. Document production consumer dependencies.
27. Provider incidents can affect consumers.
28. Include sharing in incident response.
29. Maintain emergency revocation procedures.
30. Govern sharing throughout its lifecycle.

## 61.88 Chapter completion checklist

- [ ] Explain same-region direct sharing, compute billing and downstream copy risk.
- [ ] Distinguish the privileges for creating a share, managing recipients and importing a database.
- [ ] Publish only the intended secure view and verify both grant directions.
- [ ] Verify consumer role access, excluded rows, private table denial and private column exclusion.
- [ ] Distinguish removal of one recipient from revoking a view or retiring the entire share.
- [ ] Capture independent evidence of revocation and assign cleanup.

### Snowflake documentation

- [SHOW SHARES](https://docs.snowflake.com/en/sql-reference/sql/show-shares)
- [Account Usage share inventory](https://docs.snowflake.com/en/sql-reference/account-usage/shares)
- [Secure Data Sharing overview](https://docs.snowflake.com/en/user-guide/data-sharing-intro)
- [Provider configuration](https://docs.snowflake.com/en/user-guide/data-sharing-provider)
- [Consume imported data](https://docs.snowflake.com/en/user-guide/data-share-consumers)
- [ALTER SHARE](https://docs.snowflake.com/en/sql-reference/sql/alter-share)
- [CREATE DATABASE](https://docs.snowflake.com/en/sql-reference/sql/create-database)
- [Sharing across multiple databases](https://docs.snowflake.com/en/user-guide/data-sharing-multiple-db)
- [Secure objects and access control](https://docs.snowflake.com/en/user-guide/data-sharing-secure-views)
- [SHOW GRANTS](https://docs.snowflake.com/en/sql-reference/sql/show-grants)
- [CREATE SHARE](https://docs.snowflake.com/en/sql-reference/sql/create-share)
- [DROP SHARE](https://docs.snowflake.com/en/sql-reference/sql/drop-share)
- [CURRENT_ACCOUNT](https://docs.snowflake.com/en/sql-reference/functions/current_account)
- [Row access policies](https://docs.snowflake.com/en/user-guide/security-row-intro)
- [Delegating share administration](https://docs.snowflake.com/en/user-guide/security-access-privileges-shares)

Next chapter — [Snowflake Provider & Consumer Configuration](62-snowflake-provider-consumer-configuration.md)
