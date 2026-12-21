# Chapter 63 — Snowflake Reader Accounts

## 63.1 Overview

A reporting partner needs SQL access but has no Snowflake account. The provider can create a reader account, publish a restricted view and pay for the partner’s query compute. This chapter extends [Chapter 62](62-snowflake-provider-consumer-configuration.md) with account administration, credit controls and retirement.

**Lab route.** Use an approved nonproduction provider and a dedicated reader. Prepare the provider in §§63.12–23, switch to the reader in §§63.24–36, then run the checks in §§63.84–86 before offboarding. Use separate sessions. Run one block at a time and stop on any error, existing object name or identity mismatch. Angle brackets mark placeholders. The administrative templates can create billable resources.

## 63.2 Why Reader Accounts Exist

Standard Secure Data Sharing assumes the consumer already has a
Snowflake account. Reader Accounts provide an alternative for approved
consumers that do not.

## 63.3 What a managed reader can do

A reader is created in the same region and edition as its provider. It can consume shares only from that provider. Users can query shared data, but cannot upload data, perform INSERT, UPDATE, DELETE or MERGE, create shares or refresh dynamic tables. The provider prepares the source data and policies.

## 63.4 Standard consumer and reader responsibilities

| Decision | Standard consumer | Reader |
| --- | --- | --- |
| Account administration | Consumer | Provider |
| Query warehouse credits | Consumer | Provider |
| Source providers | Can consume from multiple providers | Creating provider only |
| Support | Consumer uses its support arrangement | Provider handles requests and escalates to Snowflake |
| Local ingestion and transformation | Available subject to grants | Uploads and data modification restricted |

## 63.5 Reader Account Architecture

Provider production data → consumer-facing secure view → secure share →
Reader Account → Reader warehouse → Reader users.

## 63.6 Primary Reader Account Use Cases

Potential uses include external partners without Snowflake, customer
reporting, vendors requiring controlled data access, temporary
consumers, client-facing analytics, and controlled data-product
delivery.

## 63.7 Reader Account Decision

If the consumer already has Snowflake, standard Secure Data Sharing is
usually cleaner. If not, evaluate whether a Reader Account is justified.

## 63.8 Provider responsibility

Assign owners for account administration, user support, authentication, cost, contract changes and removal. Read-only data access still permits users to retain query results. Agree on export controls, retention and downstream disposal before exposing any partner information.

## 63.9 Cost Responsibility

Reader warehouse compute creates provider-associated cost, making cost
controls especially important.

## 63.10 Reader Account Request Requirements

Capture consumer organization, purpose, data, expected users/query
volume/concurrency/duration, classification, business/technical/cost
owners, and required security/compliance approvals.

## 63.11 Account Naming Standard

Use meaningful names such as `PARTNER_ACME_READER`,
`CLIENT_REPORTING_READER`, or `VENDOR_CLAIMS_READER`.

## 63.12 Provider — provision or verify the reader

Use a role with global CREATE ACCOUNT. For an existing approved lab reader, skip creation and verify it in §63.15. For a new reader, confirm an unused name, the named administrator, the cost owner and a secure bootstrap process. Use Snowsight under Admin → Accounts → Reader accounts or the following SQL template once.

```sql
CREATE MANAGED ACCOUNT <READER_ACCOUNT_NAME>
    ADMIN_NAME = <BOOTSTRAP_ADMIN>,
    ADMIN_PASSWORD = '<INITIAL_PASSWORD>',
    TYPE = READER;
```

The password field illustrates required syntax. Use the approved provisioning interface for secret entry. Never save populated SQL in this tutorial, tickets, worksheets or application logs. Capture the returned account URL and confirm provisioning before proceeding.

## 63.13 Password Handling

Do not store Reader credentials in Git, tickets, Slack, or
documentation. Use the organization's approved secret-distribution
process.

## 63.14 Secure the initial administrator

Have the named administrator complete the approved authentication and MFA setup before granting partner access. Confirm a recovery path, rotate bootstrap credentials according to policy and delegate routine operations. Never distribute the administrator login to the partner.

## 63.15 Provider — record the reader identity

```sql
SHOW MANAGED ACCOUNTS;
```

Match the exact account name, locator and account URL. Record the approved reader locator for §§63.23 and 63.72. Verify it again after login. Record creation, review and expiry dates. The login URL and the SQL locator serve different purposes.

## 63.16 Provider — create a synthetic reporting contract

Use an isolated existing CH63_LAB database, an approved provider warehouse and a role with schema creation and object privileges. Check existing and future grants. Keep both new schema names unused. Only the provider runs this fixture because the reader cannot load the rows.

```sql
CREATE SCHEMA CH63_LAB.PRIVATE_DATA;
CREATE SCHEMA CH63_LAB.REPORTING;

CREATE TABLE CH63_LAB.PRIVATE_DATA.CASES (
    case_id NUMBER, partner_code VARCHAR, status VARCHAR, internal_note VARCHAR
);

INSERT INTO CH63_LAB.PRIVATE_DATA.CASES
    (case_id, partner_code, status, internal_note)
VALUES (1, 'A', 'OPEN', 'test-1'),
       (2, 'A', 'OPEN', 'test-2'),
       (3, 'A', 'CLOSED', 'test-3'),
       (4, 'B', 'OPEN', 'excluded');

CREATE SECURE VIEW CH63_LAB.REPORTING.CASE_COUNTS_V1 AS
SELECT status, COUNT(*) AS case_count
FROM CH63_LAB.PRIVATE_DATA.CASES
WHERE partner_code = 'A'
GROUP BY status;
```

The predicate limits the input to Partner A. SECURE alone does not filter records. Use a new version for a breaking contract change.

## 63.17 Provider — validate before sharing

```sql
SELECT status, case_count FROM CH63_LAB.REPORTING.CASE_COUNTS_V1
ORDER BY status;
DESCRIBE VIEW CH63_LAB.REPORTING.CASE_COUNTS_V1;
```

Expect only CLOSED = 1 and OPEN = 2. OPEN = 3 signals a partner filter failure. Require exactly STATUS and CASE_COUNT. Do not authorize the account if either check fails.

## 63.18 Provider — create a dedicated share

Use a role with CREATE SHARE. Confirm the name is unused. The share is dedicated to Partner A.

```sql
CREATE SHARE CH63_PARTNER_A;
```

## 63.19 Grant database usage

```sql
GRANT USAGE ON DATABASE CH63_LAB TO SHARE CH63_PARTNER_A;
```

## 63.20 Grant reporting schema usage

```sql
GRANT USAGE ON SCHEMA CH63_LAB.REPORTING TO SHARE CH63_PARTNER_A;
```

## 63.21 Grant access to the approved view

```sql
GRANT SELECT ON VIEW CH63_LAB.REPORTING.CASE_COUNTS_V1 TO SHARE CH63_PARTNER_A;
```

Leave the private schema and base table outside the share.

## 63.22 Provider — validate exposure

```sql
SHOW GRANTS TO SHARE CH63_PARTNER_A;
SHOW SHARES LIKE 'CH63_PARTNER_A';
```

Verify only the intended database, reporting schema and view grants. Inspect the exact OUTBOUND share because LIKE treats underscores as wildcards. Its target field should be empty.

## 63.23 Provider — authorize the reader

The operator needs share OWNERSHIP and global MANAGE SHARE TARGET. Replace the placeholder with the confirmed reader locator from §63.15. Keep sharing restrictions enabled.

```sql
ALTER SHARE CH63_PARTNER_A ADD ACCOUNTS = <READER_LOCATOR>;
SHOW SHARES LIKE 'CH63_PARTNER_A';
```

Check the outbound share’s `to` column for exactly the intended lab account. SHOW GRANTS OF SHARE lists consumers after import, so an empty result before import does not establish that access is restricted.

## 63.24 Reader — confirm the account switch

Sign in through the approved reader URL with the designated reader administrator. Use the administrative role only for setup and delegate narrowly where supported.

```sql
SELECT CURRENT_ORGANIZATION_NAME(), CURRENT_ACCOUNT_NAME(),
       CURRENT_ACCOUNT(), CURRENT_REGION(), CURRENT_USER(), CURRENT_ROLE();
```

Compare CURRENT_ACCOUNT() with the recorded reader locator. Stop if the result is the provider account or the wrong reader.

## 63.25 Reader — import the provider share

Use an administrator with IMPORT SHARE and CREATE DATABASE. Confirm the exact inbound provider and share, and check for an existing import or destination name.

```sql
SHOW SHARES;
SHOW DATABASES LIKE 'CH63_INBOUND';
```

A share can be consumed once per account. For a new import replace the entire placeholder with the full inbound name from SHOW SHARES.

```sql
CREATE DATABASE CH63_INBOUND FROM SHARE <FULL_INBOUND_SHARE_NAME>;
SHOW DATABASES LIKE 'CH63_INBOUND';
```

Check the database origin. In the separate provider session, verify consumption with SHOW GRANTS OF SHARE CH63_PARTNER_A. Return to the reader session for compute and role configuration.

## 63.26 Reader — set the credit policy first

Use the reader’s ACCOUNTADMIN role for the monitor. The following example uses an illustrative monthly quota of 10 credits. Replace it with the approved quota and agree on the impact of suspension. Verify that the intended administrators have notifications enabled and that the alert route works.

```sql
CREATE RESOURCE MONITOR CH63_MONITOR
WITH CREDIT_QUOTA = 10
     FREQUENCY = MONTHLY
     START_TIMESTAMP = IMMEDIATELY
     TRIGGERS ON 70 PERCENT DO NOTIFY
              ON 90 PERCENT DO SUSPEND
              ON 100 PERCENT DO SUSPEND_IMMEDIATE;
```

At 70% the monitor warns. At 90% it suspends assigned warehouses after running work finishes. The final action cancels ongoing queries if triggered. Enforcement can lag and usage can exceed the quota. Creating the monitor alone does not assign a warehouse.

## 63.27 Reader — create a monitored warehouse

For a new lab warehouse, attach the monitor at creation. If an approved warehouse already exists, review its monitor and settings with its owner before using it. Avoid replacing an existing budget control.

```sql
CREATE WAREHOUSE CH63_WH WITH
    WAREHOUSE_SIZE = 'XSMALL'
    INITIALLY_SUSPENDED = TRUE
    AUTO_SUSPEND = 60
    AUTO_RESUME = TRUE
    RESOURCE_MONITOR = CH63_MONITOR;
```

Start suspended so setup alone does not start the warehouse. Size from measured concurrency, queue time and query duration.

## 63.28 Reader — verify the assignment

```sql
SHOW RESOURCE MONITORS;
SHOW WAREHOUSES LIKE 'CH63_WH';
```

Check the quota, schedule, trigger actions, warehouse monitor name, initial suspension, 60-second idle setting and auto-resume. Stop before granting USAGE if the assignment or alert route is missing.

## 63.29 Understand automatic resume

An authorized query can wake the warehouse and incur provider charges. Frequent dashboard polling can keep compute active. A warehouse-level monitor covers only assigned warehouses. Restrict warehouse creation and review every additional warehouse.

## 63.30 Do Not Use Administrator for Queries

Create controlled roles for normal consumer analytics rather than using
administrative roles.

## 63.31 Reader — create the reporting role

```sql
CREATE ROLE CH63_REPORT_READER;
```

## 63.32 Reader — delegate the direct grants

```sql
GRANT IMPORTED PRIVILEGES ON DATABASE CH63_INBOUND TO ROLE CH63_REPORT_READER;
```

This grants the directly shared object bundle, including future additions to that bundle. Review the full contract before delegation. For a share using database roles, delegate its appropriate imported role as demonstrated in Chapter 62.

## 63.33 Reader — grant warehouse usage

```sql
GRANT USAGE ON WAREHOUSE CH63_WH TO ROLE CH63_REPORT_READER;
```

## 63.34 Reader — provision a named person

Use the approved identity workflow. For a new human lab user the following template stages a disabled identity. Skip creation for an existing approved test user. A default role is a session preference and does not grant privileges.

```sql
CREATE USER <NAMED_READER_USER>
    TYPE = PERSON
    DISABLED = TRUE
    DEFAULT_ROLE = CH63_REPORT_READER
    DEFAULT_WAREHOUSE = CH63_WH;
```

This statement does not configure login credentials. Complete the supported authentication and enrollment workflow before handing over access.

## 63.35 Reader — verify grants before activation

```sql
GRANT ROLE CH63_REPORT_READER TO USER <NAMED_READER_USER>;
SHOW GRANTS TO ROLE CH63_REPORT_READER;
SHOW GRANTS TO USER <NAMED_READER_USER>;
```

Review inherited and PUBLIC access. After identity verification and authentication setup, have the administrator activate only the newly staged user through the approved process. For a manually managed lab identity the activation command is below.

```sql
ALTER USER <NAMED_READER_USER> SET DISABLED = FALSE;
```

## 63.36 Reader — validate as the named user

```sql
USE ROLE CH63_REPORT_READER;
USE SECONDARY ROLES NONE;
USE WAREHOUSE CH63_WH;
SELECT CURRENT_ACCOUNT(), CURRENT_USER(), CURRENT_ROLE(), CURRENT_WAREHOUSE();
SELECT status, case_count FROM CH63_INBOUND.REPORTING.CASE_COUNTS_V1
ORDER BY status;
```

Expect CLOSED = 1 and OPEN = 2. Record the query ID and UTC time. Perform §§63.84–86 before any teardown. A successful administrative query cannot verify the partner’s effective permissions.

## 63.37 Reader Access Model

Shared data → controlled Reader role → named users → dedicated Reader
warehouse.

## 63.38 Separate Consumer Roles

Use separate roles such as `READER_CUSTOMER_ROLE`, `READER_CLAIMS_ROLE`,
and `READER_FINANCE_ROLE` when users require different datasets.



## 63.39 Reader Account Security Boundary

Treat the Reader Account as an external consumer environment even though
the provider manages it. Expose only approved information.

## 63.40 Sensitive Data

Classify PII/PHI/PCI and review minimum necessary data, sensitive-column
exclusion, masking, row filtering, security approval, and compliance
approval.

## 63.41 Authentication

Require individually attributable accounts. Verify the supported sign-in method, MFA enrollment for people, recovery contacts and network policy in the reader account itself. Test administrator recovery before enforcing restrictive policies. Do not rely on provider login settings automatically covering the reader.

## 63.42 User Lifecycle

Every user should have an owner, purpose, role, creation date, review
date, and expiration where appropriate.

## 63.43 No Shared User Accounts

Prefer individually attributable identities rather than one shared
partner login used by many people.

## 63.44 Administrative Access

Limit administrative privileges to authorized provider administrators.
Reader consumers should not need administration privileges for normal
queries.



## 63.45 Why Cost Governance Is Critical

Reader warehouse usage creates provider-associated credit consumption,
so Reader Accounts require strong cost visibility.

## 63.46 Dedicated Warehouse

Dedicated Reader warehouses improve cost attribution, workload
isolation, sizing, monitoring, suspension, and troubleshooting.

## 63.47 Avoid Oversizing

Do not start with large warehouses without evidence. Start with the
smallest size that satisfies workload requirements.

## 63.48 Inspect idle behavior

After the last test query, allow the configured idle period and the suspension check to pass. Inspect CH63_WH with SHOW WAREHOUSES from the administrative session. If it remains active, check dashboard refreshes, retries and running queries before changing the timeout.

## 63.49 Provider — report warehouse credits

Run in the provider account with authorized access to SNOWFLAKE.READER_ACCOUNT_USAGE and an approved reporting warehouse. Replace the name inside the string with the verified reader account name. This query covers the previous seven complete UTC dates.

```sql
ALTER SESSION SET TIMEZONE = 'UTC';

SELECT reader_account_name, warehouse_name, TO_DATE(start_time) AS usage_day,
       SUM(credits_used_compute) AS compute_credits,
       SUM(credits_used) AS total_metered_credits
FROM SNOWFLAKE.READER_ACCOUNT_USAGE.WAREHOUSE_METERING_HISTORY
WHERE reader_account_name = '<READER_ACCOUNT_NAME>'
  AND start_time >= DATEADD(day, -7, CURRENT_DATE())
  AND start_time < CURRENT_DATE()
GROUP BY reader_account_name, warehouse_name, TO_DATE(start_time)
ORDER BY usage_day DESC, warehouse_name;
```

The reader metering view can lag by up to 24 hours. Mark incomplete days as provisional. Total metered credits include cloud services before billing adjustments. Do not add compute credits to that total or treat it as a final invoice. Use the reader monitor for operational controls.

## 63.50 Cost Owner

Every Reader Account should have a named cost owner and review cadence.

## 63.51 Document threshold actions

For the 10-credit example, notify at 7 credits, start graceful suspension at 9 and request immediate suspension at 10. Record who investigates, which reports may stop and who can approve a quota change. Do not bypass an exhausted monitor by switching to an unmonitored warehouse.

## 63.52 Unexpected Cost Investigation

Investigate warehouse runtime, size, auto-suspend, query frequency,
dashboard refreshes, concurrency, long queries, retries, automation, and
data growth.



## 63.53 Reader Account Monitoring

Monitor account availability, authentication failures, warehouse
state/credits, query failures/latency, data freshness, and shared-data
availability.

## 63.54 Provider Monitoring

Monitor share health, secure views, source pipelines, Reader
authorization/cost, security events, and schema changes.

## 63.55 Provider — identify query trends

Use an authorized provider reporting session. Aggregate by execution status without exporting raw query text or user details.

```sql
SELECT reader_account_name, warehouse_name, execution_status,
       COUNT(*) AS statements,
       ROUND(AVG(total_elapsed_time) / 1000, 2) AS avg_elapsed_seconds
FROM SNOWFLAKE.READER_ACCOUNT_USAGE.QUERY_HISTORY
WHERE reader_account_name = '<READER_ACCOUNT_NAME>'
  AND start_time >= DATEADD(hour, -24, CURRENT_TIMESTAMP())
  AND warehouse_name = 'CH63_WH'
GROUP BY reader_account_name, warehouse_name, execution_status
ORDER BY statements DESC;
```

These are historical aggregates. Check live reader activity for an active incident. Repeated failures with rising query counts can indicate a client retry loop. Compare the timing with §63.49 after metering catches up.

## 63.56 Data Freshness Monitoring

Reader freshness depends on provider source ingestion and
transformation. A Reader Account cannot make stale provider data fresh.



## 63.57 Reader Cannot Log In

Check account identifier, user existence/status, authentication,
credentials, network/security policy, and role configuration.

## 63.58 Reader Cannot See Data

Check provider share, Reader authorization, shared database, imported
privileges, Reader role, secure view, and provider source object.

## 63.59 Reader has no warehouse selected

```sql
SHOW WAREHOUSES LIKE 'CH63_WH';
USE WAREHOUSE CH63_WH;
```

Verify the user is in the reader account, the role has USAGE and the monitor permits execution. A credit suspension requires cost-owner review.

## 63.60 Warehouse permission error

```sql
SHOW GRANTS ON WAREHOUSE CH63_WH;
```

As the reader administrator, confirm USAGE for CH63_REPORT_READER. Investigate role membership before granting additional privileges.

## 63.61 Shared Database Permission Error

Check the Reader role's shared/imported database privileges. Do not
solve ordinary access issues by granting administration roles.

## 63.62 Missing Data

Trace source table → secure view → share → Reader Account and identify
the first layer where data differs.

## 63.63 Slow Query

Check warehouse size/queueing, query profile, scan volume, pruning,
concurrency, data growth, and query design before scaling.

## 63.64 High Reader Cost

Check runtime, auto-suspend, warehouse size, query frequency,
dashboards, concurrency, long queries, and automated consumers.

## 63.65 Provider Revoked Access

Investigate consumer removal, object revocation, share drop,
secure-view/source changes, and security incidents.

## 63.66 Secure View Failure

Provider schema changes can break consumer contracts. Treat this as a
production incident when Reader consumers depend on the data.



## 63.67 Reader Account Inventory

Maintain account name/identifier, consumer, purpose, owners, users,
roles, warehouses, shares, classification, creation/review/expiration
dates.

## 63.68 Monthly Review

Review consumer/business purpose, users/roles, required data, sensitive
controls, warehouse sizing, cost, share requirement, and expiration.

## 63.69 Offboard one user

Disable the named identity in the reader account, verify active sessions and jobs have ended, remove obsolete role assignments and record the outcome. Confirm other approved users remain unaffected. Retain provider administrative recovery access.

## 63.70 Choose an offboarding sequence

For planned lab withdrawal, preserve the successful baseline, stop partner jobs, perform §63.72 while an authorized test session still works, then disable partner identities and suspend compute under §63.71. For an active exposure, contain access immediately. Do not delay containment to keep a test session open.

## 63.71 Reader — prevent automatic restart

After planned denial testing, confirm no legitimate work remains. As the reader administrator disable auto-resume on the dedicated warehouse and inspect its state.

```sql
ALTER WAREHOUSE CH63_WH SET AUTO_RESUME = FALSE;
SHOW WAREHOUSES LIKE 'CH63_WH';
```

Only if still running, suspend it and confirm the final state. Check all other reader warehouses and active workloads separately.

```sql
ALTER WAREHOUSE CH63_WH SUSPEND;
SHOW WAREHOUSES LIKE 'CH63_WH';
```

## 63.72 Provider — withdraw the reader target

Use the approved locator and verify the intended share and reader before this access-changing operation. In the provider account run the following.

```sql
ALTER SHARE CH63_PARTNER_A REMOVE ACCOUNTS = <READER_LOCATOR>;
SHOW SHARES LIKE 'CH63_PARTNER_A';
```

Confirm the dedicated outbound share has no remaining target. From the working reader test session submit a new query.

```sql
SELECT SUM(case_count) AS cases_visible
FROM CH63_INBOUND.REPORTING.CASE_COUNTS_V1;
```

Require access denial or an unavailable object. A disabled login, unavailable warehouse or exhausted monitor is inconclusive. Investigate alternate grants if the query succeeds. Check other shares separately and address any previously retained copies under the data-use agreement.

## 63.73 Preserve Audit Evidence

Retain required account ownership, users, role grants, share
configuration, usage, cost, security/access reviews, and change records.



## 63.74 Reader provisioning runbook

1. Confirm the partner cannot use a standard consumer account and document the business purpose.
2. Approve data scope, administrator, support contact, credit quota, expiry and retirement owner.
3. Provision or verify the reader and secure its administrator.
4. Prepare and validate the filtered provider view. Audit grants before adding the reader.
5. Import the share in the reader, attach the monitor to suspended compute and verify notifications.
6. Delegate data and warehouse access to the named user through a restricted role.
7. Test permitted and denied queries and confirm idle suspension.
8. Record evidence, review dates and any delayed metering checks.

## 63.75 Reader User Provisioning Runbook

Receive approved request → confirm identity → determine data/role →
create named user → configure authentication → grant approved role →
configure default warehouse → test login/query → record owner/review
date.

## 63.76 Reader User Removal Runbook

Confirm request → disable user → verify access removed → review grants →
preserve evidence → update inventory.

## 63.77 Reader retirement and cleanup

Retain account metadata, grants, incident evidence, metering records and approval outside the account before permanent retirement. Coordinate §63.70, check all shared dependencies and preserve any legal holds. For a reusable reader, remove only lab-owned imports, identities, grants, roles, compute and monitors after dependency review. Retire the unused provider share, view, fixture and empty lab schemas separately. Preserve the existing provider database.

**Permanent retirement is irreversible.** In the provider account, DROP MANAGED ACCOUNT removes the reader and its objects and immediately restricts access. Only an authorized operator with CREATE ACCOUNT should perform this separately approved action against the confirmed managed account name. It is excluded from routine lab cleanup. Reconcile delayed credits, inventory and ownership records afterward.

## 63.78 Healthcare reporting scenario

A healthcare partner requests counts by patient status and state. Before publishing, determine the approved population, whether one patient can appear in multiple states and whether the intended unit is a patient, encounter or case. The synthetic lab counts cases. It does not establish a patient-counting rule.

## 63.79 Provider contract review

Agree on a reference date, an authoritative patient key and a deterministic rule for current status and state. Apply the partner filter before aggregation. Resolve duplicates and test members who changed status or moved. Reconcile distinct patients to the approved source population.

## 63.80 Control disclosure

Have privacy reviewers assess small groups and whether repeated reports reveal suppressed values by subtraction. Apply the approved suppression and aggregation rules in the provider contract. Share only the reviewed output. A secure aggregate view alone does not establish de-identification.

## 63.81 Forecast reader workload

Estimate dashboard refresh frequency, peak concurrency and idle gaps. A dashboard refreshing every 30 seconds can keep a warehouse with a 60-second idle timeout running continuously. Validate refresh needs with the owner and measure the resulting credits.

## 63.82 Reader role boundary

Map the approved report to a dedicated role. If two audiences need different data, separate their contracts or delegate different shared database roles. Two roles holding the same imported privilege bundle do not isolate individual views.

## 63.83 Named access and evidence

Record the approved user, reporting role, warehouse, access expiration and support owner. Conduct the following tests on the synthetic fixture before considering partner release.

## 63.84 Reader acceptance test

As the test user in §63.36, check the exact grouped output as well as the total.

```sql
SELECT COUNT(*) AS status_groups, SUM(case_count) AS total_cases
FROM CH63_INBOUND.REPORTING.CASE_COUNTS_V1;
```

Expect two groups and three cases. Compare both statuses with §63.17. Aggregate totals alone could hide an incorrect status assignment.

## 63.85 Cost acceptance test

Record the monitor assignment, threshold owners, notification configuration and warehouse state. After the final query, verify idle suspension using §63.48. Check provider usage when the reporting window is complete. Do not spend credits deliberately to force a threshold breach.

## 63.86 Reader denial tests

Run each statement separately as the same named reader after a successful summary query.

```sql
SELECT COUNT(*) FROM CH63_INBOUND.PRIVATE_DATA.CASES;
```

Expect object resolution or authorization failure. A count of zero still means the query succeeded.

```sql
SELECT internal_note FROM CH63_INBOUND.REPORTING.CASE_COUNTS_V1;
```

Expect an invalid column error. Confirm the summary still works and record both error categories. Stop release if either restricted query succeeds. For a planned lab teardown, follow §63.70.

## 63.87 Reader Account vs. Standard Sharing

Use standard sharing when the consumer already has Snowflake and should
manage/pay for its own compute. Consider a Reader Account when the
consumer lacks Snowflake and the provider accepts management and cost
responsibility.

## 63.88 Reader Account vs. File Export

Reader Accounts can avoid recurring file exports/transfers and provide
governed SQL access. File export may be better for offline processing,
archive requirements, non-Snowflake interfaces, or regulatory
external-copy requirements.

## 63.89 Reader Account vs. Application/API

Reader Accounts suit SQL/data access. APIs may be better when business
logic must be enforced, consumers should not issue arbitrary SQL, or
application functions are required.



## 63.90 Reader Account Governance Model

Assign business ownership for purpose/approval, technical ownership for
account/sharing/monitoring, security ownership for authentication/access
reviews, and cost ownership for warehouse/credit monitoring.

## 63.91 Reader Account Maturity Model

Maturity progresses from ad-hoc account/user/warehouse creation →
controlled ownership/roles/auto-suspend → governed
classification/views/cost/access reviews → automated
provisioning/monitoring/expiration → enterprise policy-as-code,
recertification, inventory, chargeback/showback, security monitoring,
automated offboarding, and contract governance.

## 63.92 Common Reader Account Mistakes

Avoid using Reader Accounts when standard sharing is sufficient,
raw-table sharing, unnecessary PII/PHI, `SELECT *`, shared users,
administrative consumer roles, oversized warehouses, disabled
auto-suspend, ignored cost, missing
owners/reviews/expiration/offboarding/retirement, missing
monitoring/security review/audit evidence, and missing consumer
contracts.

## 63.93 Production Standards

Reader Accounts require business justification and named
business/technical/security/cost ownership. Prefer standard sharing when
consumers already have Snowflake. Expose minimum necessary data through
curated secure views with explicit columns. Restrict administrative
roles, prefer named users, start warehouses small, enable auto-suspend,
monitor cost/usage, establish thresholds, review access, offboard
promptly, maintain lifecycle dates, document emergency revocation, and
use controlled retirement runbooks.

## 63.94 SRE/DBRE Reader Account Checklist

Validate business justification, standard-sharing evaluation, consumer
approval, classification, all owners, account creation/identifier/admin
security, sharing schema/view, sensitive-data minimization,
share/grants/authorization, warehouse sizing/auto-suspend, roles/named
users/minimum privileges/authentication, data/security/cost validation,
usage baseline, review date, offboarding, and retirement.

## 63.95 Operational Quick Reference

Business request → evaluate standard sharing → justify Reader Account →
create managed account → secure admin → create consumer contract →
create share → authorize Reader → configure warehouse → configure
roles/users → validate data/security → monitor cost/usage → periodic
review → offboard/retire.

## 63.96 Key Takeaways

1.  Reader Accounts support consumers without their own full Snowflake
    account.
2.  They are provider-created and provider-managed.
3.  Evaluate standard sharing first.
4.  Reader Accounts increase provider responsibility.
5.  Reader compute creates provider-associated cost.
6.  Cost ownership must be explicit.
7.  Business justification is required.
8.  Expose minimum necessary data.
9.  Avoid unnecessary raw production-table exposure.
10. Avoid `SELECT *`.
11. Govern sensitive data.
12. Use controlled authentication.
13. Prefer named users.
14. Do not give consumer users admin roles for normal queries.
15. Use dedicated Reader roles.
16. Use dedicated Reader warehouses where practical.
17. Start warehouses small.
18. Enable auto-suspend.
19. Monitor warehouse consumption.
20. Define cost thresholds.
21. Monitor query behavior.
22. Monitor provider data freshness.
23. Troubleshoot layer by layer.
24. Maintain inventory.
25. Review access periodically.
26. Offboard users promptly.
27. Retire unused Reader Accounts.
28. Preserve audit evidence.
29. Reader Accounts are not always the best external-sharing model.
30. Governance must cover security, cost, access, contracts, and
    lifecycle.

## 63.97 Chapter completion checklist

- [ ] Explain provider billing, support and reader restrictions.
- [ ] Distinguish provider administration from reader-side setup.
- [ ] Verify the target, import, user, role and exact published columns.
- [ ] Demonstrate partner filtering and both denied queries.
- [ ] Verify monitor assignment, idle suspension, historical usage and notification ownership.
- [ ] Document withdrawal, evidence preservation and retirement decisions.

### Snowflake documentation

- [Create and manage reader accounts](https://docs.snowflake.com/en/user-guide/data-sharing-reader-create)
- [Configure a reader account](https://docs.snowflake.com/en/user-guide/data-sharing-reader-config)
- [CREATE MANAGED ACCOUNT](https://docs.snowflake.com/en/sql-reference/sql/create-managed-account)
- [SHOW MANAGED ACCOUNTS](https://docs.snowflake.com/en/sql-reference/sql/show-managed-accounts)
- [DROP MANAGED ACCOUNT](https://docs.snowflake.com/en/sql-reference/sql/drop-managed-account)
- [CREATE RESOURCE MONITOR](https://docs.snowflake.com/en/sql-reference/sql/create-resource-monitor)
- [CREATE WAREHOUSE](https://docs.snowflake.com/en/sql-reference/sql/create-warehouse)
- [Warehouse metering history](https://docs.snowflake.com/en/sql-reference/account-usage/warehouse_metering_history)
- [Query history](https://docs.snowflake.com/en/sql-reference/account-usage/query_history)
- [Working with resource monitors](https://docs.snowflake.com/en/user-guide/resource-monitors)
- [CREATE USER](https://docs.snowflake.com/en/sql-reference/sql/create-user)
- [ALTER SHARE](https://docs.snowflake.com/en/sql-reference/sql/alter-share)
- [SHOW SHARES](https://docs.snowflake.com/en/sql-reference/sql/show-shares)

Next chapter — [Snowflake Listings & Snowflake Marketplace](64-snowflake-listings-marketplace.md)
