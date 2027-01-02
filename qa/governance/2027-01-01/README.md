# Governance audit — 2027-01-01 (Eastern Time)

## Scope and decision

Pinned source revision: [`3299c53acda1a57321e881d30f1439f958ab8e77`](https://github.com/sssamant21/data-platform-engineering-tutorials/commit/3299c53acda1a57321e881d30f1439f958ab8e77). Live Pages data was retrieved directly, separately from source verification. The deployment content is not asserted to be generated at the pinned main commit: governance-only commits do not require a rebuild. Platform root build-info refers specifically to the older OpenShift build.

**Publication and internal links: PASS. Overall audit: follow-up required for unverified external links and continued source-specific independent review.** No tutorial content, deployment configuration, or branch protection settings changed.

| Check | Result |
|---|---:|
| Baseline reading pages | 842/842 |
| Supplemental lab and runbook pages (outside PE chapter baseline) | Not separately counted |
| Homepages and policy pages | 8/8 |
| Total directly verified reading/support pages | 850/850 |
| Unique internal destinations | 1492; all HTTP 200 |
| Distinct internal link fragment targets | 27657; all resolved |
| Baseline pages with direct copyright link | 842/842 |
| External destinations sourced from this repository | 2017 |
| External HTTP reachable | 1087 |
| External exact Git tree verified (not HTTP) | 127 |
| External unverified | 803 |
| Confirmed broken external endpoints | 0 |

The combined audit totals 1,305 baseline pages, 276 supplemental pages, 15 home/policy pages, 2,838 internal destinations, 38,930 distinct anchor targets and 5,902 external endpoints (deduplicated across both repositories; per-repository counts overlap). External: 2,108 reachable via HTTP, 1,895 verified against exact pinned Git trees, 1,899 unverified. No confirmed 404/410. Of the unverified, 1,384 had transport failures, 511 HTTP 403, two HTTP 429 and two HTTP 503 at the final recorded attempt; 710 carried historical reachable evidence but not current verification. Every unique endpoint has a recorded disposition; HTTP initial attempt on 4,007 non-tree endpoints, transport retry on 2,679 and a second overlapping retrieval stream with 400 completed before stopping. A bounded 155 transient retries remained uncompleted. Counts are not legal or originality certification.

## Findings

- Required `Tutorial attribution check` remains enabled on main. Latest pinned main run passed; see [controls.json](controls.json). CODEOWNERS and copyright policy present. Force pushes and deletion unchecked. Administrator bypass retained; mandatory independent approval deferred, consistent with owner decision.
- All 120 numbered Kafka titles say Educational release, with no Draft Preview; Kafka homepage and Chapter 120 preserve the HOLD decision. All DPE baseline routes unchanged vs preceding inventory; manifest version `2f157231bba8acbb`.
- PostgreSQL Lab 087 initially returned HTTP 503; retry returned HTTP 200. Its seven additional internal fragment targets and one Python resource verified.
- Recent icon-credit changes reviewed against their two approved records. Latest SHA-256 digests for portal/finish.py, portal/index.html and portal/Apache-2.0.txt match. PostgreSQL Chapter 023's latest review digest also matches. Earlier portal/finish.py digests are superseded historical versions, not stale current declarations.
- Published copyright page contains Material Design Icons, Octicons, Font Awesome and Apache license notices. Official [Apache License 2.0 text](https://www.apache.org/licenses/LICENSE-2.0.txt) SHA-256 matches tracked text exactly. Checked [Pictogrammers license](https://pictogrammers.com/docs/general/license/), [Octicons MIT notice](https://raw.githubusercontent.com/primer/octicons/main/LICENSE), and [Font Awesome Free 7.1.0 notice](https://raw.githubusercontent.com/FortAwesome/Font-Awesome/7.1.0/LICENSE.txt) (direct GET HTTP 200 for the last two). Brand/logo exclusions are not blanket permissions; neutral Kafka motif approved previously. No confirmed new discrepancy identified in this targeted change review.

## Evidence

- [live-routes.csv](live-routes.csv): exact per-route status, title, content SHA-256, page structure, copyright link presence (false on the policy page itself is expected). Scope columns distinguish baseline, supplemental and support.
- [internal-links.csv](internal-links.csv): per-destination HTTP outcome plus distinct anchor counts; aliases are handled by observed final URLs. The retry is reconciled before counts.
- [controls.json](controls.json): pinned source and status-check identifiers, exact review digests, and controls.
- [external-links-01.csv](external-links-01.csv), [external-links-02.csv](external-links-02.csv), [external-links-03.csv](external-links-03.csv): unique endpoints with current evidence classification, method, status, prior/retry status and an example source plus source count. Historical DPE outcome is not substituted for current evidence.

## Method and limits

Inventory from the DPE live device-check manifest and PE course homepages' data-lesson entries; the prior PE verified chapter list separates supplemental resources. Static HTML GET, lxml anchor extraction, deduplicated URL resolution, actual GET for internal destinations, HEAD for external URLs with GET on method/error statuses 404/410/405/501. Transport failures were retried with connection close and a bounded time budget; permanent-looking denials remain unverified, not broken. Exact Git trees obtained recursively for pinned repository refs and checked for path/type existence; external URL fragments were not validated. The audit includes HTML links, not all CSS/JS/image asset requests or interactive browser testing. No live labs, code execution, database/cloud/cluster operations, independent legal review, comprehensive new external-corpus similarity search, or production certification. Static HTTP and title/structure verification is not browser visual verification. Copyright/attribution declarations are evidence, not proof of ownership or permission.

Next: retry 1,899 currently unverified unique external endpoints from an authorized network, review content changes when introduced, address PE missing direct policy links, and retain ongoing weekly governance evidence.

