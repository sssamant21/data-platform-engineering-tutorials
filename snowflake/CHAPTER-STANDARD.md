# Snowflake Chapter Standard — Canonical Editorial and Implementation Guide

**Scope:** All 90 numbered Snowflake chapters. **Audience:** beginners through production DBRE/SRE and Data Engineering practitioners.

## Required chapter sections (in this order)

1. **Title, part, status, and goal** — one clear learning outcome and a truthful review status.
2. **Learning objectives and prerequisites** — assumed knowledge, role/privileges, Snowflake edition, account requirements, and potential charges.
3. **Concept and motivation** — define terminology in beginner-friendly language; explain the problem it solves, when to use it, and when not to.
4. **Architecture and implementation behavior** — describe the underlying Snowflake behavior, execution flow, trade-offs, and limitations; use a diagram when useful.
5. **Step-by-step implementation** — explain *why* each SQL command is used, expected behavior, object names, dependencies, and safe execution context.
6. **Worked practical scenario** — demonstrate a realistic data-engineering or DBRE/SRE workflow with input, actions, expected output, and interpretation.
7. **Validation and evidence** — include read-only verification queries, expected outcomes, and what would indicate failure; distinguish static review from executed tests.
8. **Production considerations** — least privilege, data protection, performance, workload isolation, cost, observability, failure modes, and change approval as relevant.
9. **Troubleshooting and rollback/cleanup** — diagnosis, safe recovery, and guarded cleanup. Never delete shared or production resources as a default lab step.
10. **Key takeaways and technical references (mandatory)** — summarize core decisions and provide topic-specific, working links to official Snowflake documentation, including the relevant SQL command references and operational/security guidance where applicable. A chapter without references does not pass editorial review.

## Editorial rules

- Define each new concept before using it. Explain both the *what* and *why*, not merely command syntax.
- Annotate SQL with preconditions, effects, expected results, and verification; prefer isolated `TUTORIAL_*` resources.
- Do not present `ACCOUNTADMIN`, production role changes, destructive DDL/DML, or expensive warehouse resizing as default executable steps.
- Identify edition-dependent, permission-dependent, asynchronous, and potentially billed features.
- Prefer idempotent or guarded examples where appropriate; do not imply that `IF NOT EXISTS` makes an unsafe operation safe.
- Use consistent headings, terminology, code fences (`sql`, `text`, `bash`), relative links, and official references.
- Distinguish **documentation canonical**, **SQL statically reviewed**, **lab executed**, and **production approved**. These are separate gates.
- Avoid duplicating entire adjacent chapters; introduce the concept and link to the deeper treatment.

## Review acceptance gates

- [ ] Concept is accurate, accessible, and sufficiently explained.
- [ ] Implementation is complete, with prerequisites, expected output, and validation.
- [ ] SQL is statically reviewed for Snowflake syntax and operational safety.
- [ ] Security, cost, performance, and rollback risks are explicitly handled.
- [ ] A **Technical References** section exists, with at least two topic-relevant official Snowflake documentation links (or a documented exception where fewer authoritative pages exist).
- [ ] Each reference supports a concept, SQL example, limitation, or operational recommendation actually discussed in the chapter.
- [ ] Reference URLs and local navigation are checked; broken, generic-only, or unrelated links are corrected.
- [ ] Lab execution status is explicitly stated; no unsupported execution claims.
- [ ] Chapter follows this standard without losing topic-specific depth.

**Current execution policy:** Live Snowflake lab execution is deferred. Static review does not constitute production certification.
