# Datastores Tutorials

Production-oriented tutorials, hands-on labs, runbooks, and practical use cases for datastore administrators, DBREs, SREs, developers, and application/data engineering teams.

**Author and Maintainer — Surendra Samant**

[Copyright and licensing](portal/COPYRIGHT.md) · [Third-party notices](THIRD-PARTY-LICENSES.md)

## Datastores

- **Elasticsearch** — administration, DBRE/SRE operations, mapping governance, query performance, troubleshooting, hands-on labs, runbooks, and production use cases.
- **MongoDB** — administration, operations, troubleshooting, labs, runbooks, and use cases.
- **Snowflake** — administration, security, performance, troubleshooting, labs, runbooks, and data-platform use cases.
- **PostgreSQL** — [100 chapters and labs](https://sssamant21.github.io/data-platform-engineering-tutorials/postgresql/) · [Source](postgresql/README.md).
- **[Kafka Edition 2](kafka/README.md)** — 120 chapters on event streaming, administration, reliability, troubleshooting and recovery.
- **Redis** — focused initially on caching architecture, operations, troubleshooting, labs, and caching use cases.
- **[Redis Enterprise](redis-enterprise/README.md)** — 80 chapters covering architecture, application patterns, operations, security and disaster recovery.

## Repository Philosophy

This repository is intentionally practice-first rather than book-first. Content should help engineers understand a concept, reproduce it in a lab, operate it safely, troubleshoot failures, and apply it to realistic production scenarios.

Each datastore area is organized around four primary content types:

1. **Tutorials** — concepts explained through practical examples.
2. **Hands-on Labs** — reproducible exercises and experiments.
3. **Runbooks** — production operational and troubleshooting procedures.
4. **Use Cases** — end-to-end implementation patterns and realistic scenarios.

## Initial Focus

The first learning track is **Elasticsearch for Administrator / DBRE / SRE**. Mapping and query performance are treated as core operational responsibilities because both directly affect cluster stability, resource consumption, scalability, and production reliability.

## Structure

```text
datastores-tutorials/
├── elasticsearch/
├── mongodb/
├── snowflake/
├── postgresql/
├── kafka/
├── redis/
├── redis-enterprise/
└── README.md
```

Each datastore directory will grow independently while following the same practical learning model.

## Content attribution and rights

See the [third-party references and rights register](THIRD-PARTY-LICENSES.md) and [publication content provenance audit](qa/evidence/2026-12-30-content-provenance/README.md) for source-specific licensing considerations, similarity-review coverage, corrections, and limitations. This is an educational collection; no blanket third-party rights or repository-wide license is granted by these documents.
