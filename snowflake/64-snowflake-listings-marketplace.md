# Chapter 64 — Snowflake Listings & Snowflake Marketplace

## 64.1 Overview

A provider wants to distribute monthly customer counts without exposing customer records. This chapter covers a dataset delivered through a secure share, from its reporting contract to a private listing draft, consumer checks and retirement. Snowflake Native Apps have a separate installation workflow.

**Lab route.** Use an isolated provider database for §§64.11–23 and stop at the unpublished draft in §64.24. The consumer commands assume a separately authorized, available listing. They cannot access a draft. The healthcare example in §§64.88–93 is a separate internal exercise.

## 64.2 Why Listings Matter

Direct Secure Data Sharing works well for known consumer accounts.
Listings provide a higher-level distribution model with improved
discoverability, lifecycle management, onboarding, and data-product
governance.

## 64.3 Direct shares and listings

A same-region direct share grants specific accounts access to objects. A listing can package a share with documentation, terms, discovery options and regional fulfillment. Choose a direct share for straightforward account-to-account delivery. Choose a listing when consumers need a documented product and an acquisition workflow. See [Chapter 62](62-snowflake-provider-consumer-configuration.md) for direct grants and database roles.

## 64.4 Snowflake Marketplace

Snowflake Marketplace enables supported data products to be discovered
and accessed through Snowflake, reducing the need for custom delivery
pipelines.

## 64.5 Choose an audience

| Distribution | Audience | Decision to record |
| --- | --- | --- |
| Private listing | Named consumer accounts | Verified organization, account and region |
| Organizational listing | Internal users or accounts through organizational discovery | Internal audience and access rules |
| Snowflake Marketplace | External consumers in supported regions | Product visibility, review, terms and access model |

Audience and pricing are separate choices. A free product can still generate query, storage or fulfillment charges.

## 64.6 Private Listings

Use private listings for specifically approved customers, partners,
subsidiaries, vendors, or internal accounts.

## 64.7 Marketplace Listings

Marketplace listings support broader distribution of governed data
products such as industry, financial, geospatial, healthcare reference,
demographic, security-intelligence, or business-reference datasets.

## 64.8 Provider Responsibilities

Providers own data quality, security, classification, contracts,
documentation, freshness, schema stability, support, lifecycle, and
compliance. Treat a listing as a production data product.

## 64.9 Consumer Responsibilities

Consumers must review the product and terms, control local access,
manage compute, monitor usage, manage downstream dependencies, and
validate suitability.



## 64.10 Do Not Publish Raw Production Schemas

Do not expose raw, staging, internal, temporary, or pipeline-metadata
schemas. Build a curated data-product layer.

## 64.11 Provider — create the synthetic source

Use an approved warehouse and an existing isolated CH64_LAB database. Verify the account, role, database ownership and inherited or future grants. Reserve both schema names and the share name CH64_MONTHLY_SHARE. Stop on a collision. No customer data is needed.

```sql
SELECT CURRENT_ACCOUNT(), CURRENT_ROLE(), CURRENT_WAREHOUSE();
CREATE SCHEMA CH64_LAB.PRIVATE_DATA;
CREATE SCHEMA CH64_LAB.DATA_PRODUCTS;

CREATE TABLE CH64_LAB.PRIVATE_DATA.CUSTOMER_MONTH (
    report_month DATE, customer_id NUMBER, state VARCHAR,
    customer_segment VARCHAR, loaded_on DATE
);

INSERT INTO CH64_LAB.PRIVATE_DATA.CUSTOMER_MONTH
    (report_month, customer_id, state, customer_segment, loaded_on)
VALUES
    ('2026-01-01', 101, 'NC', 'RETAIL', '2026-02-02'),
    ('2026-01-01', 102, 'NC', 'RETAIL', '2026-02-02'),
    ('2026-01-01', 103, 'VA', 'BUSINESS', '2026-02-02'),
    ('2026-02-01', 101, 'NC', 'RETAIL', '2026-03-02'),
    ('2026-02-01', 102, 'NC', 'BUSINESS', '2026-03-02'),
    ('2026-02-01', 103, 'VA', 'BUSINESS', '2026-03-02');
```

The source contains one row per customer per reporting month. Customer 102 changes segment in February. This tests whether the view preserves monthly history.

## 64.12 Provider — build the versioned view

```sql
CREATE SECURE VIEW CH64_LAB.DATA_PRODUCTS.CUSTOMER_MARKET_SUMMARY_V1 AS
SELECT report_month, state, customer_segment,
       COUNT(DISTINCT customer_id) AS customer_count
FROM CH64_LAB.PRIVATE_DATA.CUSTOMER_MONTH
GROUP BY report_month, state, customer_segment;
```

Each row represents one month, state and segment. A customer can appear in multiple months, so adding monthly counts measures customer-months. A unique count across the entire period requires a separate source calculation. The lab uses synthetic small groups. Real releases require disclosure review.

## 64.13 Explicit Columns

Avoid `SELECT *`. Explicit columns reduce accidental exposure when
source schemas evolve.

## 64.14 Minimum Necessary Data

Expose only the data consumers actually need.

## 64.15 Sensitive Data Review

Review PII, PHI, PCI, financial information, credentials, internal
identifiers, restricted attributes, and contract-restricted data before
publication.

## 64.16 Aggregation and grouping rules

Count a customer in exactly one state and segment per month for this contract. Reject conflicting assignments before aggregation. COUNT(DISTINCT customer_id) within each group cannot prevent the same customer from appearing in two groups.

## 64.17 Data Product Contract

Document purpose, objects, columns, data types, definitions, refresh
frequency, historical coverage, limitations, support, change policy, and
deprecation policy.



## 64.18 Provider prerequisites

Identify the owner, support route, approved audience, redistribution rights and applicable terms. For the provider workflow use a role with CREATE LISTING, CREATE SHARE and authority to grant the selected object privileges. Use the same role to own the share, attach it and publish the listing. A separate listing owner must delegate MODIFY on the listing to the share owner when needed.

Confirm the applicable provider terms and profile requirements before release. Public Marketplace and paid listings require a provider profile. Verify the privileges and budget for regional fulfillment separately.

## 64.19 Verify coverage and ingestion separately

```sql
SELECT MIN(report_month) AS first_month, MAX(report_month) AS last_month,
       MAX(loaded_on) AS latest_load, COUNT(DISTINCT report_month) AS months_found
FROM CH64_LAB.PRIVATE_DATA.CUSTOMER_MONTH;
```

Expect January and February 2026, two months, with the latest load on March 2. REPORT_MONTH describes the business period. LOADED_ON records when rows arrived. Neither maximum proves all expected files arrived. Compare each period against the ingestion manifest.

## 64.20 Reconcile monthly groups and customer counts

```sql
SELECT report_month, COUNT(*) AS published_groups,
       SUM(customer_count) AS customer_months
FROM CH64_LAB.DATA_PRODUCTS.CUSTOMER_MARKET_SUMMARY_V1
GROUP BY report_month ORDER BY report_month;
```

| Month | Published groups | Customer-months |
| --- | ---: | ---: |
| January 2026 | 2 | 3 |
| February 2026 | 3 | 3 |

Expect five published rows, six customer-months and three distinct customers across the source. These measures answer different questions.

## 64.21 Reject incomplete source records

```sql
SELECT COUNT(*) AS invalid_rows
FROM CH64_LAB.PRIVATE_DATA.CUSTOMER_MONTH
WHERE report_month IS NULL OR customer_id IS NULL OR loaded_on IS NULL
   OR state IS NULL OR customer_segment IS NULL
   OR report_month <> DATE_TRUNC('MONTH', report_month);
```

Expect zero. A null customer ID would silently disappear from the distinct count.

## 64.22 Reject duplicate monthly assignments

```sql
SELECT report_month, customer_id, COUNT(*) AS assignments
FROM CH64_LAB.PRIVATE_DATA.CUSTOMER_MONTH
GROUP BY report_month, customer_id
HAVING COUNT(*) > 1;
```

Expect no rows. Investigate every duplicate, including segment conflicts. Never share this diagnostic output with consumers.

## 64.23 Verify the projection and prepare the share

Inspect the four published columns against §64.37. Stop on unexpected fields or failed quality checks.

```sql
DESCRIBE VIEW CH64_LAB.DATA_PRODUCTS.CUSTOMER_MARKET_SUMMARY_V1;
```

Create a dedicated share with no direct consumer targets. Leave the private schema and source table out of the grants.

```sql
CREATE SHARE CH64_MONTHLY_SHARE;
GRANT USAGE ON DATABASE CH64_LAB TO SHARE CH64_MONTHLY_SHARE;
GRANT USAGE ON SCHEMA CH64_LAB.DATA_PRODUCTS TO SHARE CH64_MONTHLY_SHARE;
GRANT SELECT ON VIEW CH64_LAB.DATA_PRODUCTS.CUSTOMER_MARKET_SUMMARY_V1
    TO SHARE CH64_MONTHLY_SHARE;
SHOW GRANTS TO SHARE CH64_MONTHLY_SHARE;
SHOW SHARES LIKE 'CH64_MONTHLY_SHARE';
```

Require only the expected hierarchy and view grants. Match the exact outbound name and confirm an empty target list. Directly adding an account would create an access path outside this exercise.

## 64.24 Prepare a private listing draft

1. In Snowsight open **Marketplace → Provider Studio → Create Listing → Specified Consumers**.
2. Enter a title and use **Add data product** to select the existing CH64_MONTHLY_SHARE. Confirm the secure view is the only data object.
3. Select **Free**. For a two-account rehearsal use only a verified same-region test account under **Who can access**. Stop if a different region would introduce unapproved fulfillment.
4. Add the description, applicable approved terms, support route, dictionary and sample query. Do not accept terms on behalf of someone else.
5. Leave the listing unpublished. Reopen the saved draft and verify the audience, product, regions and status. Stop before **Publish**.

For SQL-managed external listings, explicitly set both `PUBLISH = FALSE` and `REVIEW = FALSE` for a draft. The documented defaults request review and automatic publication after approval. Setting only PUBLISH to FALSE can still submit a review request.

## 64.25 Listing Name

Use consumer-friendly product names rather than internal implementation
names.

## 64.26 Listing Description

Describe contents, audience, coverage, history, refresh frequency, use
cases, and limitations.

## 64.27 Consumer Documentation

Include schema, definitions, sample queries, freshness expectations,
support, and change policy.

## 64.28 Example consumer documentation

**Monthly Customer Mix by State** covers synthetic customers in NC and VA for January and February 2026. Each monthly snapshot assigns a customer to one state and one segment. The fixture is static and has no ongoing refresh commitment. Missing groups are absent from the results. Do not sum across months to calculate unique customers. Route discrepancies to the named product owner with the month, state and segment.

## 64.29 Example consumer query

Use CH64_INBOUND only after the authorized acquisition in §64.41. To rehearse locally on the provider, substitute CH64_LAB for CH64_INBOUND.

```sql
SELECT report_month, state, customer_segment, customer_count
FROM CH64_INBOUND.DATA_PRODUCTS.CUSTOMER_MARKET_SUMMARY_V1
WHERE state = 'NC'
ORDER BY report_month, customer_segment;
```

Expect January RETAIL = 2, February BUSINESS = 1 and February RETAIL = 1.

## 64.30 Private Distribution Model

A provider publishes a private listing to specifically approved
consumers.

## 64.31 Private Listing Use Cases

Strategic customers, healthcare partners, vendors, subsidiaries, joint
ventures, and contracted analytics partners.

## 64.32 Consumer Approval

Verify identity, business relationship, contract, data-use purpose,
security/compliance approval, and expiration/review date.

## 64.33 Consumer Onboarding

Approve consumer → grant listing access → consumer obtains product →
validate access/data → production use.



## 64.34 Marketplace publication

For an approved public release, create a separate Marketplace listing in Provider Studio. Confirm the approved provider profile, eligible regions, distribution rights, support contacts and terms. Preview the dictionary and quick-start query, submit for Snowflake review and track corrections. Check whether approval triggers automatic publication before submitting. Verify the live visibility and acquisition workflow after release. Do not use the synthetic private draft for a public launch.

## 64.35 Marketplace Product Quality

Products should be accurate, documented, stable, fresh, discoverable,
supported, secure, and governed.

## 64.36 Product Metadata

Provide title, description, category, provider information, coverage,
refresh frequency, sample data, documentation, and support.

## 64.37 Data dictionary

| Column | Type | Meaning |
| --- | --- | --- |
| REPORT_MONTH | DATE | First calendar day of the reporting month |
| STATE | VARCHAR | State code assigned in the monthly snapshot |
| CUSTOMER_SEGMENT | VARCHAR | Segment assigned for that month |
| CUSTOMER_COUNT | NUMBER | Distinct customer IDs within that month, state and segment |

## 64.38 Free, trial and paid access

A public free product can provide full access without a provider fee. A limited trial can restrict time or functionality. Paid listings require commercial approval and billing setup. Paid private listings require additional eligibility and enablement. Document trial expiry and who can authorize purchases before acquisition.

## 64.39 Consumer Discovery

Review provider, dataset, description, terms, coverage, freshness,
schema, commercial terms, and support.

## 64.40 Consumer — choose one acquisition path

Use a separately authorized live dataset. Skip §§64.40–45 for a draft-only exercise. Confirm terms, region, price and the intended consumer role before accepting anything.

For Snowsight use a delegated role with CREATE DATABASE and IMPORT SHARE as documented for the UI. Find private listings in **Data sharing → External sharing → Shared with you** or public products in **Marketplace → Snowflake Marketplace**. For an approved free product, select **Get** and choose the local name CH64_INBOUND. If only **Request** appears, check fulfillment and wait for availability. If the database already exists, verify its origin and skip creation.

## 64.41 Consumer — optional SQL import

This alternative to Snowsight acquisition is for an eligible unpaid dataset available in the local region. Verify CREATE DATABASE and IMPORT LISTING for this SQL path. Use the listing’s global name, not its display title or the underlying share name. Replace both placeholders before execution.

```sql
DESCRIBE AVAILABLE LISTING <LISTING_GLOBAL_NAME>;
```

Confirm the intended provider, the listing status, IS_READY_FOR_IMPORT = TRUE, IS_IMPORTED = FALSE and an unused database name. Terms other than OFFLINE must already have been accepted in Snowsight by an authorized party.

```sql
CREATE DATABASE CH64_INBOUND FROM LISTING '<LISTING_GLOBAL_NAME>';
```

Use one acquisition path only. For either path, confirm the local database and its origin before assigning access.

```sql
SHOW DATABASES LIKE 'CH64_INBOUND';
```

## 64.42 Consumer Compute

Consumers generally use their own Snowflake compute to query listing
data.

## 64.43 Consumer — delegate data access

For this example the provider granted privileges directly to a share. Have the database owner or an authorized administrator grant the imported bundle to an existing restricted analyst role after reviewing all exposed objects.

```sql
GRANT IMPORTED PRIVILEGES ON DATABASE CH64_INBOUND TO ROLE CH64_READER;
```

Additional direct grants to the share may expand access. If the product uses database roles, inspect and delegate the intended imported role instead. Check inherited access as well.

## 64.44 Consumer — select existing compute

Use an approved warehouse with a cost owner, monitored usage and appropriate auto-suspend settings. Inspect it before granting access as a warehouse administrator.

```sql
SHOW WAREHOUSES LIKE 'CH64_WH';
GRANT USAGE ON WAREHOUSE CH64_WH TO ROLE CH64_READER;
```

Switch to a separate test user authorized for this role.

```sql
USE ROLE CH64_READER;
USE SECONDARY ROLES NONE;
USE WAREHOUSE CH64_WH;
SELECT CURRENT_ACCOUNT(), CURRENT_ROLE(), CURRENT_WAREHOUSE();
```

## 64.45 Consumer — verify access and exclusions

Run §64.29 as CH64_READER against the matching released fixture. Confirm the three NC groups, then inspect the four-column contract. Run the second test separately.

```sql
DESCRIBE VIEW CH64_INBOUND.DATA_PRODUCTS.CUSTOMER_MARKET_SUMMARY_V1;
```

```sql
SELECT customer_id FROM CH64_INBOUND.DATA_PRODUCTS.CUSTOMER_MARKET_SUMMARY_V1;
```

Expect an invalid column error. Also verify that the private source table is inaccessible. A failed warehouse or session is inconclusive. If raw data is exposed, follow §64.78.

## 64.46 Define measurable quality targets

For a live monthly product, an example objective is to deliver the previous month to each supported region by 12:00 UTC on the third business day. Define the holiday calendar, owner and escalation route. A provider load can finish on time while a remote consumer still sees an older snapshot. Test both points.

## 64.47 Verify the expected periods

The static exercise should have both reporting months. A maximum date alone can hide a missing month.

```sql
WITH expected AS (
    SELECT DATE '2026-01-01' AS report_month
    UNION ALL SELECT DATE '2026-02-01'
)
SELECT e.report_month AS missing_month
FROM expected AS e
WHERE NOT EXISTS (
    SELECT 1 FROM CH64_LAB.DATA_PRODUCTS.CUSTOMER_MARKET_SUMMARY_V1 AS v
    WHERE v.report_month = e.report_month
);
```

Expect no missing months. For a live feed use a maintained reporting calendar and compare the release timestamp with the agreed deadline.

## 64.48 Reconcile volume with the source

```sql
WITH src AS (
    SELECT report_month, COUNT(DISTINCT customer_id) AS customers
    FROM CH64_LAB.PRIVATE_DATA.CUSTOMER_MONTH GROUP BY report_month
), product AS (
    SELECT report_month, SUM(customer_count) AS customers
    FROM CH64_LAB.DATA_PRODUCTS.CUSTOMER_MARKET_SUMMARY_V1 GROUP BY report_month
)
SELECT COALESCE(s.report_month, p.report_month) AS report_month,
       s.customers AS source_count, p.customers AS published_count
FROM src AS s FULL OUTER JOIN product AS p ON s.report_month = p.report_month
WHERE s.customers IS DISTINCT FROM p.customers;
```

Expect no discrepancies after §64.22 passes. This check assumes exhaustive, mutually exclusive groups and no suppression. For a suppressed product, compare against the approved post-suppression reference instead.

## 64.49 Check geographical distribution

```sql
SELECT report_month, state, SUM(customer_count) AS customers
FROM CH64_LAB.DATA_PRODUCTS.CUSTOMER_MARKET_SUMMARY_V1
GROUP BY report_month, state ORDER BY report_month, state;
```

Each month should have NC = 2 and VA = 1. Compare the segment breakdown in §64.29 too. State totals alone cannot detect the change in customer 102’s segment.

## 64.50 Protect the last verified release

A live view reflects committed source changes. Validate candidate batches in isolation and promote only the verified snapshot behind the published interface. Retain the previous clean version for recovery. A failed check after a published source update is an incident, even if the listing metadata never changed.

## 64.51 Listings Are Data Contracts

Once consumers depend on listing schemas, schema changes become
production changes.

## 64.52 Safe Additive Change

Even additive changes require classification, documentation, impact
review, testing, and communication.

## 64.53 Breaking Change

Removing/renaming columns, changing types, grain, semantics, or filters
requires controlled migration.

## 64.54 Version the product

For a breaking change, build CUSTOMER_MARKET_SUMMARY_V2 alongside V1. Verify definitions, compatibility, privacy and grants before adding V2 to a live share. Test migration with an approved consumer. Keep V1 available through the agreed transition.

## 64.55 Deprecation Process

Announce → migration guide → parallel versions → monitor adoption →
final notice → retire old version.



## 64.56 Least Data Exposure

Expose only intended data products.

## 64.57 Data Classification

Classify each listing appropriately, such as Public, Internal,
Confidential, or Restricted.

## 64.58 PHI/PII

Evaluate legal authority, contracts, consent where applicable, minimum
necessary, de-identification, masking, aggregation, consumer controls,
and jurisdiction.

## 64.59 Data Rights

Verify redistribution rights for third-party or derived data.

## 64.60 Listing Approval Workflow

Data Owner → Security → Compliance/Legal → Product Owner → Platform/DBRE
→ Publication.

## 64.61 Change Approval

Formal change management should cover sensitive fields, contracts,
commercial terms, sources, refresh frequency, retention, and geographic
coverage.



## 64.62 Provider Monitoring

Monitor source pipelines, freshness, quality, availability, schema,
consumer-facing objects, security changes, usage, and cost.

## 64.63 Consumer Monitoring

Monitor database availability, query failures, schema changes,
freshness, warehouse cost, and downstream failures.

## 64.64 Listing Inventory

Maintain listing type, owner, data product, classification, and review
cadence.

## 64.65 Consumer Inventory

For private products track consumer, purpose, approval, contract,
status, review date, and expiration.



## 64.66 Provider Costs

Potential costs include storage, transformation compute, validation,
preparation, replication, and support.

## 64.67 Consumer Costs

Consumers generally provide query compute and should monitor warehouse
size, runtime, concurrency, query efficiency, and auto-suspend.

## 64.68 Cross-region fulfillment

Confirm eligible destinations and data residency before enabling auto-fulfillment. The provider funds replication compute, remote storage and transfer. Record the refresh schedule and compare the source release time with the first verified remote result. Verify regional readiness independently for each destination. A tighter refresh interval can raise cost without improving a delayed source load.

## 64.69 Consumer Cannot Find Listing

Check account, visibility, private authorization, listing state,
region/cloud availability, and provider publication state.

## 64.70 Consumer Cannot Access Product

Check acquisition/approval, authorization, database, consumer
role/warehouse, and provider state.

## 64.71 Object Missing

Check provider data product, listing contents, consumer database/schema,
and recent provider changes.

## 64.72 Data Missing

Trace source → transformation → consumer-facing view → listing →
consumer.

## 64.73 Data appears stale

Compare the expected reporting calendar, source manifest, approved snapshot, provider view and consumer result. If the provider is current but a remote consumer is behind, inspect fulfillment status and the last completed regional refresh before replaying ingestion.

## 64.74 Query Slow

Check consumer warehouse sizing/queueing, query design, scans, pruning,
and concurrency.

## 64.75 Schema Changed Unexpectedly

Investigate deployments, view replacements, source changes, automation,
change records, and versioning.

## 64.76 Consumer Reports Wrong Data

Validate consumer query/filters, listing object, provider view,
transformation, source data, and business definition.



## 64.77 Listing Incident Types

Missing/stale/incorrect data, unauthorized exposure, schema breaks,
unavailable listings, access failures, and performance issues.

## 64.78 Security incident

Escalate to security and the product owner immediately. Identify affected objects, recipients and regions. Use the authorized containment procedure to restrict access at the affected data boundary and engage Snowflake Support if needed. Verify existing consumers can no longer query the restricted content, including remote copies. Preserve timestamps, grants and query IDs. Investigate prior extracts. Unpublishing alone does not revoke existing Marketplace access.

## 64.79 Data Quality Incident

Identify scope → stop bad pipeline where applicable → preserve evidence
→ correct → validate → communicate → monitor → RCA.

## 64.80 Consumer Communication

Include affected listing, issue, data/time window, impact, status,
workaround, next update, and resolution.



## 64.81 Lifecycle

Idea → design → security/legal review → build → validate → publish →
operate → version → deprecate → retire.

## 64.82 Periodic Review

Review purpose, owners, classification, quality, freshness, schema
documentation, consumers/contracts, cost, and ongoing need.

## 64.83 Marketplace retirement

Unpublishing stops new discovery while existing consumers can continue to query the product. Initiate removal separately and record the effective retirement date shown in Provider Studio. Existing users retain access during the applicable retirement window, including to auto-fulfilled copies. Free and limited-trial Marketplace listings have a 30-day removal window. Paid products have separate billing and subscription obligations. Check the specific terms and effective date before committing to a cutoff.

## 64.84 Listing publication runbook

1. Verify ownership, source rights, audience, terms, approved regions and support coverage.
2. Validate the private candidate against its manifest, dictionary and disclosure rules.
3. Check the secure view, role ownership and complete share contents. Prepare the draft.
4. Review the sample query, pricing, fulfillment settings and projected costs. Rehearse with an authorized test release or provider-side fixture.
5. Obtain release approval before requesting review or publishing. Confirm any automatic publication behavior.
6. For Marketplace, complete the required Snowflake review. For a private release, verify the recipient identifiers again.
7. Confirm actual visibility and successful acquisition in the approved account. Test positive and denied queries, regional freshness and support routing.
8. Record the listing global name, version, query IDs, release time, evidence and next review date.

## 64.85 Private Consumer Onboarding Runbook

Receive request → verify identity/relationship/purpose → approve → grant
access → consumer obtains product → validate → record consumer → assign
review/expiration.

## 64.86 Listing Change Runbook

Define change → compatibility → classification → impact → contract →
test → approval → notify → deploy → validate → monitor.

## 64.87 Retirement and lab cleanup

For a live product, inventory consumers and commercial commitments, provide migration instructions, stop new onboarding and follow the applicable removal process. Preserve support during the transition. Verify actual loss of access after the effective date and reconcile remote storage and billing.

For the unpublished exercise, confirm that the draft never went live. After cleanup approval, remove the lab draft and check for remaining dependencies before retiring the dedicated share. Remove only this exercise’s view, private table and empty schemas. Preserve the existing database, roles and warehouse.

## 64.88 Healthcare market dataset

A healthcare provider is considering monthly patient counts by state and diagnosis category. First test the counting rule with fictional IDs. Keep this separate from the customer share. No healthcare table or view is attached to the listing.

## 64.89 Test distinct patients at two levels

This provider-side query uses inline synthetic observations. Patient 1 has two events in category A and also appears in category B.

```sql
WITH activity AS (
    SELECT 1 AS patient_id, 'NC' AS state, 'A' AS category, DATE '2026-01-01' AS service_month
    UNION ALL SELECT 1, 'NC', 'A', DATE '2026-01-01'
    UNION ALL SELECT 1, 'NC', 'B', DATE '2026-01-01'
    UNION ALL SELECT 2, 'NC', 'B', DATE '2026-01-01'
)
SELECT state, service_month, category, COUNT(DISTINCT patient_id) AS patients
FROM activity GROUP BY state, service_month, category
UNION ALL
SELECT state, service_month, 'ALL_CATEGORIES', COUNT(DISTINCT patient_id)
FROM activity GROUP BY state, service_month
ORDER BY state, service_month, category;
```

The combined row is calculated independently from the source. These tiny cells are for internal testing only.

## 64.90 Validate the counting rule

| Scope | Expected distinct patients |
| --- | ---: |
| A | 1 |
| B | 2 |
| All categories together | 2 |

Adding category counts produces three because one person belongs to both categories. The repeated event within A must not increase its count.

## 64.91 Quality and disclosure tests

Check identity resolution, missing patient IDs, state assignment, service time zone, category mappings and late corrections. Agree on an approved minimum cell size, suppression rules and complementary suppression with privacy reviewers. Test whether a hidden value can be reconstructed from totals, overlapping groups or successive releases.

## 64.92 Document permitted calculations

Tell consumers which measures overlap and which totals can be compared. Supply a separately reviewed monthly total only when it passes the disclosure tests. Never infer a suppressed value as zero or publish the internal test rows as sample patient data.

## 64.93 Verify the privacy boundary

Inspect all exposed objects, examples, descriptions and previews for identifiers or sensitive information. Review rare categories and small populations even when direct identifiers are absent. Hold publication until the privacy owner approves the exact release and audience.

## 64.94 Common Listing Mistakes

Avoid raw operational schemas, `SELECT *`, unnecessary sensitive data,
missing
owners/dictionaries/freshness/quality/contracts/versioning/support/inventory/retirement,
breaking changes without notice, assuming Marketplace removes compliance
duties, and ignoring cross-region or consumer-compute implications.

## 64.95 Production Standards

Every listing should have product/technical owners, verified
distribution rights, classification, minimum necessary curated data,
explicit columns, quality/freshness validation, documented
contracts/sample queries, controlled versioning, approved private
consumers, lifecycle reviews, support ownership, sensitive-data review,
cross-region evaluation, incident management, and retirement procedures.

## 64.96 SRE/DBRE Listing Checklist

Validate purpose, owners, source, rights, classification, security/legal
approval, data-product schema, secure views, explicit columns, sensitive
exclusions, quality/freshness/baselines, dictionary, contract, SLOs,
listing/audience, documentation/sample queries, consumer experience,
monitoring, support, change/versioning, consumer reviews, incident
process, and retirement.

## 64.97 Operational Quick Reference

Source → classify → verify rights → curate → secure view →
quality/freshness → listing → private/Marketplace consumer → monitor →
version/retire.

## 64.98 Key Takeaways

1.  Listings provide structured Snowflake data-product distribution.
2.  Listings build on secure sharing.
3.  Private listings support controlled distribution.
4.  Marketplace supports broader discovery/distribution.
5.  Treat listings as production data products.
6.  Do not expose raw schemas unnecessarily.
7.  Use dedicated data-product schemas.
8.  Prefer curated secure objects.
9.  Avoid `SELECT *`.
10. Expose minimum necessary data.
11. Govern sensitive data.
12. Verify distribution rights.
13. Document contracts.
14. Provide a data dictionary.
15. Document freshness.
16. Validate quality before publication.
17. Define measurable SLOs.
18. Consumers generally supply query compute.
19. Consumers should use local RBAC.
20. Schema changes can break consumers.
21. Version breaking changes.
22. Use controlled deprecation.
23. Maintain private-consumer inventories.
24. Monitor provider pipelines/listing health.
25. Monitor freshness/quality.
26. Treat incorrect data as a production incident.
27. Treat unauthorized exposure as a security incident.
28. Review cross-region/cloud architecture.
29. Manage lifecycle/retirement.
30. Marketplace operation requires product, security, operations, and
    governance ownership.

## 64.99 Chapter completion checklist

- [ ] Choose the audience, terms, fulfillment model and cost owner.
- [ ] Reconcile monthly group counts and explain why unique customers cannot be summed across months.
- [ ] Review the draft without submitting or publishing it.
- [ ] Explain regional readiness and test role access on an authorized release.
- [ ] Distinguish a planned retirement window from immediate incident containment.
- [ ] Verify that overlapping patient groups are counted and reviewed safely.

### Snowflake documentation

- [About listings](https://docs.snowflake.com/en/collaboration/collaboration-listings-about)
- [Create and publish a listing](https://docs.snowflake.com/en/collaboration/provider-listings-creating-publishing)
- [Acquire a listing](https://docs.snowflake.com/en/collaboration/consumer-listings-access)
- [Remove a listing](https://docs.snowflake.com/en/collaboration/provider-listings-removing)
- [Auto-fulfillment](https://docs.snowflake.com/en/collaboration/provider-listings-auto-fulfillment)
- [Fulfillment costs](https://docs.snowflake.com/en/collaboration/provider-understand-cost-auto-fulfillment)
- [Provider requirements](https://docs.snowflake.com/en/collaboration/provider-becoming)
- [Modify published listings](https://docs.snowflake.com/en/collaboration/provider-listings-modifying)
- [CREATE LISTING](https://docs.snowflake.com/en/sql-reference/sql/create-listing)
- [CREATE DATABASE](https://docs.snowflake.com/en/sql-reference/sql/create-database)
- [DESCRIBE AVAILABLE LISTING](https://docs.snowflake.com/en/sql-reference/sql/desc-available-listing)

Next chapter — [Snowflake Secure Cross-Account Data Sharing](65-snowflake-secure-cross-account-data-sharing.md)
