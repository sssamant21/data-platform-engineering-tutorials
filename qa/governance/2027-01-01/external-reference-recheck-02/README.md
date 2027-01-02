# External-reference verification follow-up — 2027-01-01

This rechecks the 615 deduplicated unresolved references documented in the previous governance audit. The committed prior CSV files were verified against their SHA-256 manifests before extraction. Detailed findings are in references-*.csv; live availability evidence is in live-routes-*.csv. See summary.json for repository and cross-repository counts, status breakdown, and limitations.

No URL returned a confirmed 404 or 410; no source links were changed. The separate index-corroboration.csv records a limited high-use sample of matching official documents in a public search index; these are not direct HTTP successes. Working redirects were retained rather than rewritten. Access restrictions and throttling are not proof that a resource was removed. Remaining unresolved URLs are retained for periodic review without bypassing access controls. The audit only verifies endpoint availability, not copyright, originality, or correctness of the cited content.

All previously inventoried live routes were requested independently. This is an availability regression, not a fresh browser or content-comparison audit. Existing attribution and branch-protection requirements are unchanged.
