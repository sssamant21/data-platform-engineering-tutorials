# Chapter 71 — SnowSQL & Snowflake CLI

## 71.1 Run a safe first check

Use Snowflake CLI (`snow`) for new workflows. Learn SnowSQL (`snowsql`) to maintain and migrate existing jobs. By the end you will be able to verify a session, run a read-only SQL file and reject an unexpected environment in automation.

Start with a sandbox account, a limited role, an approved small warehouse and access to a development database. Queries may incur compute charges. The examples assume a profile named `dev`. Save the files from §§71.32 and 71.44 before running examples that reference them. Use Bash unless a block specifies another shell. Keep production credentials off the training workstation.

## 71.2 Snowflake CLI

Snowflake CLI is the modern Snowflake command-line interface.

Primary command:

```bash
snow
```

It supports connections, SQL, objects, stages, Snowpark, Streamlit,
Native Apps, Snowpark Container Services, Git, notebooks, and other
supported Snowflake workflows.

## 71.3 SnowSQL

SnowSQL is the older Snowflake SQL-oriented command-line client.

Primary command:

```bash
snowsql
```

It remains useful for existing scripts, legacy automation, SQL
execution, data loading/unloading, and operational scripts not yet
migrated.

## 71.4 Recommended Direction

For new development, prefer Snowflake CLI. For existing SnowSQL
environments, maintain safely while planning controlled migration.

## 71.5 Why Learn Both?

Production environments may contain years of existing SnowSQL automation
while newer tooling uses `snow`. An SRE/DBRE should understand both.

## 71.6 Install and verify Snowflake CLI

Choose the approved installer for your OS from the [installation guide](https://docs.snowflake.com/en/developer-guide/snowflake-cli/installation/installation). On Windows, open a new PowerShell window after installation. Check the binary path with `Get-Command snow` or, in Bash, `command -v snow`. Record the version and pin the tested build in CI.

```bash
snow --version
```

## 71.7 Display CLI Information

```bash
snow --info
```

## 71.8 Display Help

```bash
snow --help
```

## 71.9 SQL Help

```bash
snow sql --help
```

## 71.10 Connection Model

A Snowflake CLI connection normally defines account, user,
authentication, role, warehouse, database, and schema context.

## 71.11 Named Connections

Use named profiles such as `prod`, `staging`, and `dev` instead of
repeatedly supplying parameters.

## 71.12 Choose one setup method

Use the interactive wizard in §71.13 or configure the profile manually in §71.18. Check existing names first to avoid overwriting a working profile.

## 71.13 Create the development profile

```bash
snow connection add --connection-name dev
```

Supply the organization-account identifier, login and approved context. Use browser SSO for an interactive user where configured. Skip password storage. Confirm the chosen authenticator with your identity team.

## 71.14 List Connections

```bash
snow connection list
```

## 71.15 Test Connection

```bash
snow connection test -c dev
```

## 71.16 Avoid implicit production selection

Use explicit `-c dev` in this lab. A default affects later commands that omit the connection name. Never set production as a training or shared runner default.

## 71.17 Configuration File

Snowflake CLI stores configuration under the user's Snowflake
configuration location. Inspect the active configuration information
using:

```bash
snow --info
```

## 71.18 Resolve the active profile

Find `default_config_file_path` in the information output. For CLI-only configuration in `config.toml`, replace the sample identifiers with your own approved development values.

```toml
[connections.dev]
account = "exampleorg-exampledev"
user = "LAB_READER"
authenticator = "externalbrowser"
role = "LAB_READ_ROLE"
warehouse = "LAB_WH"
database = "LAB_DB"
schema = "PUBLIC"
```

When `connections.toml` exists alongside the configuration, the CLI reads profiles there and ignores the connection sections in `config.toml`. Use `[dev]` as the header in that file. Restrict file access to the owner (0600 on Unix, equivalent ACL on Windows). Keep both files out of source control. Check environment and command-line overrides if the resolved context differs. Browser SSO requires a human session.

## 71.19 Do Not Hard-Code Passwords

Avoid passwords directly in commands, scripts, shell history, Git, CI
logs, tickets, documentation, Slack, or Confluence.

## 71.20 Environment Variables

Where password authentication is unavoidable, use an approved secure
mechanism rather than embedding passwords in scripts.

## 71.21 Preferred Production Authentication

Depending on workload and policy, consider key-pair authentication,
OAuth, workload identity, SSO, or approved secrets-management
integration instead of static passwords.

## 71.22 Least Privilege

CLI automation should use the minimum required Snowflake role. Avoid
`ACCOUNTADMIN` for routine automation.

## 71.23 Verify Current Identity

```bash
snow sql -c dev -q "
SELECT
    CURRENT_USER(),
    CURRENT_ROLE(),
    CURRENT_WAREHOUSE(),
    CURRENT_DATABASE(),
    CURRENT_SCHEMA();
"
```

## 71.24 Verify Account

```bash
snow sql -c dev -q "
SELECT
    CURRENT_ORGANIZATION_NAME(),
    CURRENT_ACCOUNT_NAME(),
    CURRENT_REGION();
"
```

Perform this before high-risk administrative operations.

## 71.25 Execute a Query

```bash
snow sql -c dev -q "SELECT CURRENT_TIMESTAMP();"
```

## 71.26 Run multiple statements

```bash
snow sql -c dev -q "SELECT CURRENT_ROLE(); SHOW WAREHOUSES;"
```

## 71.27 Execute SQL File

```bash
snow sql -c dev -f precheck.sql
```

## 71.28 Run two read-only files

```bash
snow sql -c dev -f precheck.sql -f snowflake-health-check.sql
```

Repeated file arguments execute in order on one connection. A later statement can inherit session changes. This command does not pause for approval between files. Separate CLI invocations open independent sessions.

## 71.29 Read standard input

Bash

```bash
snow sql -c dev -i < precheck.sql
```

PowerShell

```powershell
$sql = Get-Content -LiteralPath .\precheck.sql -Raw -ErrorAction Stop
$sql | snow sql -c dev -i
if ($LASTEXITCODE -ne 0) { throw 'SQL input failed' }
```

## 71.30 Interactive Session

```bash
snow sql -c dev
```

## 71.31 When Interactive Mode Is Useful

Use interactive mode for investigation, troubleshooting, exploration,
and administrative validation. Prefer version-controlled SQL files for
repeatable production changes.

## 71.32 Create precheck.sql

Save this as `precheck.sql`. Compare the returned row with the approved profile. Null context values require investigation when the workflow relies on them.

```sql
SELECT CURRENT_ORGANIZATION_NAME() AS org_name,
       CURRENT_ACCOUNT_NAME() AS account_name,
       CURRENT_REGION() AS region_name,
       CURRENT_USER() AS user_name,
       CURRENT_ROLE() AS role_name,
       CURRENT_WAREHOUSE() AS warehouse_name,
       CURRENT_DATABASE() AS database_name,
       CURRENT_SCHEMA() AS schema_name;
```

```bash
snow sql -c dev -f precheck.sql
```

## 71.33 Change Script Structure

```text
01-precheck.sql
02-change.sql
03-validation.sql
04-rollback.sql
```

## 71.34 Why Separate Files?

This improves auditability, reviewability, repeatability, rollback
planning, and execution ordering.

## 71.35 Table Output

Human operators commonly use table-formatted output.

## 71.36 JSON Output

```bash
snow sql -c dev \
  --format JSON \
  -q "SELECT CURRENT_ACCOUNT_NAME();"
```

## 71.37 CSV output

```bash
snow sql -c dev --format CSV -q "SELECT 101 AS event_id, 1250 AS amount_cents;"
```

Expect one synthetic row. Check headers, quoting, null representation and encoding before connecting an export to another tool.

## 71.38 Choose Output for Consumer

Use table output for human investigation, JSON for automation, and CSV for exports/downstream tooling where appropriate. **Avoid `SELECT *` exports of production tables containing PHI/PII or secrets.** Export only approved columns, restrict destination permissions, and define retention/deletion for generated files.

## 71.39 Avoid Duplicating Scripts

Parameterize controlled environment differences rather than maintaining
unnecessary duplicate SQL files.

## 71.40 Use a controlled variable

```bash
snow sql -c dev -D x=42 -q 'SELECT <% x %> AS sample_value;'
```

Expect 42. The CLI substitutes text before submitting SQL. Use an allowlist of approved values. Use driver parameter binding for untrusted data.

## 71.41 Production Guardrail

Never allow uncontrolled user input to become SQL identifiers or
fragments.

## 71.42 Understand transaction boundaries

With autocommit enabled, a successful DML statement can persist even when the next statement fails. For a tested DML-only unit, use explicit transaction control on a single connection. A separate CLI process cannot roll back a previous session.

## 71.43 Plan for DDL

Snowflake DDL implicitly commits an open transaction and runs in its own transaction. Even `--single-transaction` cannot undo that boundary. Define a recovery action for each durable step. After a timeout, reconcile query history and object state before retrying.

## 71.44 Create snowflake-health-check.sql

Save the following as `snowflake-health-check.sql`. The synthetic aggregation should return two events totaling 2,000 cents. Metadata visibility alone cannot establish whether the application can read its tables.

```sql
SELECT COUNT(*) AS event_count, SUM(column1) AS total_cents
FROM VALUES (1250), (750);
```

```bash
snow sql -c dev -f snowflake-health-check.sql
```

## 71.45 Warehouse Check

```bash
snow sql -c dev -q "SHOW WAREHOUSES;"
```

## 71.46 Query History Investigation

```bash
snow sql -c dev -q "
SELECT
    QUERY_ID,
    USER_NAME,
    WAREHOUSE_NAME,
    EXECUTION_STATUS,
    TOTAL_ELAPSED_TIME,
    START_TIME
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE START_TIME >= DATEADD('hour', -1, CURRENT_TIMESTAMP())
ORDER BY START_TIME DESC
LIMIT 100;
"
```

Use this delayed view for historical investigation. It requires appropriate monitoring access. TOTAL_ELAPSED_TIME is in milliseconds. For active work use §71.47.

## 71.47 Find visible running queries

Use the Information Schema table function with a current database. Omit the end bound to include running queries. This example looks for work running at least five minutes.

```bash
snow sql -c dev -q "
SELECT query_id, warehouse_name, start_time,
       DATEDIFF('second', start_time, CURRENT_TIMESTAMP()) AS elapsed_seconds
FROM TABLE(INFORMATION_SCHEMA.QUERY_HISTORY(RESULT_LIMIT => 10000))
WHERE UPPER(execution_status) = 'RUNNING'
  AND start_time <= DATEADD('minute', -5, CURRENT_TIMESTAMP())
ORDER BY start_time
LIMIT 20;"
```

The function limits rows before the outer filter. Permissions and high volume can hide work. An empty result only describes this sample. Check warehouse-specific history and monitoring privileges before concluding the account is idle.

## 71.48 Recommended Workflow

Git → SQL Files → Peer Review → Change Approval → Precheck → Execute →
Validate → Record Result.

## 71.49 Approve the baseline

The numbered files in §71.33 describe a change package you supply. Compare the precheck with the approved environment, object definitions and row counts. Record the reviewed commit and stop if anything has drifted.

## 71.50 Execute the approved change

Restrict the deployment identity to the intended environment and objects. Recheck the context in the deployment session and enforce the approved conditions before any writes. Execute only the reviewed artifact. Record its query IDs.

## 71.51 Validate the outcome

Compare actual object definitions, grants, row counts and application results with explicit expected values. A successful SQL exit code can accompany an unexpected result.

## 71.52 Recover deliberately

Pause dependent jobs if needed. Determine which statements committed. Apply the approved recovery file only when its preconditions still hold. Revalidate service health and record any remaining discrepancies.

## 71.53 Separate Connections

Use separate `dev`, `staging`, and `prod` connections.

## 71.54 Keep production selection explicit

Use an explicit `-c prod` only in an approved production job. Restrict who can change its profile and environment variables. A profile name alone cannot establish the connected account.

## 71.55 Production Guard Query

```sql
SELECT
    CURRENT_ACCOUNT_NAME(),
    CURRENT_REGION(),
    CURRENT_ROLE();
```

## 71.56 Human Confirmation

Verify account, region, role, change ticket, and SQL before executing high-risk production work. A `SELECT CURRENT_ACCOUNT_NAME()` statement is **observational, not a fail-closed deployment guard**. In automation, compare returned values against explicit approved account/region/role allowlists, stop on mismatches or query errors, and require change approval before any mutating SQL. Do not proceed merely because the precheck query returned a row.

## 71.57 CLI Automation

Snowflake CLI can integrate with CI/CD, GitHub Actions, Jenkins, GitLab
CI, Azure DevOps, Kubernetes Jobs, shell scripts, and PowerShell.

## 71.58 Automation Identity

Use a dedicated identity such as:

```text
SVC_SNOWFLAKE_DEPLOY
```

## 71.59 Dedicated Role

Example:

```text
SNOWFLAKE_DEPLOY_ROLE
```

Grant only required privileges.

## 71.60 Dedicated Warehouse

Where appropriate:

```text
DEPLOY_WH
```

can isolate deployment workload.

## 71.61 Deployment Pattern

Git Commit → Pull Request → Review → CI Validation → Approval →
Snowflake CLI → Snowflake.

## 71.62 Pipeline Precheck

Verify connection, account, role, warehouse, and required object state
before change execution.

## 71.63 Pipeline Validation

Validate object existence/configuration, permissions, data state, and
application compatibility.

## 71.64 Capture Query IDs

Capture relevant Snowflake query identifiers where practical for
troubleshooting and auditability.

## 71.65 Operational Logging

Capture timestamp, environment, account, operator/service identity,
script, result, query IDs, and error.

## 71.66 Avoid Secret Logging

Never intentionally log passwords, private keys, OAuth tokens, or secret
values.

## 71.67 Debug Mode

Use debug/verbose capabilities carefully because diagnostics can expose
sensitive operational metadata.

## 71.68 Connection Test

```bash
snow connection test -c dev
```

## 71.69 Authentication Failure

Check account identifier, username, authentication method, key pair,
OAuth, SSO, MFA, and network.

## 71.70 Wrong Account

```sql
SELECT
    CURRENT_ACCOUNT_NAME(),
    CURRENT_REGION();
```

Stop immediately if unexpected.

## 71.71 Wrong Role

```sql
SELECT CURRENT_ROLE();
```

## 71.72 Wrong Warehouse

```sql
SELECT CURRENT_WAREHOUSE();
```

## 71.73 Wrong Database

```sql
SELECT CURRENT_DATABASE();
```

## 71.74 Network Failure

Check DNS, firewall, proxy, VPN, private connectivity, and network
policy.

## 71.75 CLI Version

```bash
snow --version
```

## 71.76 CLI Information

```bash
snow --info
```

## 71.77 Command Help

```bash
snow sql --help
```

Use installed-client help rather than assuming options from another
release.

## 71.78 Debug

```bash
snow sql -c dev --debug -q "SELECT CURRENT_TIMESTAMP();"
```

Use debug output according to security policy.

## 71.79 Verify SnowSQL

```bash
snowsql -v
```

## 71.80 SnowSQL Connection

```bash
snowsql -c dev
```

## 71.81 SnowSQL Query

```bash
snowsql -c dev \
  -q "SELECT CURRENT_TIMESTAMP();"
```

## 71.82 Run a legacy SQL file

```bash
snowsql -c dev -o exit_on_error=true -f precheck.sql
```

Create the SnowSQL profile separately. Test a known failing statement in a sandbox and confirm the caller propagates failure.

## 71.83 SnowSQL Interactive Mode

```bash
snowsql -c dev
```

This remains useful for legacy operational workflows.

## 71.84 Migration Strategy

Inventory SnowSQL scripts → identify
connections/authentication/CLI-specific commands → create Snowflake CLI
connections → test SQL/output parsing/exit codes → parallel validation →
cut over.

## 71.85 Do Not Perform Blind String Replacement

Do not simply replace `snowsql` with `snow sql`. Scripts may depend on
different options, output formats, configuration, variables, exit codes,
and interactive commands.

## 71.86 Review existing connections before import

Back up the protected configuration and inspect the source for stored credentials. Prefer recreating only the required profile. For an approved migration, inspect local help before running the importer.

```bash
snow helpers import-snowsql-connections --help
```

The import is a one-time copy. Verify the effective default, named profiles, authentication and file permissions. Recreate needed variables and environment settings separately.

## 71.87 Migration Validation

Validate authentication, account, role, warehouse, database, SQL
results, output format, error handling, exit code, and logging.

## 71.88 Windows Command Prompt

```cmd
snow sql -c dev -q "SELECT CURRENT_TIMESTAMP();"
```

## 71.89 Windows SQL File

```cmd
snow sql -c dev -f precheck.sql
```

## 71.90 PowerShell

```powershell
snow sql -c dev -q "SELECT CURRENT_TIMESTAMP();"
```

## 71.91 PowerShell Variable

```powershell
$connection = "dev"
snow sql -c $connection -q "SELECT CURRENT_ACCOUNT_NAME();"
```

## 71.92 Handle native command failures

```powershell
$ErrorActionPreference = 'Stop'
Get-Command snow -ErrorAction Stop | Out-Null
snow sql -c dev -f precheck.sql
$code = $LASTEXITCODE
if ($code -ne 0) {
    [Console]::Error.WriteLine("Precheck failed with exit code $code")
    exit $code
}
```

## 71.93 Run a read-only Bash check

```bash
#!/usr/bin/env bash
set -euo pipefail
snow connection test -c dev
snow sql -c dev -f precheck.sql
snow sql -c dev -f snowflake-health-check.sql
```

Run from the directory containing both files. This script stops on command failure. Inspect results against §§71.32 and 71.44 separately. Use §71.95 for an automated comparison.

## 71.94 Never Put Secrets in Script

Use the organization's approved secret-management approach.

## 71.95 Reject unexpected context and results

Save this example as `verify_dev.py` and run it with Python 3 from PowerShell or Bash. Use a trusted CLI installation with a tested JSON output format. Replace the illustrative values only from an independently approved inventory. Use a noninteractive identity in CI.

```python
import json
import subprocess
import sys

EXPECTED = {
    "ORG_NAME": "EXAMPLEORG", "ACCOUNT_NAME": "EXAMPLEDEV",
    "REGION_NAME": "AWS_US_WEST_2", "USER_NAME": "LAB_READER",
    "ROLE_NAME": "LAB_READ_ROLE", "WAREHOUSE_NAME": "LAB_WH",
    "DATABASE_NAME": "LAB_DB", "SCHEMA_NAME": "PUBLIC",
    "EVENT_COUNT": "2", "TOTAL_CENTS": "2000",
}

SQL = """
SELECT CURRENT_ORGANIZATION_NAME() AS org_name,
       CURRENT_ACCOUNT_NAME() AS account_name,
       CURRENT_REGION() AS region_name,
       CURRENT_USER() AS user_name,
       CURRENT_ROLE() AS role_name,
       CURRENT_WAREHOUSE() AS warehouse_name,
       CURRENT_DATABASE() AS database_name,
       CURRENT_SCHEMA() AS schema_name,
       COUNT(*) AS event_count, SUM(column1) AS total_cents
FROM VALUES (1250), (750);
"""

def main():
    try:
        result = subprocess.run(
            ["snow", "sql", "-c", "dev", "--format", "JSON", "-q", SQL],
            capture_output=True, text=True, check=True, timeout=60,
        )
        rows = json.loads(result.stdout)
    except (OSError, subprocess.SubprocessError, ValueError):
        sys.exit("CLI failed or returned invalid JSON")
    if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict):
        sys.exit("Expected exactly one result object")
    if {k: str(v) for k, v in rows[0].items()} != EXPECTED:
        sys.exit("Unexpected context or synthetic totals")
    print("Development session and sample totals verified")

if __name__ == "__main__":
    main()
```

This check rejects unknown output shapes, missing fields, wrong accounts and incorrect totals. Inspect the actual JSON contract in a sandbox before adoption. The result applies to this read-only session. Keep deployment authorization and in-session safeguards in §71.50.

## 71.96 High-Risk Commands

DROP, TRUNCATE, DELETE, ALTER ACCOUNT, ALTER USER, and ALTER FAILOVER
GROUP require additional controls.

## 71.97 Pre-Execution Validation

```sql
SELECT
    CURRENT_ACCOUNT_NAME(),
    CURRENT_REGION(),
    CURRENT_USER(),
    CURRENT_ROLE();
```

## 71.98 Recovery Check

Before destructive data changes determine Time Travel availability,
clone strategy, backup/recovery path, and rollback method.

## 71.99 Rehearse the selection predicate

Use synthetic rows to confirm the expected scope without changing any data.

```sql
WITH events AS (
    SELECT column1 AS event_id, column2 AS state
    FROM VALUES (101, 'KEEP'), (102, 'EXPIRED'), (103, 'KEEP')
)
SELECT COUNT(*) AS candidate_count, MIN(event_id) AS candidate_id
FROM events WHERE state = 'EXPIRED';
```

Expect one candidate, event 102. In a real change, compare the approved key set and count again immediately before execution. Concurrent writes can invalidate earlier counts.

## 71.100 Snowflake CLI Setup Runbook

1.  Install Snowflake CLI.
2.  Verify `snow --version`.
3.  Review `snow --info`.
4.  Define authentication method.
5.  Create connection.
6.  Assign least-privilege role.
7.  Configure warehouse.
8.  Configure database/schema if required.
9.  Protect credentials.
10. Test connection.
11. Verify account.
12. Verify region.
13. Verify user.
14. Verify role.
15. Verify warehouse.
16. Execute test query.
17. Validate output.
18. Document connection purpose.
19. Record owner.
20. Add operational monitoring where applicable.

## 71.101 Production Change Runbook

1.  Create change ticket.
2.  Prepare SQL.
3.  Peer review SQL.
4.  Prepare validation.
5.  Prepare rollback/recovery.
6.  Verify connection.
7.  Verify account.
8.  Verify region.
9.  Verify role.
10. Verify warehouse.
11. Capture pre-change state.
12. Execute precheck.
13. Execute change.
14. Capture query identifiers.
15. Execute validation.
16. Confirm application health.
17. Monitor.
18. Roll back/recover if required.
19. Record outcome.
20. Close change.

## 71.102 CLI Troubleshooting Runbook

1.  Record CLI version.
2.  Record operating system.
3.  Identify connection.
4.  Test connection.
5.  Verify account identifier.
6.  Verify authentication.
7.  Verify network.
8.  Verify user.
9.  Verify role.
10. Verify warehouse.
11. Run minimal query.
12. Review CLI error.
13. Enable approved diagnostics if required.
14. Compare against current CLI documentation.
15. Correct issue.
16. Retest.
17. Document resolution.

## 71.103 SnowSQL Migration Runbook

1.  Inventory SnowSQL installations.
2.  Inventory scripts.
3.  Inventory connection profiles.
4.  Inventory authentication.
5.  Inventory variables.
6.  Inventory output parsing.
7.  Inventory exit-code handling.
8.  Install Snowflake CLI.
9.  Import/recreate connections.
10. Test authentication.
11. Convert commands.
12. Validate SQL execution.
13. Validate variables.
14. Validate output.
15. Validate exit codes.
16. Validate logging.
17. Test in development.
18. Test in staging.
19. Compare read-only results in parallel. Keep a single writer for state-changing jobs.
20. Cut over.
21. Monitor.
22. Retire legacy dependency when approved.

## 71.104 Patient360 staging rehearsal

The team needs to verify a Patient360 deployment runner without exporting patient data. Use an approved staging profile, a read-only service role and synthetic events. Record the expected context before opening a session.

## 71.105 Check the staging identity

```cmd
snow connection test -c staging && snow sql -c staging -f precheck.sql
```

## 71.106 Validate the staging runner

Adapt §71.95 to the approved staging profile and inventory. Expect two events and 2,000 cents. Confirm that a deliberately incorrect expected role produces a nonzero exit. Do not grant additional privileges to make the check pass.

## 71.107 Evaluate promotion readiness

Attach the reviewed script version, redacted evidence, query IDs and negative test results. Require independent approval and a separate production identity. The synthetic result verifies the runner only. Validate application access and business behavior separately.

## 71.108 Handle failure

Stop the pipeline on an unexpected account, malformed response or incorrect result. If a change was already attempted, reconcile committed state and follow §71.52 before retrying.

## 71.109 Common Mistakes

Avoid hard-coded passwords, passwords in shell history, secrets in Git,
unnecessary ACCOUNTADMIN, implicit production connections, missing
account/region/role verification, missing precheck/validation/recovery,
ignored exit codes, missing query IDs/audit trail, interactive-only
repeatable changes, blind SnowSQL migration, uncontrolled client
upgrades, and poor environment separation.

## 71.110 Production standards

Pin client versions, keep authentication material outside Git and require scoped identities. For each deployment, retain the approved artifact, target, query identifiers, validation evidence and recovery decision in protected records.

## 71.111 SRE/DBRE CLI Checklist

-   [ ] Snowflake CLI installed
-   [ ] Version recorded
-   [ ] Connection created
-   [ ] Connection tested
-   [ ] Authentication secured
-   [ ] No password in source code
-   [ ] Account verified
-   [ ] Region verified
-   [ ] User verified
-   [ ] Role verified
-   [ ] Warehouse verified
-   [ ] Least privilege applied
-   [ ] Dev connection separated
-   [ ] Staging connection separated
-   [ ] Prod connection separated
-   [ ] Production connection explicit
-   [ ] SQL version controlled
-   [ ] Precheck created
-   [ ] Validation created
-   [ ] Recovery/rollback planned
-   [ ] Exit codes handled
-   [ ] Query IDs captured where required
-   [ ] Logs protected
-   [ ] Automation identity dedicated
-   [ ] SnowSQL migration tracked

## 71.112 Operational Quick Reference

Install CLI → Create Connection → Secure Authentication → Test
Connection → Verify Account/Region/Role → Execute Precheck → Execute SQL
→ Validate → Capture Result → Monitor.

## 71.113 Key takeaways

A connection test verifies access. A context comparison verifies the session. A result assertion verifies a specific workload. A production release also needs independent authorization and a recovery path.

## 71.114 Chapter completion checklist

- [ ] Explain which configuration file supplies the effective profile.
- [ ] Compare read-only results from both clients and document any output differences.
- [ ] Demonstrate a failed command, a context mismatch and an incorrect total in a sandbox.
- [ ] Explain why a later CLI process cannot roll back committed DDL.
- [ ] Distinguish a historical query report from a sample of running statements.

### Snowflake references

- [SQL command options](https://docs.snowflake.com/en/developer-guide/snowflake-cli/command-reference/sql-commands/sql)
- [Connection configuration](https://docs.snowflake.com/en/developer-guide/snowflake-cli/connecting/configure-connections)
- [SnowSQL migration](https://docs.snowflake.com/en/user-guide/snowsql-migrate)
- [Information Schema query history](https://docs.snowflake.com/en/sql-reference/functions/query_history)
- [Installation](https://docs.snowflake.com/en/developer-guide/snowflake-cli/installation/installation)
- [Transactions](https://docs.snowflake.com/en/sql-reference/transactions)
- [Adding a connection](https://docs.snowflake.com/en/developer-guide/snowflake-cli/command-reference/connection-commands/add-connection)
- [Using SnowSQL](https://docs.snowflake.com/en/user-guide/snowsql-use)
- [Account Usage query history](https://docs.snowflake.com/en/sql-reference/account-usage/query_history)

[Previous — Disaster recovery runbook](70-snowflake-disaster-recovery-runbook-testing.md) · [Next — Python Connector and Snowpark](72-snowflake-python-connector-snowpark.md)
