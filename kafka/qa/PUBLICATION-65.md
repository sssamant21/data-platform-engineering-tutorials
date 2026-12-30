# Kafka Edition 2 publication review · December 29, 2026

> Historical assessment: the draft-label recommendation is superseded by the December 30 educational release decision in the [validation tracker](../edition-2/VALIDATION.md). Test results, runtime limitations and the capstone HOLD decision remain unchanged.

**Ready for review and publication as an educational draft with the limitations below.** Keep the draft banner and [validation tracker](../edition-2/VALIDATION.md). The Chapter 120 business decision remains **HOLD production traffic**. This assessment does not authorize a release, change traffic or certify any chapter for production.

Reviewed [PR #65](https://github.com/sssamant21/data-platform-engineering-tutorials/pull/65) starting at `dc13a278` against `main` at `f87aee66`, including the corrections recorded here. All changed paths are inside Kafka. [Chapter evidence](publication-65.csv) identifies the Markdown and rendered HTML digests, review coverage and runtime status of each chapter. [Earlier review](PUBLICATION.md) describes PR #64.

## Reference and consistency findings

The [ledger](../edition-2/source-review.csv) maps 1,263 selected points to 647 chapter and URL pairs across 313 destinations. The final pass located every mapped passage or identifier. There were 1,076 normalized text matches in locally retrieved documents, 184 matches across 62 additional sources using web retrieval, two image digest matches in Quay manifest responses and one Java filename in the GitHub directory payload. For 83 GitHub blob links the retrieval used the corresponding raw files. This checks the referenced material. A successful locator match alone cannot establish semantic correctness, cover all surrounding prose or prove browser availability for every external URL.

- Chapters 011, 013, 025, 027, 048 and 050 now use more specific passages for consumer defaults, storage selection, producer batching and session lifetime. Chapter 101 distinguishes topic naming from the mappings supplied by both Replicators.
- Chapter 050 distinguishes the worked scenario from the [three short producer runs](delivery/first.txt). Their scheduling p99 values were 16.19, 44.78 and 7.36 ms against a 5 ms maximum. Record reconciliation passed. None of those timing windows supports a rollout.
- Chapter 070 distinguishes a TLS handshake cause from Kafka's [SSL authentication error](https://kafka.apache.org/41/javadoc/org/apache/kafka/common/errors/SslAuthenticationException.html) and [group authorization error](https://kafka.apache.org/41/javadoc/org/apache/kafka/common/errors/GroupAuthorizationException.html).
- Chapter 101 labels the 104 → 44 translation and commit at 46 as historical. The [later worker attempt](sources/cloud-followup.md) did not reach readiness. Repeat source shutdown, fencing and target resume before making a current recovery claim.
- The edition check now rejects duplicate points, repeated locators for the same chapter and source, and stale global or ten-chapter reference counts. Four negative controls exercised these failures using temporary data.

## Regression results

| Area | Evidence |
|---|---|
| Curriculum | 120 consecutive chapters, 20 parts, 645 timed sections and 7,410 minutes. All twelve offline chapter suites passed on Linux with Python 3.12, along with 40 unit tests and two inventory tests. |
| Code review | The generic scanner returned PASS_WITH_REVIEW. It parsed 13 YAML and eight JSON blocks. Separate checks used Bash syntax validation on 193 blocks and Python compilation on 21. The two deletion flags in 013 and 018 use the disposable workspace helper. Inspected the node, kubeconfig, context and confirmation checks. No cluster was deleted. |
| Examples | JDK 21 with Kafka 4.1.2 parsed all twelve properties fragments and compiled four Java snippets with surrounding declarations. Built the Streams topology without starting it. Promtool accepted eight expressions as recording rules. Compiled the Protobuf descriptor, parsed the PostgreSQL query, ran the SQLite aggregate against a fixture, parsed the Terraform move and checked the CSV, HTTP routes and both sides of the YAML diff. These checks do not run a live service or apply infrastructure. |
| Render | Strict build of 126 pages. Checked canonical routes, search inventory, 15,120 menu links, 1,465 local article links including 302 downloads, 415 code blocks and 3,007 rows across 513 tables. |
| Combined website | Built the six sibling course sites and verified all 1,627 pre-existing files against SHA-256 after adding Kafka. Checked the seven portal destinations. The final ledger and checker refresh changed only those two downloads in the built Kafka site. |
| Browser | Chromium 158 and 131 on the local project route at 1,440 and 390 CSS pixels. Early browser exits required restarting in batches. All 120 chapters returned HTTP 200 with matching chapter numbers and no document overflow. Opened 26 disclosures and checked 30 nonzero-width diagram SVGs using the fetched Mermaid 11 script. Searching for idempotence opened Chapter 026. This checks rendered structure, not visual or accessibility sign-off. |
| Live baseline | All 126 published pages, 153 downloads and the search index matched the saved PR #64 release byte for byte. The portal matched the combined build and six sibling roots responded. This was a read-only comparison. PR #65 has not been deployed. |

## Open decisions

The inventory attributes **zero individual runtime certifications**. Scoped experiments in the [batch reports](sources/README.md) remain useful evidence. Live identity and cloud networking, provider limits and costs, full-load tests, CDC process failure, supported upgrades, regional failover and failback, Windows/WSL and independent review remain open. There is no exhaustive claim-by-claim sign-off.

In the [capstone](sources/capstone-followup.md), 40 seconds of sampled age exceeded the 30-second threshold despite a 250 ms p95. At 5,000 shared reads per second the model left 180,000 events at the deadline. The product owner needs a timed rebuild with reconciliation and a fenced recovery on the same candidate.

To reproduce the release checks, run the [curriculum](../../.github/workflows/kafka-qa.yml) and [inventory](../../.github/workflows/kafka-chapter-certification.yml) verification steps. Use the [Pages workflow](../../.github/workflows/sql-tutorials-pages.yml) in a separate clean checkout through the build steps only. Compare the sibling file manifest before and after adding Kafka. Serve under the repository prefix. After a separately approved merge, verify the deployed revision, routes, assets, search and sibling sites again.
