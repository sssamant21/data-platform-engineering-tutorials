# Apache Kafka engineering · Edition 2

[Read the tutorial](https://sssamant21.github.io/data-platform-engineering-tutorials/kafka/) · [Start Chapter 001](edition-2/001-what-is-apache-kafka.md) · [All 120 chapters](edition-2/MASTER-TOC.md) · [Validation tracker](edition-2/VALIDATION.md)

Edition 2 is the only maintained Kafka course. It covers 20 parts, from event streaming fundamentals to production recovery decisions. The course remains a draft. Check each lab’s prerequisites and use isolated infrastructure with synthetic data.

## Returning from Edition 1

Edition 1 retired on December 28, 2026. Use the [migration table](edition-2/MIGRATION.md) to locate the corresponding topic. Chapter numbers and lab objectives changed between editions.

The [frozen course](https://github.com/sssamant21/data-platform-engineering-tutorials/tree/a006be2d09f38d74d5c96671f4ede480f5eeb4f6/kafka) preserves all 120 former chapters. Maintainers can retrieve the [test harness and fixtures](https://github.com/sssamant21/data-platform-engineering-tutorials/tree/a006be2d09f38d74d5c96671f4ede480f5eeb4f6/kafka/qa), [Kubernetes examples](https://github.com/sssamant21/data-platform-engineering-tutorials/tree/a006be2d09f38d74d5c96671f4ede480f5eeb4f6/kafka/kubernetes) and [workflow definitions](https://github.com/sssamant21/data-platform-engineering-tutorials/tree/a006be2d09f38d74d5c96671f4ede480f5eeb4f6/.github/workflows). Review dependencies, safety checks and acceptance criteria before reusing a lab. [Historical results](archive/README.md) apply only to the original exercises.

## Runtime checks

[Chapters 001–010 evidence and reproduction instructions](qa/foundations/README.md) cover the paper exercises, embedded examples and additional local Kafka scenarios. Students can still complete the first ten lessons without a broker.

[Chapters 011–020 evidence and lab instructions](qa/workspace/README.md) cover consumer groups, a disposable Kubernetes workspace, the Strimzi operator, keyed records, a clean rebuild and replication checks.

## Maintainer checks

Run these commands from the repository root with Python 3.13 and Bash.

```bash
python kafka/edition-2/check-edition.py
python -m unittest discover -s kafka/edition-2 -p 'test_*.py'
python kafka/edition-2/test-lag-health.py
python kafka/qa/build_chapter_certification.py
python kafka/qa/inventory_chapter_labs.py --root kafka/edition-2
```

The inventory reports coverage only. Runtime credit requires fresh evidence for the Edition 2 objective and source revision.
