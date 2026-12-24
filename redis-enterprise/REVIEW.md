# Redis Enterprise repository audit

[Start here](README.md) · [Curriculum](MASTER-LAYOUT.md) · [Status](STATUS.md)

The 2026-12-23 audit covers the Redis Enterprise track in PR #52. It follows the chapter reviews through commit `13e22d5`. Previous notes used retired chapter names and described an earlier 36-tutorial sequence.

## What changed

| Finding | Resolution |
| --- | --- |
| The master layout listed titles without links. Some chapter headers used different part numbers. | Linked the exact filenames and aligned chapter titles, status and all 13 part assignments with the curriculum. |
| 26 chapters lacked a link to the preceding chapter and nine lacked a link to the following chapter. | Added a navigation row to every chapter and linked plain-text next-chapter headings. |
| Several subjects recur at different depths. | Added paired reading guidance for 11 and 19 (TTL), 13 and 20 (invalidation), and 21 and 27 (batching). |
| The old validator attempted to load a retired Chapter 06 file. | Updated it to audit the current inventory and optionally execute the Chapter 12 in-memory simulation. |
| Some warnings displayed whole-database flush commands as copyable examples. | Moved the warnings into prose. Review target identity and ownership before any cleanup. |

## Verification record

- Verified 80 sequential chapter files, 8,445 numbered sections, all master entries, both directions of adjacent navigation and the local section links. Checked that each chapter has references.
- Compiled 127 Python examples, checked 409 Bash blocks with Bash syntax mode, and parsed 20 JSON and 12 YAML blocks. Syntax checks cannot establish runtime behavior.
- Ran the Chapter 12 offline lab, including the eight-worker burst, source coalescing, failed reads and writes, malformed cache entries and invalidation failure.
- Checked 1,377 external references across all 80 chapters on 2026-12-23. Four Redis FAQs returned gateway errors. Chapters 05, 07 and 08 now cite the corresponding Redis documentation directly. Chapters 15, 45 and 46 use current Microsoft, AWS, Redis and Google Cloud URLs. After consolidating duplicates, 1,371 links point to 427 distinct destinations. This check covered destination availability and the SQLite section anchor. It did not reassess every technical claim.
- Built a strict Material for MkDocs preview with 80 chapters and four guide pages. Checked rendered local links and anchors separately from the Markdown checks.

## Reproduce locally

From the repository root, use Python 3.12. The basic audit needs only the standard library. The extended checks require Bash and PyYAML. The optional cache lab executes code extracted from a trusted checkout. It uses an in-memory model.

```bash
python redis-enterprise/tools/validate_tutorials.py
python redis-enterprise/tools/validate_tutorials.py --extended --cache-lab
```

For the preview, install mkdocs-material==9.6.23 in an isolated environment. Choose a new output directory outside the track. The preview nests headings below each chapter title and leaves source files unchanged.

```bash
python redis-enterprise/tools/build_preview.py redis-preview
python -m http.server 8000 --bind 127.0.0.1 --directory redis-preview
```

## Release decision

**Approved for educational publication.** The shared Pages workflow builds Redis Enterprise in its own directory alongside SQL, PostgreSQL, MongoDB and Snowflake. It checks the Redis homepage, curriculum and all 80 chapter routes before uploading the shared site. See the [deployment history](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/workflows/sql-tutorials-pages.yml) for the outcome of each release. Production acceptance remains service-specific.

Live Redis Software, client authentication, Operator reconciliation, fault injection, failover, restore, workload and regional recovery tests remain separate. This audit did not execute PowerShell, Lua, Redis commands or PromQL against live services. Use Chapter 80 to track evidence for a specific deployment.
