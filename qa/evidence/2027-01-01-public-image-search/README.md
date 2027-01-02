# Public image search and source follow-up

1 January 2027, New York. This report corrects the diagram inventory in the [earlier comparison](../2027-01-01-diagram-source-followup/). It preserves that historical run and its limits.

## Inventory correction

The 842 public reading URLs returned the same SHA-256 hashes as the PR 85 verification baseline. Counting rendered article markup found 39 Mermaid blocks and one linked illustration. The earlier inventory of 39 total missed the tilde-fenced Mermaid chart in [PostgreSQL Chapter 002](../../../postgresql/chapters/002-architecture-processes-memory-storage-and-wal.md). The [booking SVG](../../../postgresql/diagrams/booking-architecture.svg) is separate. The corrected set is 30 Kafka, eight MongoDB and two PostgreSQL diagrams. Article-level pre.mermaid and img elements were counted, excluding interface icons and text drawings.

## Google Lens

I submitted 40 individual PNGs through Google Images and checked the Exact matches tab for each. The 38 previously listed Mermaid definitions and the booking SVG matched the prior hashes. The newly found chart was checked against its Markdown source. Mermaid 11.12.2 ran in Chromium with a 1100-pixel container. Sharp rasterized the SVG. Render hashes identify the inputs to this search. They may change with fonts or browser versions.

- 34 returned the explicit no-exact-matches message.
- Six returned candidate lists. The observed link counts describe loaded main-area anchors, not distinct images or confirmed matches. The review used candidate titles, topical filters, selected previews and selected source pages. It was not a manual inspection of every returned link. No temporary Google URLs or third-party images are stored.
- Kafka 009, 044 and 046 surfaced a Kafka compression diagram. The source branches on compression settings. The tutorial diagrams respectively cover partition choice, TLS verification and access checks. The product and flowchart styling alone do not demonstrate reuse. Kafka 011 concerns partition assignment, while the database candidate covers replication. Kafka 023 concerns valid offsets, unlike the statistical decision charts. MongoDB 39 concerns recovery of volumes, unlike the outbox ordering article.

No confirmed artwork or attribution discrepancy emerged. The six candidate lists are recorded as such, not as negative search results. The search engine may omit works, return different results later or group unrelated templates.

## External text

The first 34 rows of retries.csv revisit the earlier excluded URLs. Twelve returned 404, ten returned 403, six returned 503 and six supplied short shells of 2 to 10 words. Additional rows cover attempts to inspect candidate and substitute pages. An HTTP error here is not proof of a broken tutorial link. The registry references were already verified against the tagged content in the previous review.

sources.csv records 26 usable captures from direct responses or public indexed extracts. These include the Open University database development life cycle overview and 17 linked sections. This is related teaching material, not confirmation of the original OpenLearn URL. Coverage still excludes the original Oracle release 23 reference, the O'Neil textbook, full BigBench paper, original CMU and UNSW course resources, login-dependent material and other inaccessible originals. Prior alternate coverage remains documented in the earlier report. A capture hash may include retrieval headers. Search extracts can be partial.

Compared visible article text including code against the captures using lowercase Unicode letters and digits, splitting on punctuation and underscores and dropping URLs, retrieval markers and source line labels. Twelve distinct nine-token window and page pairs all involved web2. PostgreSQL 047 uses standard replication slot columns. Chapters 067 and 068 compute log distances using built-in functions, with different surrounding projections and checks. See the PostgreSQL 18 [slot view](https://www.postgresql.org/docs/18/view-pg-replication-slots.html) and [administration functions](https://www.postgresql.org/docs/18/functions-admin.html). No additional expressive passage was identified. This supplementary literal test does not detect all translations, paraphrases or rearranged logic.

## Evidence

- pages.csv records each live response hash and article counts. The URL hash identifies the local extraction key.
- lens.csv records each source, normalized definition or raw SVG hash, uploaded PNG hash, result and review note.
- retries.csv separates direct HTTP observations from the material actually compared in sources.csv.
- overlaps.csv identifies the 12 normalized windows by hash without reproducing external passages.
- SHA256SUMS.txt covers the report and ledgers.

Only the inventory required correction. No tutorial content, attribution records, branch rules or publication settings changed.
