# External-source review of 842 reading pages

1 January 2027 · Base revision 73586520ff0b19a12ea1c76a85185f4559018bc0

## Decision

One editorial change is recommended in [Kafka 053](../../../kafka/edition-2/053-storage-forecasting-and-cloud-cost.md), section 4. The paragraph follows [the MSK pricing explanation](https://aws.amazon.com/msk/pricing/) for 14 normalized tokens. The reference list already identifies AWS. Replace the sentence with a worked $0 line item and an adjacent link. Preserve the separate checks for client and cross-cluster traffic. The match alone does not establish plagiarism.

## Scope and findings

The comparison used the repository sources behind 842 reading routes plus seven supporting files flagged by the prior comparison and the PostgreSQL booking SVG. All 850 byte sequences matched the Git blob IDs at the base revision. The first 842 rows in files.csv are the reading set. The 707-URL follow-up spanned two repositories. Of 89 directly mapped Data Platform entries, 86 yielded comparison text in this pass. Three of the earlier 95 unresolved URLs mapped directly here.

- Snowflake 73 references registry pages 728 and 1432. They returned a JavaScript prompt. The comparison used the corresponding upstream warehouse and provider documentation at v2.25.0 (728up and 1432up). Warehouse field names and scale settings also occur in Snowflake 42 and 44.
- SQL 118 links to the Oracle 23 reference home (2270). The retrieved landing page redirected to release 26. The separate SELECT reference supplied syntax for comparison. This does not verify the historical edition.
- Additional comparison material includes the BCcampus database textbook, ARIES, Raft, PostgreSQL tutorials and redis-py examples. Only extracts were available for BigBench, CMU modern SQL, the UNSW outline and a Khan Academy exercise. Other substitutes may cover different editions or examples. The O'Neil companion page does not replace the missing book.

The second run reproduced 94 candidate rows, 36 across 20 reading files and 58 in supporting files. The 57 Kafka inventory matches are bibliographic metadata. The other support match describes an RDS retention setting. Among reading files, 12 matches are ordinary SQL or parameter names, 10 are authentication keys and class names, seven are masked fragments of validation IDs, five are standard recovery definitions, one is a sequence of time units and one is the pricing passage. Inspect decisions.csv for individual outcomes. AWS IAM client settings in Kafka 98 and the GKE annotation in 111 already have provider references. Changing required strings would break their use. Snowflake 36 and 45 use a routine key join in different tasks.

No other actionable wording, exercise, diagram or code issue emerged in this sample. The scan included fenced examples, lab instructions, tables, 38 files containing Mermaid and the clinic SVG. The SVG uses local shapes and clinic-specific labels. Text diagrams in ordinary fences are counted as code. No reverse image or visual topology comparison was performed.

## Evidence and limits

- files.csv records SHA-256, candidate counts and approximate token counts by section. Heading heuristics do not identify every exercise. Fenced code inside exercises counts as code.
- sources.csv lists 155 retrieval records. The 121 captures with at least 60 normalized tokens represent 116 distinct URLs, including overlapping extracts. A zero in included means insufficient text. The mapping column concerns the prior follow-up only. Index output, snippets, redirects and partial PDFs may omit passages. Capture hashes identify retrieved representations including retrieval headers. Vendor content is not republished.
- screen.py compares eight-token seeds capped at 25 positions, extending to runs of at least nine tokens with four alphabetic tokens. Numbers and a small identifier list are masked. A second pass uses overlapping 18-stem windows, uncommon unordered triples and at least ten shared stems covering 56% of the larger set. It can miss substantial rewrites, short examples, reordered structures and text split across boundaries.
- For a replay with the private inputs, use a writable copy of this directory. Place the base tree under deepd and exact UTF-8 source captures under ext named by id. Run python3 screen.py. The hits file includes hashes of normalized local fragments, truncated to 200 characters for runs. Remove the deepd/ prefix to compare with decisions.csv. Exact replay requires the same captures. Fresh retrievals need new hashes and can yield different results.

This is a targeted follow-up to the [prior audit](../2026-12-30-content-provenance/). It does not establish authorship, provide rights clearance or compare every work on the internet.
