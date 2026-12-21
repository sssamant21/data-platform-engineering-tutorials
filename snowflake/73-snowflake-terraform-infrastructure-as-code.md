# Chapter 73 — Snowflake Terraform / Infrastructure as Code

## 73.1 Manage a development environment with Terraform

Terraform records the relationship between declared resources and Snowflake objects in state. A plan compares configuration, state and observed infrastructure. Review the proposed operations before granting permission to apply them.

The exercise models a database, schema, suspended warehouse and unassigned account role. It creates no grants, users, data or cost monitors. Use a dedicated sandbox. The default learning path ends at static validation. A connected plan needs separate authorization and an isolated backend. No apply is needed to complete the review exercise.

Provider 2.25.0 is the fixed teaching baseline. Check current support and migration guidance before adopting it. See §73.8 for the exact file list. Bash examples assume the Terraform root is the working directory.

## 73.2 Manual Administration

Direct Snowsight/SQL changes can create configuration drift,
inconsistent environments, weak review, missing documentation, difficult
rollback, and human error.

## 73.3 Terraform Administration

Terraform provides repeatability, version control, peer review,
auditability, environment consistency, automation, and drift detection.

## 73.4 Distinguish the address from the name

`snowflake_database.lab` identifies a resource in the Terraform root. `DEV_CH73_DB` identifies its Snowflake object. Renaming the Terraform label without migrating the address can produce a destroy and create proposal even if the remote name stays unchanged.

## 73.5 Terraform Lifecycle

WRITE → INIT → VALIDATE → PLAN → REVIEW → APPLY → MONITOR.

## 73.6 Required Components

Terraform, Snowflake Terraform Provider, Snowflake account, automation
identity, appropriate role, secure authentication, and Git.

## 73.7 Verify Terraform

```bash
terraform version
```

## 73.8 Assemble one Terraform root

Start with an empty directory. Copy only the indicated HCL blocks. Terraform reads the root’s configuration files together, regardless of their filenames.

| File | Sections | Purpose |
| --- | --- | --- |
| `versions.tf` | 73.9 | CLI compatibility and provider pin |
| `providers.tf` | 73.19 | JWT authentication and role |
| `main.tf` | 73.30, 32, 34, 37 | Four distinct resources |
| `variables.tf` | 73.48 | Restrict lab names |
| `locals.tf` | 73.53 | Shared prefix |
| `outputs.tf` | 73.51 | Warehouse identifier |

Use §73.100 after assembling the files. The root intentionally omits a backend declaration. Without a configured backend Terraform defaults to local state. Do not use the training root for a connected deployment until the approved backend has been configured and independently verified.

## 73.9 Declare versions in versions.tf

```hcl
terraform {
  required_version = ">= 1.5.0, < 2.0.0"

  required_providers {
    snowflake = {
      source  = "snowflakedb/snowflake"
      version = "= 2.25.0"
    }
  }
}
```

The CLI range is a compatibility constraint. Pin the exact tested CLI build in the runner separately. The optional configuration-driven import example uses Terraform 1.5 or later.

## 73.10 Why Pin Provider Versions?

Uncontrolled upgrades can introduce behavior/schema/resource changes,
deprecations, and unexpected plans. Pin an approved Terraform CLI version as well as the provider; commit the dependency lock file. Snowflake officially supports the latest provider release (starting at v2.0.0) for stable resources; preview resources are opt-in and not officially supported. Review support status before production use.

## 73.11 Initialize for validation

In a clean checkout with trusted code, initialize providers without contacting a state backend. This can download executable plugins and create a lock file. Review the source and checksums.

```bash
terraform init -backend=false -input=false
```

## 73.12 Validate configuration

Run `terraform validate` after initialization. It checks configuration against installed provider schemas. It cannot confirm credentials, account identity, permissions, quotas, resource existence or the safety of a proposed change.

## 73.13 Format consistently

Run `terraform fmt -recursive` locally and inspect the diff. In CI use `terraform fmt -check -recursive` to report formatting differences without rewriting files.

## 73.14 Do Not Hard-Code Credentials

Never embed passwords, private keys, tokens, or other secrets directly
in Terraform code.

## 73.15 Production Authentication

Use approved non-interactive authentication supported by the pinned
provider, such as key-pair, OAuth, workload identity, or secure CI/CD
secret injection. Use a dedicated Snowflake service user and configure its authentication policy and identity credentials outside the example; secret injection is a delivery mechanism, not itself an authentication method.

## 73.16 Terraform Service Identity

Use a dedicated identity such as `SVC_TERRAFORM_SNOWFLAKE`, not a
personal administrator account.

## 73.17 Terraform Role

Use a dedicated role such as `CH73_DEV_TERRAFORM_ROLE` with only the privileges required for
Terraform-owned resources.

## 73.18 Avoid ACCOUNTADMIN

Do not use `ACCOUNTADMIN` for routine Terraform automation except
narrowly controlled bootstrap work when genuinely required.

## 73.19 Configure providers.tf

```hcl
provider "snowflake" {
  authenticator = "SNOWFLAKE_JWT"
  role          = "CH73_DEV_TERRAFORM_ROLE"
}
```

The platform owner must provision this automation role and register the public key for the dedicated service user separately. The role in §73.37 is a different, initially empty application role. Review account-level CREATE DATABASE, CREATE WAREHOUSE and CREATE ROLE privileges and the rights to create schemas in the lab database. Use separate owners for privileged operations where required.

For an authorized connected job, inject `SNOWFLAKE_ORGANIZATION_NAME`, `SNOWFLAKE_ACCOUNT_NAME`, `SNOWFLAKE_USER` and `SNOWFLAKE_PRIVATE_KEY` through the protected runner. The private key requires PEM with real line breaks. Supply `SNOWFLAKE_PRIVATE_KEY_PASSPHRASE` for an encrypted key. Disable shell tracing and prevent credentials from reaching build artifacts. No key is needed for the static exercise.

## 73.20 Environment Separation

Separate Development, Staging, and Production configuration/state
boundaries.

## 73.21 What Is Terraform State?

State maps Terraform configuration to managed Snowflake objects.

## 73.22 State Is Critical

State contains infrastructure metadata and can contain sensitive values;
protect it as infrastructure data.

## 73.23 Exclude local artifacts from Git

Add these patterns to the project’s `.gitignore`. Keep saved plans under `private-plans/` and use encrypted, access-controlled storage. Git exclusions cannot protect files already tracked or copied to CI logs.

```gitignore
.terraform/
*.tfstate
*.tfstate.*
*.tfvars
*.tfvars.json
private-plans/
*.tfplan
crash*.log
*.pem
*.p8
```

Commit `.terraform.lock.hcl`. Scan staged changes for credentials, state backups and plan exports before pushing.

## 73.24 Remote State

Production should normally use an approved remote backend with
encryption, access control, versioning, locking where supported, and
recovery.

## 73.25 State Access

Restrict state access to required engineers and automation identities.

## 73.26 Prepare a connected plan

Only in an authorized job, initialize the configured backend in a fresh directory using `terraform init -input=false -lockfile=readonly`. Match the backend key, workspace, organization, account, service user and role to the approved inventory. Stop on a mismatch, a missing lock file, unexpected empty state or an existing object with a lab name. A DEV prefix cannot prevent access to a production account.

## 73.27 Save and inspect the proposed plan

Run only after §73.26. Use a fresh protected runner and a unique artifact directory. This example stops before apply.

```bash
set -euo pipefail
umask 077
mkdir private-plans
terraform plan -input=false -lock-timeout=5m -out=private-plans/review.tfplan
terraform show private-plans/review.tfplan
```

Keep terminal output restricted. A saved plan can contain cleartext secrets. Record its digest, commit, tool versions, backend, target account and approval. In a separate authorized stage, verify that evidence and use `terraform apply -input=false private-plans/review.tfplan` only for that exact artifact. A saved plan skips interactive approval. Discard stale plans and obtain fresh approval after drift or configuration changes.

## 73.28 Read the proposed actions

`+` creates, `~` updates, `-` destroys and `-/+` or `+/-` replaces. A fresh isolated lab with no matching resources should propose four creates, zero changes and zero destroys. Inspect the actual addresses and attributes, including the output. Counts alone cannot prove the target is correct.

## 73.29 Destructive Plan

Unexpected destroy or replace actions are a deployment stop condition
until investigated.

## 73.30 Declare the database in main.tf

```hcl
resource "snowflake_database" "lab" {
  name    = "${local.prefix}_DB"
  comment = "Chapter 73 development database"
}
```

## 73.31 Terraform Ownership

Avoid unmanaged manual changes to Terraform-owned attributes; otherwise
desired and actual state drift.

## 73.32 Append the schema to main.tf

```hcl
resource "snowflake_schema" "events" {
  database = snowflake_database.lab.name
  name     = "EVENTS"
}
```

## 73.33 Read the dependency graph

The schema references the database name, so Terraform can order their creation. No explicit dependency on the warehouse or application role is needed. An object reference alone grants no access.

## 73.34 Append the warehouse to main.tf

```hcl
resource "snowflake_warehouse" "app_wh" {
  name                = "${local.prefix}_WH"
  warehouse_size      = "XSMALL"
  initially_suspended = true
  auto_suspend        = 60
  auto_resume         = "false"
}
```

For provider 2.25.0, `initially_suspended` is a Boolean at creation, `auto_suspend` is a number of seconds and `auto_resume` is a string. An authorized operator must resume this lab warehouse before compute use. Inspect actual state separately after creation.

## 73.35 Warehouse Standards

IaC can enforce naming, sizing, auto-suspend/resume, scaling, cluster
settings, and resource-monitor standards where supported.

## 73.36 FinOps Benefit

Warehouse cost controls become visible and reviewable during code and
plan review.

## 73.37 Append the application role to main.tf

```hcl
resource "snowflake_account_role" "app_role" {
  name    = "${local.prefix}_APP_ROLE"
  comment = "Unassigned development role for Chapter 73"
}
```

## 73.38 RBAC as Code

Manage supported role hierarchy and warehouse/database/schema/object
privileges declaratively.

## 73.39 Check the inheritance direction

Outside the lab, granting an application role to a parent operations role gives the parent the child’s privileges. Reversing the direction could give the application administrative privileges. Review effective access, including inherited and secondary roles, before approving grants.

## 73.40 Grants Are Critical

Incorrect grants can create outages, unauthorized access, security
exposure, or failed deployments.

## 73.41 Least Privilege

Grant only required privileges such as warehouse/database/schema USAGE
and required table SELECT.

## 73.42 Avoid Conflicting Ownership

Do not let multiple modules/resources independently own the same grant
relationship without an intentional design.

## 73.43 User Management

Terraform may manage supported user/service-user resources; do not embed
secret material in identity definitions.

## 73.44 Service Identity Standard

Document owner, purpose, authentication method, role, environment, and
rotation process.

## 73.45 Personal Users

Human identity lifecycle may be better owned by enterprise SSO/identity
processes; choose ownership deliberately.

## 73.46 Cost Controls as Code

Manage resource monitors through IaC where supported so cost controls
are version-controlled, reviewed, consistent, and auditable. Resource monitors govern supported warehouse credit consumption; they do not impose a universal cap on serverless services or all Snowflake spend.

## 73.47 Assign cost-control ownership

Provider 2.25.0 documents an ACCOUNTADMIN requirement for warehouse resource monitor assignment. Route this through a separately authorized control process. Keep the routine deployment role scoped. Check the monitor assignment and notification destinations independently before production use.

## 73.48 Restrict the environment in variables.tf

```hcl
variable "environment" {
  type     = string
  default  = "DEV"
  nullable = false

  validation {
    condition     = var.environment == "DEV"
    error_message = "This training configuration only permits DEV."
  }
}
```

## 73.49 Check a rejected input

In a separately approved sandbox planning job, an override of `environment=PROD` must fail variable validation. The validation controls naming only. Independently verify the target account, credentials and state before every connected operation.

## 73.50 Sensitive Variables

`sensitive = true` controls display behavior but does not make insecure
storage safe.

## 73.51 outputs.tf

```hcl
output "warehouse_name" {
  value = snowflake_warehouse.app_wh.name
}
```

## 73.52 Sensitive Outputs

Do not output credentials or secret material.

## 73.53 Build the prefix in locals.tf

```hcl
locals {
  prefix = "${var.environment}_CH73"
}
```

## 73.54 Check the resulting names

Expect `DEV_CH73_DB`, `DEV_CH73_DB.EVENTS`, `DEV_CH73_WH` and `DEV_CH73_APP_ROLE`. Confirm that none is owned by another state or team before planning creation.

## 73.55 Naming as Code

IaC makes naming standards enforceable rather than merely documented.

## 73.56 Why Modules?

Modules provide reusable patterns for database, warehouse, RBAC, and
service-account infrastructure.

## 73.57 Warehouse Module

A reusable warehouse module may create the warehouse, resource monitor,
and required grants.

## 73.58 Module Inputs

Typical inputs: name, size, auto-suspend, role, environment, and cost
limit.

## 73.59 Avoid Over-Abstraction

Keep modules understandable; readability is more important than
eliminating every repeated line.

## 73.60 Development

Use dedicated DEV state, credentials, and resources.

## 73.61 Staging

Use dedicated STAGING state, credentials, and resources.

## 73.62 Production

Use dedicated PROD state, credentials, and resources.

## 73.63 State Isolation

Production deployment must never accidentally use development state.

## 73.64 Credential Isolation

Production credentials must not be exposed to development pipelines.

## 73.65 Production Repository

Use reusable `modules/` plus explicit `environments/dev`,
`environments/staging`, and `environments/prod` configuration.

## 73.66 Separate trusted and untrusted jobs

Run static checks on reviewed dependencies in an isolated job without production credentials. Never execute untrusted pull request code with access to protected state or deployment secrets. Plan the reviewed commit in a trusted job.

## 73.67 Pull Request Plan

Surface a sanitized plan summary for reviewer inspection, keeping the underlying sensitive artifact in restricted CI storage. Do not expose production credentials to untrusted pull requests.

## 73.68 Production Apply

Require explicit production authorization according to change-management
policy.

## 73.69 Separate Plan and Apply

PR plans are previews. Generate a fresh saved plan for the approved merged commit and target backend/account; review it, then apply that exact artifact. If the plan is stale or drift is detected, stop and re-plan with approval.

## 73.70 Reviewer Checklist

Review creates, updates, destroys, replacements, RBAC, warehouse sizing,
cost controls, and production impact.

## 73.71 Destructive Change Gate

Unexpected destruction means STOP.

## 73.72 Understand prevent_destroy

Optional policy example outside the training root. Place this nested block inside an existing resource selected for protection.

```hcl
lifecycle {
  prevent_destroy = true
}
```

A plan requiring destruction or replacement of that protected resource should fail. Confirm the policy on an isolated fixture before adoption.

## 73.73 Use Carefully

`prevent_destroy` does not replace backups, Time Travel, DR, review, or
correct permissions. It only works while the resource configuration retains that rule; removing the entire resource block can still produce a destroy plan. Enforce destructive-change review independently.

## 73.74 What Is Drift?

Drift is a difference between Terraform-managed desired state and actual
Snowflake configuration.

## 73.75 Recognize a drift proposal

If the configuration requests MEDIUM and an operator changes the warehouse to XLARGE, a normal refreshed plan can propose setting it back to MEDIUM. Verify the role can observe the field and the configuration manages it. A plan can also contain changes from the repository.

## 73.76 Handle drift exit codes in CI

Use this Bash script only after the protected initialization in §73.26. A conditional captures the detailed exit status even under strict shell settings. The script deliberately exits with 2 for differences. Configure the scheduler to route that result for review.

```bash
#!/usr/bin/env bash
set -euo pipefail
if terraform plan -input=false -lock-timeout=5m -detailed-exitcode; then
  echo "No proposed changes"
else
  code=$?
  case "$code" in
    2) echo "Differences require review" ;;
    *) echo "Plan failed, investigate before proceeding" >&2 ;;
  esac
  exit "$code"
fi
```

Terraform returns 0 for no differences, 1 for an error and 2 for proposed changes. Treat any other failure as an execution error. Never auto-apply this job’s plan.

## 73.77 Do Not Automatically Apply Every Drift

Determine whether a manual change was intentional/emergency-related and
which state should become authoritative.

## 73.78 Existing Snowflake Objects

Production often predates Terraform; do not blindly recreate existing
objects.

## 73.79 Review a warehouse import

Separate scenario for an existing unmanaged warehouse. Use a dedicated root with a matching `snowflake_warehouse.app_wh` declaration, an approved backend and no existing binding at that address. Confirm no other state owns the warehouse. Provider 2.25.0 expects double quotes around the warehouse identifier inside the import ID.

```hcl
import {
  to = snowflake_warehouse.app_wh
  id = "\"DEV_CH73_WH\""
}
```

Review an import-only plan with one import and zero creates, changes or destroys. Reconcile configuration first if the plan also changes the remote warehouse. Applying a reviewed import records the binding in state. Verify a clean follow-up plan.

## 73.80 Import Carefully

After import, inspect the plan until there are no unintended changes
before Terraform becomes authoritative.

## 73.81 Refactor a Terraform address

Separate example for a warehouse already managed at the old address. Rename the resource label to `compute`, update references including outputs and add the following block to the same root.

```hcl
moved {
  from = snowflake_warehouse.app_wh
  to   = snowflake_warehouse.compute
}
```

Keep the Snowflake name unchanged. Expect an address move with no remote replacement. Retain the move until all consumers have migrated.

## 73.82 Never Refactor Blindly

Review the plan after every state/address change.

## 73.83 Distinguish detachment from deletion

Removing a managed resource declaration normally proposes remote deletion. Removing only its state binding leaves the object in Snowflake. If the declaration remains, a later plan may propose creating it again. Coordinate configuration and state changes with the receiving owner and verify both plans.

## 73.84 Break-Glass Changes

Emergency manual changes may be appropriate during incidents.

## 73.85 Reconcile After Incident

After stabilization, either update Terraform to retain the change or use
approved Terraform reconciliation to restore desired state.

## 73.86 State Commands Are High Risk

Treat state manipulation as a production change.

## 73.87 Back Up State

Ensure backend versioning/recovery is available before high-risk state
operations.

## 73.88 State Inspection

```bash
terraform state list
```

## 73.89 Inspect Resource

```bash
terraform state show snowflake_warehouse.app_wh
```

Use a restricted terminal: state inspection can expose infrastructure details or sensitive attributes. Do not forward raw output to broadly accessible logs.

## 73.90 Terraform Secret Risk

Sensitive values can still exist in state; `sensitive` does not mean
absent from state.

## 73.91 Minimize Secret Management

Prefer authentication designs minimizing persistent secrets in Terraform
configuration/state.

## 73.92 IaC Security Layers

Protect Git, CI/CD, Terraform state, Snowflake automation identity,
provider authentication, and approvals.

## 73.93 Branch Protection

Use PRs, required reviewers, protected branches, CI checks, and
restricted direct pushes.

## 73.94 CODEOWNERS

RBAC, networking, production warehouses, and security integrations may
require specialist review.

## 73.95 Terraform Can Create Expensive Infrastructure

A syntactically valid large warehouse can still create major cost.

## 73.96 FinOps Review

Review warehouse size, cluster count, auto-suspend, resource monitors,
environment, and expected workload.

## 73.97 Cost Policy

CI policy can reject prohibited cost configurations.

## 73.98 Policy Checks

Examples: require production auto-suspend/resource monitors, prohibit
unapproved sizes/ACCOUNTADMIN automation, require tags/comments.

## 73.99 Shift Left

Detect unsafe infrastructure in the pull request rather than after
deployment.

## 73.100 Run static checks only

In a clean trusted checkout, run this Bash sequence after assembling §73.8. The first initialization can create the provider lock file. After review and commit, add `-lockfile=readonly` to CI initialization.

```bash
set -euo pipefail
terraform fmt -check -recursive
terraform init -backend=false -input=false
terraform validate
```

Expect all three commands to exit zero. Stop if checks fail. Do not add a connected plan to this job. Static validation leaves authentication, authorization and resource behavior untested.

## 73.101 Non-Production Testing

Test module and provider changes in development/staging before
production.

## 73.102 Provider Upgrade Testing

Read release notes → update version → `terraform init -upgrade` →
validate → DEV → STAGING → PROD.

## 73.103 Lock File

Commit `.terraform.lock.hcl` for the root configuration, review changes to selected provider versions and checksums, and retain it across CI runs.

## 73.104 Understand lock-file scope

The lock file records provider selections and checksums. Independently pin Terraform itself and remote module versions or immutable source revisions. Review the lock-file diff on every upgrade.

## 73.105 Authentication Failure

Check service identity, authentication method, key/token, account
identifier, role, and network.

## 73.106 Authorization Failure

Identify the failed operation and grant only the necessary privilege.

## 73.107 Provider Error

Record Terraform/provider versions, resource, error, plan, and
environment; compare with current provider docs/release notes.

## 73.108 Unexpected Destroy

STOP and check rename/state/environment/schema/import/provider-upgrade
issues.

## 73.109 Unexpected Replacement

Understand impact before replacing critical resources.

## 73.110 State Lock Failure

Confirm no active deployment and verify ownership of the specific stale lock before authorized removal. Never force-unlock another active writer's state or bypass locking to get around a slow pipeline.

## 73.111 Drift

Decide whether actual state or Terraform configuration should become
authoritative.

## 73.112 Provider Upgrade Problem

STOP → review version/migration guidance → test non-production → correct
configuration/state → re-plan.

## 73.113 Deployment runbook

1. Review the configuration, lock file, module sources and intended change. Run §73.100.
2. Validate in development and staging. Confirm backend, account and effective identity before the production plan.
3. Generate a protected plan. Check replacements, grants, cost, recovery options and exact artifact identity.
4. Apply only after explicit authorization. Verify the intended Snowflake properties, service health and a clean follow-up plan.
5. If apply fails midway, preserve logs and state versions. Reconcile actual objects against state before creating a new plan. Restoring old state alone cannot undo successful remote changes.

## 73.114 Existing Resource Import Runbook

Identify object/ownership → protect state → write matching config →
confirm provider/environment → import with resource-specific identifier
→ plan → reconcile until no unintended changes → peer review → merge →
document ownership.

## 73.115 Drift Investigation Runbook

Generate plan → identify drift/object → review last deployment/audit
evidence → identify manual change → determine intent → choose desired
state → update Terraform or revert via Terraform → re-plan/review/apply
→ validate/document/improve controls.

## 73.116 Provider Upgrade Runbook

Record versions → read release notes → review breaking/deprecated
behavior → branch/update constraint/init upgrade → fmt/validate → DEV
plan/apply/test → STAGING → PROD plan/review/approval/apply →
validate/monitor/document.

## 73.117 Emergency Manual Change Runbook

Confirm severity → identify managed object → record Terraform/Snowflake
state → emergency approval → minimum manual change →
record/validate/stabilize → plan → identify drift → decide permanence →
update/revert through Terraform → review/apply/validate/document.

## 73.118 Patient360 warehouse scenario

This is a review exercise for an existing production warehouse named `PROD_PATIENT360_WH`. Keep it separate from the DEV training root. The desired starting size is MEDIUM.

## 73.119 Terraform Model

Terraform manages database, warehouse, role, grants, and resource
monitor; authentication may use a separate secure identity process.

## 73.120 Change Request

Application requests warehouse `MEDIUM → LARGE`.

## 73.121 Change the managed size

In the production module’s approved input, change the warehouse size from `MEDIUM` to `LARGE`. Leave the warehouse name, grants, monitor and cluster settings unchanged. Capture the baseline workload, queueing and cost before review.

## 73.122 Plan

Expected plan shows only the intended MEDIUM → LARGE update, with no
unexpected database deletion, role replacement, or grant changes.

## 73.123 Review

DBRE reviews performance justification, cost, auto-suspend, resource
monitor, environment, and expected duration.

## 73.124 Apply the authorized artifact

Use the protected workflow in §§73.26–27 and 73.69. Reject an expired approval, a mismatched digest, new drift or a different account. Keep deployment serialized through validation.

## 73.125 Validate the change

Using an approved read-only session in the intended account, verify the exact warehouse name and inspect its size, state, auto-suspend, auto-resume and monitor.

```sql
SHOW WAREHOUSES LIKE 'PROD_PATIENT360_WH';
```

Underscores in LIKE are wildcards. Match the returned name exactly and stop if the intended row is missing. Compare p95 latency, queue time and credits per comparable workload against the baseline. If the change misses the approved target, evaluate a reviewed plan restoring MEDIUM.

## 73.126 Emergency Change

During an incident an engineer temporarily scales LARGE → XLARGE
manually.

## 73.127 Inspect the next refreshed plan

If the declared size remains LARGE, look for an in-place proposal from XLARGE to LARGE. Preserve the incident timeline and confirm the emergency workload has ended before approving any reduction.

## 73.128 Decide whether to retain the change

For temporary capacity, obtain service-owner confirmation and review the plan restoring LARGE. For permanent capacity, approve the cost and change the configuration to XLARGE. Verify a clean plan after reconciliation.

## 73.129 Terraform Is Not a Backup

Terraform does not replace data replication, Time Travel, Fail-safe,
database recovery, DR replication, or failover procedures.

## 73.130 IaC and DR Together

Combine Terraform for infrastructure configuration, Snowflake
replication for supported data/account state, and DR runbooks for
operational recovery.

## 73.131 Common Mistakes

Avoid personal credentials, routine ACCOUNTADMIN, embedded secrets,
local-only production state, state in Git, no state recovery, unpinned
providers, weak environment separation, blind apply, ignored
destroy/replace, conflicting ownership, unreconciled manual changes,
unsafe state operations, weak import/drift/cost/RBAC processes, untested
upgrades, and treating Terraform as backup.

## 73.132 Production Standards

Use dedicated identity/least privilege/secure auth; protected remote and
environment-separated state; version-controlled/pinned Terraform; lock
file; PR workflow; fmt/validate/plan; reviewed destructive/RBAC/cost
changes; careful imports/drift reconciliation/provider upgrades/state
operations; separate DR/recovery.

## 73.133 SRE/DBRE Terraform Checklist

-   [ ] Provider pinned and lock file maintained
-   [ ] Dedicated least-privilege identity
-   [ ] No secrets in code
-   [ ] Protected remote state with recovery
-   [ ] DEV/STAGING/PROD isolated
-   [ ] Branch protection and peer review
-   [ ] fmt/validate/plan enforced
-   [ ] Destroy/replacement/RBAC/cost reviewed
-   [ ] Production approval required
-   [ ] Imports/drift/break-glass/state/upgrade processes documented
-   [ ] DR strategy separate from Terraform

## 73.134 Operational Quick Reference

WRITE → FORMAT → VALIDATE → PLAN → REVIEW → APPROVE → APPLY → VALIDATE
SNOWFLAKE → MONITOR DRIFT.

## 73.135 Key takeaways

Validate the configuration before granting deployment access. Confirm the target independently of its name. Review the exact plan that will be applied, then verify the observed outcome in Snowflake.

## 73.136 Chapter completion checklist

- [ ] Assemble one root with four distinct resource addresses.
- [ ] Explain why the warehouse starts suspended and cannot automatically resume.
- [ ] Separate credential-free checks from authenticated planning and apply.
- [ ] Distinguish a failed plan, a proposed change and a clean result.
- [ ] Explain how import, address migration and deletion affect state and remote objects.
- [ ] Record Terraform validation, connected plan and deployment results independently.

## Official references

- [SHOW WAREHOUSES](https://docs.snowflake.com/en/sql-reference/sql/show-warehouses)
- [Snowflake provider support](https://docs.snowflake.com/en/user-guide/terraform)
- [Provider 2.25.0](https://registry.terraform.io/providers/snowflakedb/snowflake/2.25.0/docs)
- [Warehouse schema](https://registry.terraform.io/providers/snowflakedb/snowflake/2.25.0/docs/resources/warehouse)
- [Planning and exit codes](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [Configuration validation](https://developer.hashicorp.com/terraform/cli/commands/validate)
- [Lifecycle rules](https://developer.hashicorp.com/terraform/language/meta-arguments/lifecycle)
- [Sensitive data](https://developer.hashicorp.com/terraform/language/manage-sensitive-data)
- [Saved plan application](https://developer.hashicorp.com/terraform/cli/commands/apply)
- [Import](https://developer.hashicorp.com/terraform/language/import)
- [Address refactoring](https://developer.hashicorp.com/terraform/language/modules/develop/refactoring)
- [State locking](https://developer.hashicorp.com/terraform/language/state/locking)
- [Initialization](https://developer.hashicorp.com/terraform/cli/commands/init)

[Previous — Python Connector and Snowpark](72-snowflake-python-connector-snowpark.md) · [Next — Snowflake REST APIs and automation](74-snowflake-rest-apis-automation.md)
