# 05 — Snowflake Editions, Regions & Cloud Platforms

**Status:** Canonical  
**Part:** 1 — Foundations & Architecture  
**Goal:** Understand Snowflake editions, cloud platforms, regions, account placement, feature availability, data residency, and production design considerations.

Snowflake supports accounts on AWS, Microsoft Azure, and Google Cloud. An account is deployed into a specific cloud platform and region.

## Learning objectives and prerequisites

After completing this chapter, you should be able to distinguish **organization, account, cloud provider, region, and edition**; explain why account placement affects residency, latency, and recovery; identify an account's location with SQL; and evaluate edition-dependent features without assuming that a higher edition automatically satisfies compliance.

**Prerequisites:** Chapters 01–04 and access to a Snowflake account. The core exercises are **read-only**. Optional organization-wide inventory requires authorized `SNOWFLAKE.ORGANIZATION_USAGE` access and may be delayed. Do not create accounts, replicate regulated data, or change editions as part of this tutorial.

**Implementation path:** Verify account identity → inspect edition through an authorized source → document placement and dependencies → compare feature and residency requirements → obtain architecture/security approval before any deployment.

## 1. Snowflake Deployment Model

```text
                     Snowflake
                         |
        +----------------+----------------+
        |                |                |
        v                v                v
       AWS             Azure         Google Cloud
        |                |                |
     Regions          Regions           Regions
        |                |                |
     Account          Account           Account
```

The storage, compute, and cloud-services architecture discussed earlier operates within the selected account deployment.

## 2. One Account Has One Region

A Snowflake account is hosted in a single region. **Why this matters:** compute and stored data for that account are region-bound; moving data or providing recovery in another region requires an explicitly designed second account and supported mechanisms. Multi-region architectures use multiple accounts plus the appropriate replication, sharing, failover, or application patterns.

```text
Organization
|
+-- Account: PROD_US
|      +-- AWS us-east-1
|
+-- Account: DR_US
|      +-- AWS us-west-2
|
+-- Account: PROD_EU
       +-- Azure westeurope
```

Snowflake organizations can contain accounts in different regions and, where supported, different cloud platforms.

## 3. Supported Cloud Platforms

Primary platforms:

```text
AWS
Azure
Google Cloud
```

An organization does not need every account to use the same cloud provider.

Example:

```text
Organization
|
+-- PROD_AWS
|      +-- AWS
|
+-- ANALYTICS_AZURE
|      +-- Azure
|
+-- DATA_GCP
       +-- Google Cloud
```

This flexibility can be useful for acquisitions, regulatory requirements, cross-cloud data products, DR, or organizations already operating across multiple clouds.

## 4. Choosing a Cloud Platform

If an application stack already runs primarily in AWS:

```text
Application
    |
   AWS
    |
    +-- S3
    +-- EKS
    +-- MSK
    +-- Lambda
    |
    +-- Snowflake on AWS
```

co-location may simplify network and data-movement architecture.

Likewise:

```text
Azure application stack
        |
        +--> Snowflake on Azure
```

or:

```text
GCP application stack
        |
        +--> Snowflake on Google Cloud
```

Cloud choice should be an architecture decision, not simply a default.

## 5. Region Selection

Region selection affects:

```text
Region Selection
      |
      +-- Data residency
      +-- Compliance
      +-- Network proximity
      +-- Integration architecture
      +-- DR strategy
      +-- Replication
      +-- Data transfer
      +-- Feature availability
```

The exact region list differs by cloud platform and changes over time. Always verify the current Snowflake supported-region matrix during design.

## 6. Snowflake Editions

Snowflake documents editions including:

```text
Standard
   |
   v
Enterprise
   |
   v
Business Critical
   |
   v
Virtual Private Snowflake
```

Higher editions build on lower-edition capabilities and add enterprise, security, data-protection, or isolation features. **Selection is a requirements and cost decision:** compare needed features against the official edition matrix and pricing for the target region; do not infer entitlement from the edition name alone.

## 7. Standard Edition

Standard provides Snowflake's core platform capabilities. Depending on current product availability, these include broad areas such as:

```text
Virtual warehouses
SQL
Data loading
Snowpipe / streaming capabilities
Streams and tasks
Time Travel within applicable limits
Secure Data Sharing
Resource monitors
Connectors and APIs
Snowpark capabilities
```

Do not interpret "Standard" as meaning Snowflake lacks its fundamental data-engineering features. Always check current feature/edition documentation for a specific capability.

## 8. Enterprise Edition

Enterprise includes Standard capabilities and adds features intended for larger or more demanding enterprise workloads.

A key example from Tutorial 04 is:

```text
Multi-cluster warehouses
```

Multi-cluster warehouses require Enterprise Edition or higher under current Snowflake edition documentation.

Enterprise-level features also become relevant in governance and longer-retention scenarios. Later chapters call out edition requirements where they materially affect implementation.

## 9. Business Critical Edition

Business Critical builds on Enterprise and adds stronger security and data-protection capabilities for sensitive and regulated workloads.

This edition is particularly relevant when requirements involve:

```text
Sensitive regulated data
Enhanced security controls
Business continuity
Account-level replication/failover capabilities
Failback requirements
```

For healthcare or other regulated data, do not infer compliance solely from choosing an edition. **Snowflake documents Business Critical or higher for PHI support and requires a signed Business Associate Agreement (BAA) before PHI is stored.** Contractual, configuration, organizational, and regulatory requirements must also be satisfied. For example, organizations handling applicable PHI should verify current Snowflake healthcare/compliance requirements and contractual prerequisites before storing that data.

## 10. Virtual Private Snowflake

Virtual Private Snowflake (VPS) provides Snowflake's highest isolation model.

Conceptually:

```text
Standard Snowflake service model
Customer A
Customer B
Customer C
     |
Snowflake-managed service infrastructure


VPS
Customer organization
        |
        v
Separate isolated
Snowflake environment
```

VPS is intended for organizations with especially strict isolation requirements. Verify current availability and contractual requirements directly with Snowflake.

## 11. Edition Selection Is Requirements-Driven

Do not use:

```text
Higher edition = automatically better architecture
```

Instead:

```text
Business requirements
        |
        +-- Security
        +-- Compliance
        +-- HA / DR
        +-- Concurrency
        +-- Governance
        +-- Time Travel requirements
        +-- Isolation
        |
        v
Required Features
        |
        v
Snowflake Edition
```

This connects cost to actual requirements.

## 12. Check the Current Edition

With appropriate organization-level access, edition information can be obtained from organization usage. Match the **account name and organization name** together: `CURRENT_ACCOUNT()` can represent an account locator, whereas `ACCOUNT_NAME` in organization usage is the account's name. Avoid comparing those different identifiers.

Example:

```sql
SELECT EDITION
FROM SNOWFLAKE.ORGANIZATION_USAGE.ACCOUNTS
WHERE ACCOUNT_NAME = CURRENT_ACCOUNT_NAME()
  AND ORGANIZATION_NAME = CURRENT_ORGANIZATION_NAME();
```

For broader inventory:

```sql
SELECT
    ACCOUNT_NAME,
    REGION,
    EDITION
FROM SNOWFLAKE.ORGANIZATION_USAGE.ACCOUNTS;
```

Access requires appropriate organization-level privileges. `SNOWFLAKE.ORGANIZATION_USAGE.ACCOUNTS` can lag by up to **24 hours**, so do not rely on it for immediate verification after an edition or account change. If you lack organization-level access, ask an authorized account/organization administrator to verify the edition in Snowsight or the organization account.

## 13. Account Identity

Useful context functions:

```sql
SELECT
    CURRENT_ORGANIZATION_NAME(),
    CURRENT_ACCOUNT_NAME(),
    CURRENT_REGION();
```

During operational work, always be able to answer:

```text
Which organization?
Which account?
Which region?
```

## 14. Environment Separation

A production organization may use separate accounts:

```text
Organization
|
+-- DEV
+-- TEST
+-- STAGING
+-- PROD
```

Separate accounts can provide stronger administrative, security, billing, and failure-domain boundaries than putting every lifecycle environment into one account. The right model depends on organizational requirements.

## 15. Multi-Region Architecture

Example:

```text
             Primary
         AWS us-east-1
               |
          Replication
               |
               v
               DR
         AWS us-west-2
```

Where supported, organizations can also design cross-cloud replication/failover patterns.

```text
AWS
 |
 | supported replication/failover design
 v
Azure
```

Feature and edition requirements vary by replication scope. Verify the exact current Snowflake requirements before implementing DR.

## 16. Replication Is Not Automatically DR

```text
Replication != complete DR strategy
```

A production DR design also requires:

```text
RPO
RTO
Failover
Failback
Authentication
Network access
Integrations
Applications
DNS/endpoints
Testing
Operational ownership
```

Tutorials 66–70 will turn these into a full DR design and runbook.

## 17. Cross-Region Data Sharing

Cross-region/cross-cloud sharing may require replication or Snowflake fulfillment mechanisms depending on the sharing/listing model.

Conceptually:

```text
Provider
AWS / US
    |
    v
Snowflake
    |
Replication / Fulfillment
    |
    v
Consumer
Azure / Europe
```

Data residency and legal restrictions must be evaluated before copying or fulfilling data into another geography.

## 18. Production Region Selection

Before account creation, ask:

```text
Where are the users?

Where are the applications?

Where are source systems?

Where must data legally reside?

Where is the DR environment?

Which Snowflake features are available?

What cross-region/cloud transfer will occur?
```

Then determine:

```text
Cloud
   +
Region
   +
Edition
   =
Account Architecture
```

## 19. Common Architecture Mistake

Avoid:

```text
Cloud = whatever is easiest today
Region = default
Edition = cheapest
```

and discovering later that the platform requires:

```text
Regulatory controls
Cross-region DR
Advanced governance
Multi-cluster concurrency
Specific security controls
Data residency guarantees
```

Cloud, region, and edition should be part of initial platform design.

## 20. Troubleshooting: Know Where You Are

During an incident, establish context before making changes:

```sql
SELECT
    CURRENT_ORGANIZATION_NAME(),
    CURRENT_ACCOUNT_NAME(),
    CURRENT_REGION(),
    CURRENT_USER(),
    CURRENT_ROLE(),
    CURRENT_WAREHOUSE(),
    CURRENT_DATABASE(),
    CURRENT_SCHEMA();
```

This prevents a dangerous operational class of error:

```text
Engineer believes:
PROD / US

Actually connected to:
STAGING / US
```

or the reverse.

For DBRE/SRE work, verify context before administrative mutations.

## 21. Hands-On Lab

### What this lab proves

These read-only statements establish **which account and region you are connected to** and, when authorized, provide edition inventory. They do **not** prove that an account is compliant, that replication is configured, or that a disaster-recovery failover will work. Compare the returned values against your approved architecture inventory.

**Expected outcome:** The organization, account, and region functions return the current session's identity. The optional inventory lists only accounts visible to the authorized role; because organization usage can be delayed, verify recent changes through an administrator.


### Step 1 — Identify the account

```sql
SELECT
    CURRENT_ORGANIZATION_NAME(),
    CURRENT_ACCOUNT_NAME(),
    CURRENT_REGION();
```

### Step 2 — Identify session context

```sql
SELECT
    CURRENT_USER(),
    CURRENT_ROLE(),
    CURRENT_WAREHOUSE(),
    CURRENT_DATABASE(),
    CURRENT_SCHEMA();
```

### Step 3 — Inspect organization accounts (optional)

**Privilege prerequisite:** This query requires organization usage visibility and may not work for ordinary learner roles. If it returns an authorization error, skip it; Steps 1 and 2 remain valid. Organization usage data is not necessarily current, so confirm the edition with an authorized administrator before using edition-restricted features.

If your role has access:

```sql
SELECT
    ACCOUNT_NAME,
    REGION,
    EDITION
FROM SNOWFLAKE.ORGANIZATION_USAGE.ACCOUNTS
ORDER BY ACCOUNT_NAME;
```

### Step 4 — Document the environment

```text
Organization:
Account:
Environment:
Cloud:
Region:
Edition:

Primary workload:
DR account:
DR region:

Data classification:
Compliance requirements:
```

Reuse this inventory later for security, FinOps, replication, and DR exercises.

## Practical explanation: cloud, region, edition, and recovery

A Snowflake account is deployed in one region on one supported cloud platform. Choose its location based on residency, source-system proximity, networking, and feature availability. An organization may use another account for disaster recovery; replication does not by itself restore application connections, integrations, authentication, or downstream jobs.

**Example:** A regulated healthcare workload may require a particular geographic boundary and tested RPO/RTO. Check the required edition and contractual controls before deployment; no edition alone guarantees compliance. **Production practice:** inventory account, region, edition, DR destination, failover ownership, and tested recovery procedures.

## 22. Worked architecture and implementation example

**Scenario:** A healthcare analytics platform processes regulated data in a US production account and requires recovery in a second region. The architecture team must select a cloud/region/edition combination before provisioning.

**Step 1 — Record the current account (read-only):**

```sql
SELECT
    CURRENT_ORGANIZATION_NAME() AS ORGANIZATION_NAME,
    CURRENT_ACCOUNT_NAME() AS ACCOUNT_NAME,
    CURRENT_REGION() AS REGION_NAME,
    CURRENT_ROLE() AS ACTIVE_ROLE;
```

**Step 2 — Verify edition with authorized organization inventory:**

```sql
SELECT
    ORGANIZATION_NAME,
    ACCOUNT_NAME,
    REGION,
    EDITION
FROM SNOWFLAKE.ORGANIZATION_USAGE.ACCOUNTS
WHERE ORGANIZATION_NAME = CURRENT_ORGANIZATION_NAME()
  AND ACCOUNT_NAME = CURRENT_ACCOUNT_NAME();
```

**Expected:** One matching account record when the authorized view contains the current account and has refreshed. A missing row is **not** proof that the account does not exist; check access and view latency.

**Step 3 — Make the design decision before implementation.** Confirm data classification, permitted geographies, available regions, edition-gated features, contractual requirements, source-system location, RPO/RTO, data-transfer costs, and application endpoint behavior. For applicable PHI, verify Business Critical-or-higher eligibility and an executed BAA before storing data. <https://docs.snowflake.com/en/user-guide/intro-editions>

**Step 4 — Validate the DR plan.** Account replication is not a complete recovery design: inventory users/roles, integrations, network policies, application connectivity, secrets, endpoints, downstream jobs, and supported replication scope. Establish a tested failover/failback procedure and evidence for RPO/RTO.

### Production verification checklist

- **Residency:** Confirm the exact cloud region is supported and approved; a US region is not automatically appropriate for every regulated workload.
- **Edition:** Match each required feature to the official feature matrix and verify the current account's entitlement.
- **Security:** Confirm encryption, identity integration, network connectivity, access roles, data classification, and contractual controls.
- **Continuity:** Test recovery end-to-end, including applications and integrations, not only replicated Snowflake objects.
- **Cost:** Include edition pricing, storage, warehouse compute, and cross-region/cloud data transfer.
- **Change safety:** Account creation, edition changes, and replication setup require separate reviewed implementation plans.

### Troubleshooting

If the edition query fails, verify organization usage privileges; do not escalate to the highest role merely to run a tutorial. If it returns no rows, compare organization/account identifiers and check data freshness. If a feature is unavailable, confirm edition **and** regional support before assuming a syntax error. If data movement is blocked, investigate policy and supported replication/share scope rather than bypassing residency controls.

### Review and execution status

- **Concepts and references:** Documentation reviewed against official Snowflake editions and supported-region guidance.
- **SQL:** Static review only; live Snowflake execution remains deferred.
- **Account provisioning, replication, and DR tests:** Not performed.
- **Production readiness:** Requires account-specific compliance, entitlement, architecture, and change approval.

## 23. Production Takeaways

```text
Snowflake Organization
        |
        +-- Account
        |      |
        |      +-- Cloud Platform
        |      +-- Region
        |      +-- Edition
        |
        +-- Account
        +-- Account
```

Core rules:

- An individual Snowflake account is deployed in one region.
- Snowflake supports AWS, Azure, and Google Cloud.
- Organizations can contain accounts across supported regions/cloud platforms.
- Edition selection should follow required features, security, compliance, HA/DR, governance, and workload needs.
- Multi-cluster warehouses require an appropriate edition; verify current requirements.
- Replication and failover capabilities have scope-specific edition requirements.
- Cloud and region selection affect residency, integrations, network paths, DR, and data movement.
- Verify account/session context before production administrative changes.

## Technical references

- Snowflake editions and feature matrix (including PHI prerequisites): https://docs.snowflake.com/en/user-guide/intro-editions
- Supported cloud platforms: https://docs.snowflake.com/en/user-guide/intro-cloud-platforms
- Supported cloud regions and residency considerations: https://docs.snowflake.com/en/user-guide/intro-regions
- Organizations: https://docs.snowflake.com/en/user-guide/organizations
- Replication and failover: https://docs.snowflake.com/en/user-guide/account-replication-config
- Cross-region/platform sharing: https://docs.snowflake.com/en/user-guide/secure-data-sharing-across-regions-platforms
