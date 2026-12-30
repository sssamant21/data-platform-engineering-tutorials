# Apache Kafka engineering · Edition 2

[Read the tutorial](https://sssamant21.github.io/data-platform-engineering-tutorials/kafka/) · [Start Chapter 001](edition-2/001-what-is-apache-kafka.md) · [All 120 chapters](edition-2/MASTER-TOC.md) · [Validation tracker](edition-2/VALIDATION.md)

Edition 2 is the only maintained Kafka course. It covers 20 parts, from event streaming fundamentals to production recovery decisions. All 120 chapters are an educational release with documented validation limitations; this is not full runtime or production certification. Check each lab’s prerequisites and use isolated infrastructure with synthetic data.

## Returning from Edition 1

Edition 1 retired on December 28, 2026. Use the [migration table](edition-2/MIGRATION.md) to locate the corresponding topic. Chapter numbers and lab objectives changed between editions.

The [frozen course](https://github.com/sssamant21/data-platform-engineering-tutorials/tree/a006be2d09f38d74d5c96671f4ede480f5eeb4f6/kafka) preserves all 120 former chapters. Maintainers can retrieve the [test harness and fixtures](https://github.com/sssamant21/data-platform-engineering-tutorials/tree/a006be2d09f38d74d5c96671f4ede480f5eeb4f6/kafka/qa), [Kubernetes examples](https://github.com/sssamant21/data-platform-engineering-tutorials/tree/a006be2d09f38d74d5c96671f4ede480f5eeb4f6/kafka/kubernetes) and [workflow definitions](https://github.com/sssamant21/data-platform-engineering-tutorials/tree/a006be2d09f38d74d5c96671f4ede480f5eeb4f6/.github/workflows). Review dependencies, safety checks and acceptance criteria before reusing a lab. [Historical results](archive/README.md) apply only to the original exercises.

## Runtime checks

Each guide describes the checks performed and their limits. The inventory links each chapter to its batch. Full certification requires individual lab results.

| Chapters | Evidence and reproduction |
|---|---|
| 001–010 | [Foundations and replication](qa/foundations/README.md) |
| 011–020 | [Kubernetes and Strimzi](qa/workspace/README.md) |
| 021–030 | [Storage and delivery](qa/storage/README.md) |
| 031–040 | [Quorum and placement](qa/quorum/README.md) |
| 041–050 | [Maintenance and security](qa/delivery/README.md) |
| 051–060 | [Observability and capacity](qa/observability/README.md) |
| 061–070 | [Administration and incident triage](qa/admin/README.md) |
| 071–080 | [Recovery and Connect](qa/recovery/README.md) |
| 081–090 | [CDC and Streams](qa/streams/README.md) |
| 091–100 | [Automation and AWS models](qa/automation/README.md) |
| 101–110 | [Cloud migration and recovery](qa/cloud/README.md) |
| 111–120 | [Google Cloud models and capstone](qa/capstone/README.md) |

See the [publication assessment](qa/PUBLICATION.md) for combined website checks and outstanding certification work.

## Maintainer checks

Run these commands from the repository root with Python 3.13 and Bash.

```bash
python kafka/edition-2/check-edition.py
python -m unittest discover -s kafka/edition-2 -p 'test_*.py'
python kafka/edition-2/test-lag-health.py
python -B kafka/qa/build_chapter_certification.py
python -B kafka/qa/inventory_chapter_labs.py --root kafka/edition-2
python -B kafka/qa/test_inventory.py
```

The inventory reports coverage only. Runtime credit requires fresh evidence for the Edition 2 objective and source revision.
