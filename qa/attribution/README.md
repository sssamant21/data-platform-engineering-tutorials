# Tutorial copyright and attribution check

This change-control process supports [the current copyright policy](../../portal/COPYRIGHT.md) and [third-party rights register](../../THIRD-PARTY-LICENSES.md). It does not grant a license, prove ownership, determine fair use, guarantee originality, or replace human/legal review.

## Scope and workflow

The check covers tracked files under SQL, PostgreSQL, MongoDB Enterprise, Snowflake, Redis Enterprise, Kafka and the shared portal (including source, code, configs, diagrams/images, labs, tests and exercises), plus the root README and rights/notice files. Existing unchanged material is not retrospectively certified. Ordinary deletions need no record unless they remove a recognized copyright/license notice or a policy file. Renames are treated as removal/addition. The six existing sites and deployment workflow are unchanged.

For a proposed change:

1. Commit the intended content locally. Run `python3 qa/attribution/check.py --base origin/main --head HEAD --inventory` and use the listed paths and SHA-256 digests for the proposed final files.
2. Add one or more new JSON records in `qa/attribution/reviews/` (unique descriptive name, e.g. date + topic; never edit historical records). Use one item per changed file. Amend/recommit the records whenever contents change before opening or updating the PR. Do not include private agreements, passwords, personal data, or confidential evidence.
3. For each affected file, review all newly added or changed material, including sub-items such as code snippets, diagrams, tables and lab assets. Distinguish independently authored material, reference-only material (ideas/facts, independently expressed), and third-party expressive material requiring specific rights clearance. If mixed, choose third-party and enumerate the reused items. Link to original sources rather than copying rights-uncertain material. For reference-only changes, include the consulted source records. Do not claim that AI-generated content is necessarily original.
4. A human maintainer reviews source revisions, actual terms, permissions, attribution placement, changes, and notices, then records the reviewer and decision. The checker validates declarations and digest, not the identity or legal judgment of the reviewer. If unresolved, do not mark approved or merge.
5. Commit and push the record. Run the check locally with the same base and head before opening the PR; inspect the Actions run and its JSON artifact. The workflow also checks pushes to main. A manually triggered run checks policy file presence against HEAD; it does not re-certify the unchanged collection. Avoid batching multiple separate reviewed changes to the same file into a single push; the gate expects the net changed file and its final digest.

## Example record (illustrative only)

```json
{
  "schema": 1,
  "reviewer": "Actual reviewing maintainer",
  "decision": "approved",
  "review_summary": "Reviewed source terms and the exact changed material.",
  "items": [
    {
      "path": "sql-tutorials/path-to-changed-file.md",
      "sha256": "replace with actual inventory digest",
      "kind": "reference-only",
      "summary": "Independent explanation of documented SQL behavior.",
      "sources": [
        {
          "url": "https://example.org/reference",
          "revision": "Exact edition or revision",
          "material": "Affected section and fact consulted"
        }
      ]
    }
  ]
}
```

Use `kind: original` and an empty sources list only when independently created without source-dependent material. For third-party items, each source additionally needs `rights_holder`, `terms` (specific license or permission conditions), `basis` (license, permission, public-domain, legal-exception), `evidence` (exact license URL/revision or nonconfidential permission reference), `attribution` (actual placement and required credit), `modifications` (describe changes or explicitly say unchanged), and `notice_paths` (tracked files containing required notices). When no notice file is required, include an empty list and a substantive `no_notice_reason`. Check the actual notices manually; a path's existence alone establishes no compliance. For a removed tracked notice or copyright marker, add `notice_change_reason` explaining the authorized treatment. A required deletion record uses `kind: deletion`, `sha256: null`, and no sources. The root-wide license change guard requires a separately authorized policy decision and an intentional checker update.

## Enforcement and limits

The job runs without write permissions or secrets and fails on missing, invalid, stale, duplicate, or unapproved declarations, missing declared notice files, removed notices without explanation, policy deletion or new/changed repository-wide license/notice files. It catches recognizable copyright/SPDX lines, not all forms of attribution. No internet similarity search or license interpretation runs in CI. GitHub keeps the per-run JSON report as an artifact for 90 days; committed records provide durable evidence.

To make this a **required merge check**, a repository administrator must enable branch protection or a ruleset for main and require the exact job **Tutorial attribution check**, ensure PR approval requirements are appropriate, restrict bypasses/direct pushes, and require review of changes to this workflow/checker and policy. Review the current repository settings before enabling restrictions, particularly if there is only one maintainer. A successful job alone does not prove branch protection or human approval. The existing Pages workflow is not changed by this policy automation.
