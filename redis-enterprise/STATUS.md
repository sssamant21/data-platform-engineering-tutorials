# Redis Enterprise validation status

[Start here](README.md) · [Curriculum](MASTER-LAYOUT.md) · [Audit results](REVIEW.md)

Reviewed on 2026-12-23 for [PR #52](https://github.com/sssamant21/data-platform-engineering-tutorials/pull/52).

| Scope | State | Evidence or remaining work |
| --- | --- | --- |
| Static content review | 80 of 80 | Chapter files 01–80 across 13 curriculum parts |
| Technical source checks | Selected claims in 80 chapters | [Chapter-by-chapter evidence](REVIEW.md#technical-reference-checks) and limits of the review |
| Repository structure | Checked | Numbering, titles, part assignments, references and local navigation |
| Offline checks | Partial execution | Syntax checks and the Chapter 12 in-memory exercise. See the review for coverage |
| Live qualification | Pending | Exact versions, clients, Redis Software, Operator, recovery and resilience exercises |
| Publication | Approved for GitHub Pages | [Redis Enterprise website](https://sssamant21.github.io/data-platform-engineering-tutorials/redis-enterprise/) · [Build and deployment history](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/workflows/sql-tutorials-pages.yml) |
| Production acceptance | Service-specific | Complete the [Chapter 80 decision record](80-redis-enterprise-final-production-readiness-acceptance-project.md) using current evidence |

## Maintaining this track

Update the curriculum and adjacent links whenever a chapter moves. Recheck every example affected by a product or API change. Repeat the offline checks before review and record live evidence separately with the tested version, topology, date and owner.

Keep pending checks visible. A tabletop can confirm the decision process. Only a timed recovery exercise can demonstrate the recovery objective.
