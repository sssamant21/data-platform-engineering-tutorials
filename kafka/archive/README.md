# Kafka Edition 1 archive

Edition 1 retired on December 28, 2026. Use [Edition 2](../edition-2/index.md) for new study and contributions. The [topic map](../edition-2/MIGRATION.md) links the former chapters to the maintained course.

## Preserved materials

- [Frozen source](https://github.com/sssamant21/data-platform-engineering-tutorials/tree/a006be2d09f38d74d5c96671f4ede480f5eeb4f6/kafka) includes the 120 chapters, Kubernetes examples, test fixtures, lab procedures, 35 numbered runners and the fixes from [PR #61](https://github.com/sssamant21/data-platform-engineering-tutorials/pull/61).
- [Archive branch](https://github.com/sssamant21/data-platform-engineering-tutorials/tree/archive/kafka-edition-1-20261228) retains the old layout. Read the [evidence index](https://github.com/sssamant21/data-platform-engineering-tutorials/blob/archive/kafka-edition-1-20261228/kafka/qa/retirement-evidence.csv) for run IDs, artifact digests, scoped outcomes and certification labels. GitHub-hosted artifacts have limited retention. Original bundles are preserved separately.
- The [initial run](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/runs/52379948591) exercised Edition 1 runners after a change to Edition 2. The [follow-up run](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/runs/52387581852) includes the corrected readiness, keyed-output and voter checks. Keep the initial failures alongside the later results.
- The [Chapter 002 gate](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/runs/52387862007) passed for ordering, offset recovery, rebalance and lag on a QA branch. Its four labs used revision `41e1f9d1`. No result transfers to the new curriculum.

## Reusing a lab

Match the objective to an Edition 2 lesson. Compare software versions, resource ownership, isolation, cleanup and expected outcomes before adapting a fixture. Use synthetic data in a disposable environment. Record a fresh run against the maintained lesson. Leave legacy triggers disabled.
