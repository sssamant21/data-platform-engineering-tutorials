# Diagram and external-source follow-up

1 January 2027 (New York). Reviewed reading sources at c794e407d89eb1c62346cd9c8f8d085b051be2a3 against the [prior inventory](../2027-01-01-external-source-review/). Checked Git blob identities for the 842 reading sources and eight supporting files, including the revised Kafka 053. The inventory is limited to the previously identified 38 Mermaid blocks and one linked SVG. It excludes text-only sketches and theme assets.

## Decision

No confirmed copying or missing credit emerged from the material compared. Keep the published diagrams and tutorial content unchanged. This sample does not establish authorship, exhaustive image discovery or rights clearance.

## Image search and review

All 39 public definitions matched their repository sources. live.csv compares the stripped UTF-8 Mermaid text extracted from each live page or the SVG bytes. K identifies Kafka chapters, M MongoDB chapters and PG the PostgreSQL clinic diagram.

Public image search supplied 233 previews from 193 distinct source page URLs for 39 topic queries. There were 208 distinct preview hashes. Source pages and queries are in candidates.csv. Duplicate previews remain in the search logs. No third-party images are redistributed. Each rendered diagram was a reverse image query against this local index. This did not search a web-wide reverse image service. A relevant image absent from the index cannot be detected.

Mermaid 11.12.2 rendered the source in Chromium at 1100 px container width. Sharp rasterized the SVG. For each of the 9,087 query and preview pairs, both images were flattened on white and resized to 64 by 64 grayscale. The first measure counts differing bits in the median-thresholded 8 by 8 low-frequency cosine coefficients excluding DC. Lower is closer. The second compares the correlation of gradient magnitudes pooled over 4 by 4 blocks. Higher is closer. See pairs.csv and matches.csv. Distances are ranking aids, not plagiarism probabilities. The smallest distance was 16 of 63 and the highest correlation was 0.5864.

I visually inspected the nearest previews under each measure across the full index and within each query topic. Some previews rank first more than once. Especially relevant comparisons include the following.

- Kafka 058 and K058_2 share a sequence diagram style. The public example labels lag intervals along three lifelines. The tutorial follows four participants through a failed indexing request and retry. Kafka 012 uses the same visual grammar for a separate broker exchange.
- Kafka 043 and K057_4 use stacked arrows and participant boxes. The tutorial includes a bootstrap service, metadata and a broker connection. The candidate differs in participants and flow.
- MongoDB 035 distinguishes two named routers and individual replica sets. The public architecture graphs group the replicas differently. MongoDB 038 uses state transitions and failure paths instead of a before-and-after distribution graphic.
- The clinic diagram pairs data and WAL buffers with their files below the booking request. The public architecture previews include other processes and different layouts.

## External text

access.csv lists the 34 previously excluded retrievals followed by 19 additional attempts. The first group includes research leads and alternate URLs, not 34 broken tutorial citations. Thirteen returned 404, seven 403, five 503 and one 522. Seven returned 200 and one 202 without sufficient comparison text. No link was removed based on those responses.

Two directly mapped Snowflake references were resolved. The Terraform Registry version list identifies version 2.25.0 as 121456. Its [document list](https://registry.terraform.io/v2/provider-versions/121456?include=provider-docs) maps the overview to 15241640 and warehouse to 15241912. Both registry content fields matched the upstream files used previously after trimming outer whitespace. The HTML shells alone require JavaScript.

SQL 118 remains edition-limited. Oracle's release 23 reference home could not be retrieved directly. The indexed SELECT, Nulls, NVL, ROWNUM and SYSDATE extracts led to release 26. They are useful for topic comparison but cannot verify the historical edition. No historical match is claimed.

comparison.csv lists the 19 usable captures from registry data, indexed Oracle extracts and alternative sources. This includes PDF text from Database Design, ARIES and Raft, PostgreSQL tutorial material and redis-py examples. Hashes identify the scan inputs, including extraction headers or whitespace. Original sources can change. The O'Neil companion page does not supply the missing book. The Redis hub does not replace course content. Full BigBench, CMU, UNSW, OpenLearn and Khan Academy materials were not recovered in this pass. Prior partial extracts remain partial.

The [earlier screening method](../2027-01-01-external-source-review/screen.py) was reapplied to the current 850 files with these inputs. findings.csv records all seven signals. Four are warehouse settings in Snowflake 42 and 44. Three are fragments of IDs in SQL validation records and the Kafka link inventory after number masking. No additional exercise or diagram match met the screen. Lexical screening can miss close paraphrases.
