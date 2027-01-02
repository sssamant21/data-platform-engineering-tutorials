# Diagram review supplement

Reviewed against 73586520ff0b19a12ea1c76a85185f4559018bc0. This supplement extends the text screen in [the source review](README.md).

The inventory covers the 38 Mermaid blocks found in 842 reading files (30 Kafka and eight MongoDB) and the linked [PostgreSQL clinic SVG](../../../postgresql/diagrams/booking-architecture.svg). I inspected diagram definitions and compared selected structures with twelve upstream PNGs and two public architecture previews. I rendered the clinic SVG. The Mermaid check used labels and graph structure, without rendering every chart. The external sample is targeted. No tutorial artwork was uploaded to a reverse image service. Plain text drawings, every possible external work and historical design provenance remain outside this visual comparison.

## Findings

- Kafka 008 and 011. The Apache examples show indexed log rows and a two-server consumer assignment. Here the event chain includes a repeated event and the six partitions feed two differently staffed groups. The common partition concept does not establish reuse of the layout.
- Kafka 016 and 017. The Strimzi resource, controller and topic relationship also appears here. The tutorial adds a dual-role node pool, volume size and service port, then traces individual keyed records to a console reader. The sample does not show the same combined graph.
- Kafka 047, 057 and 079. The examples follow a failed delivery into repair, an offset skipped after restart and two source tasks across workers. The upstream examples describe component placement and an offset gap. The failure sequences and identifiers differ.
- MongoDB 33 and 35. Drivers, routers, metadata and shard replica sets are common architecture elements. The tutorial contrasts a routing sketch with a two-router lab naming each replica set. The upstream deployment illustration uses a repeated primary and secondary hierarchy. No copied embedded asset was identified.
- PostgreSQL. The [Ramotion overview](https://www.ramotion.com/blog/what-is-postgresql/) and [storage-engine illustration](https://dev.to/priteshsurana/postgresql-internals-inside-the-storage-engine-1bhm) share buffer and file concepts. The latter also places shared memory above storage. The clinic drawing separates the request and return arrows, uses a slot and visitor example and aligns each buffer with its files. The public previews show additional processes or storage paths. The clinic SVG uses native shapes and text. Git blob 1edfc4c20d7e5ce4db260b642e8bb0dfba2347cf.
- Other definitions include decision trees, event sequences and state transitions. No additional distinctive shared artwork or attribution omission was established in this sample. No diagram edit recommended. This finding cannot establish originality or clear third-party rights.

## Upstream images inspected

The Git blob IDs below matched the downloaded PNGs. The public previews above were reviewed separately.

- [apache/kafka / consumer-groups.png](https://github.com/apache/kafka/blob/c82fd9b934b4c1e6fa799e3f1dcc8f08d997740c/docs/images/consumer-groups.png) · 16fe2936cbc7195d3b32b506005e10c563472c6c
- [apache/kafka / producer_consumer.png](https://github.com/apache/kafka/blob/c82fd9b934b4c1e6fa799e3f1dcc8f08d997740c/docs/images/producer_consumer.png) · 4b10cc95dd51fa80945e3a2f6f12283b351537cd
- [apache/kafka / log_anatomy.png](https://github.com/apache/kafka/blob/c82fd9b934b4c1e6fa799e3f1dcc8f08d997740c/docs/images/log_anatomy.png) · a649499926e5dc88cb662bf6691c4b5880719e6b
- [apache/kafka / log_consumer.png](https://github.com/apache/kafka/blob/c82fd9b934b4c1e6fa799e3f1dcc8f08d997740c/docs/images/log_consumer.png) · fbc45f20601a4785f067f759e2578c8dfb86e9e5
- [strimzi/strimzi-kafka-operator / cluster-operator.png](https://github.com/strimzi/strimzi-kafka-operator/blob/3a76d996c53f763e9254623888011b3c60001ee5/documentation/shared/images/cluster-operator.png) · 17c29f241c68399747e259122e5386d8a1489ac8
- [strimzi/strimzi-kafka-operator / topic-operator.png](https://github.com/strimzi/strimzi-kafka-operator/blob/3a76d996c53f763e9254623888011b3c60001ee5/documentation/shared/images/topic-operator.png) · e079eac015d27ae5b3eefceb59f81b05ab853505
- [strimzi/strimzi-kafka-operator / kafka-concepts-partitions.png](https://github.com/strimzi/strimzi-kafka-operator/blob/3a76d996c53f763e9254623888011b3c60001ee5/documentation/shared/images/overview/kafka-concepts-partitions.png) · 5b0c63aa5e4d220f90d231c6be76608a24222ac7
- [strimzi/strimzi-kafka-operator / kafka-concepts-producer-consumer.png](https://github.com/strimzi/strimzi-kafka-operator/blob/3a76d996c53f763e9254623888011b3c60001ee5/documentation/shared/images/overview/kafka-concepts-producer-consumer.png) · 6651cdadfdad6beb9288818b6b846089b65f26df
- [strimzi/strimzi-kafka-operator / kafka-concepts-sink-connector.png](https://github.com/strimzi/strimzi-kafka-operator/blob/3a76d996c53f763e9254623888011b3c60001ee5/documentation/shared/images/overview/kafka-concepts-sink-connector.png) · 58d9831a5f0382629257cce1cb033fcb3423baa4
- [strimzi/strimzi-kafka-operator / operators.png](https://github.com/strimzi/strimzi-kafka-operator/blob/3a76d996c53f763e9254623888011b3c60001ee5/documentation/shared/images/operators.png) · 04d9044e0935266edf57f0b115451cdeb279ea56
- [strimzi/strimzi-kafka-operator / consumer-lag.png](https://github.com/strimzi/strimzi-kafka-operator/blob/3a76d996c53f763e9254623888011b3c60001ee5/documentation/shared/images/consumer-lag.png) · 425f2fc3d8031653d433c1ccd65ba0f8c930bcf7
- [mongodb/docs / sharded-cluster-production-architecture.png](https://github.com/mongodb/docs/blob/97efeb026abccee7ff0b985f9451a26f4924dfab/content/manual/v8.0/source/images/sharded-cluster-production-architecture.png) · 9c8d31a84544ff77767eddddeedfb9d25fdfa26e

## Mermaid inventory

Hashes cover the UTF-8 characters after the opening mermaid marker up to the closing fence, including boundary newlines. Links 001 through 087 are Kafka. Two-digit links are MongoDB.

| Chapter | Form | SHA-256 |
|---|---|---|
| [001](../../../kafka/edition-2/001-what-is-apache-kafka.md) | flowchart TD | 4ada0a14607eb0e2499a654dade833c91d69a4d19ccbda3df41aa0485c3bc575 |
| [002](../../../kafka/edition-2/002-when-a-business-event-becomes-a-record.md) | flowchart TD | 5143da622d3f7372142012b155979d0ff089dfb3aa81ddb1718ce289d98455f4 |
| [003](../../../kafka/edition-2/003-requests-queues-and-replayable-logs.md) | flowchart TD | 3fffb59e785f02893f21eed559dbb2335bf08a29c1a61963263a60b5c3f10090 |
| [005](../../../kafka/edition-2/005-partial-failures-time-and-event-ordering.md) | flowchart TD | 3a556ca1f5bcf629ebf2771e76f3d0495f9d0407796ac985a06fee6604bf3f9b |
| [006](../../../kafka/edition-2/006-design-an-order-event-stream.md) | flowchart TD | 4c3a92e627e62f62471777d94e50b2b5ea2114ff7338943a7c7ce462a8d97f49 |
| [007](../../../kafka/edition-2/007-clusters-brokers-and-client-discovery.md) | sequenceDiagram | 756b0a75f64bad7f497e429234ec455bd453171e72c7b41cf6eb11c8b7d6b4cd |
| [008](../../../kafka/edition-2/008-topics-partitions-and-offsets.md) | flowchart TD | 782409559f15599f016ee435f4856487c6cda09fbe9f183b28ba308f91758666 |
| [009](../../../kafka/edition-2/009-keys-and-partition-selection.md) | flowchart TD | 54559392bae62e550e11784b4eca4583de9eaa529407a07be2ee0d7a079e542e |
| [010](../../../kafka/edition-2/010-partition-leaders-followers-and-replication.md) | sequenceDiagram | acd11089b1db57990fed18866869e4072a48c5f57d5ebc80304a1a96d0b52c36 |
| [011](../../../kafka/edition-2/011-consumer-groups-and-independent-replay.md) | flowchart TD | 4f068444bf4994415fee57d9306117a99b0e41ef82943f5835f0d8b45d480f01 |
| [012](../../../kafka/edition-2/012-read-a-kafka-metadata-snapshot.md) | sequenceDiagram | acfc5b943b01bd2599f4e486b4e4b2035b95140918eeb6a98d77d58b4d9d99b7 |
| [013](../../../kafka/edition-2/013-build-a-disposable-kubernetes-workspace.md) | flowchart TD | 28fc0b715369ef0d8abf9381ff1128595c88347f5bcf301b7ce45e6b03b64ee1 |
| [015](../../../kafka/edition-2/015-install-the-strimzi-cluster-operator.md) | flowchart TD | 39c724e6b6859fd92b49949e94abbc5e0a48256a6feb112a998e2ff649018f43 |
| [016](../../../kafka/edition-2/016-bootstrap-a-kraft-cluster.md) | flowchart TD | 6c52ac3e2e9a69992dbc3530c0faa3178537e2a2618e818e4e7d3bc92073580c |
| [017](../../../kafka/edition-2/017-create-a-topic-and-exchange-keyed-events.md) | flowchart TD | 5e5e1ea3df60d0cb53d9285e4ee2ff3a6ebbbad7c79152f3c006d8198661968f |
| [023](../../../kafka/edition-2/023-tiered-storage-and-remote-reads.md) | flowchart TD | 2d20f0e0ec750120655f202ebd48a946e492611e49b2a186e3b8c7a75a986f8d |
| [025](../../../kafka/edition-2/025-producer-buffers-batching-and-acknowledgements.md) | flowchart TD | df9999bfbd347c216136c75957f1ad6a07c73bc6fb636b50b7fcb6d6956dd5ad |
| [029](../../../kafka/edition-2/029-transactions-and-external-side-effects.md) | flowchart TD | 34dc573599ce737f210c9fc3988c878bb42b4c202bd89a6f29dc93776273e4a9 |
| [037](../../../kafka/edition-2/037-reconciliation-and-resource-ownership.md) | flowchart TD | 75eca5553406c8ea311e9891cc74943da57359863306f8de3c278b36a5b7a117 |
| [043](../../../kafka/edition-2/043-listeners-dns-and-network-policies.md) | sequenceDiagram | 750d906ad126c91963ac25be523423d6960c5acde52a5db003bbb1e5d70a52e2 |
| [044](../../../kafka/edition-2/044-tls-trust-identity-and-certificate-rotation.md) | flowchart TD | f1769d9e671aa64d31e34817763bc1a563c84141b82a8147288d387abcb0c7d5 |
| [045](../../../kafka/edition-2/045-sasl-scram-and-oauth.md) | sequenceDiagram | 8721efff1674de61805597dc5731af534bb363b648b1ee6c2355ae14dc82466f |
| [046](../../../kafka/edition-2/046-acls-and-tenant-isolation.md) | flowchart TD | 83d044212907acafaafdaca995b412f3a7d4ddbd44b3e06507443fa8ceaff392 |
| [047](../../../kafka/edition-2/047-privacy-retention-and-audit-evidence.md) | flowchart TD | 64d0b2cfd382e6746cea061367f6071f69fff62175c9bf9a3349de8c22d707b3 |
| [050](../../../kafka/edition-2/050-producer-batching-and-compression.md) | flowchart TD | 79459c0e6dbf5d92085a159cefdc13baf941c237f3934f99e2b55e7a78ac7690 |
| [055](../../../kafka/edition-2/055-jmx-prometheus-and-metric-collection.md) | flowchart TD | 0dc7ad3d2c16f1d48f02a7cf2bbbc1b5844af1a0f56cd074aea57579180d2107 |
| [057](../../../kafka/edition-2/057-client-lag-and-event-freshness.md) | flowchart TD | ca5e93401647783d16f45adb7db34f1fbeac4e98bc18d7254b434e477e4bd9fd |
| [058](../../../kafka/edition-2/058-logs-traces-and-opentelemetry.md) | sequenceDiagram | d22c3e442faa77de6cca7fb25ea7218036a2c1927e4a78313e59cb7e27a428a9 |
| [079](../../../kafka/edition-2/079-workers-tasks-and-internal-topics.md) | flowchart TD | 997d30dcfef6f400d18a1e138d8e7a6ec57fdf515e4bca430ad05c450ab3de4e |
| [087](../../../kafka/edition-2/087-streams-topologies-and-repartitioning.md) | flowchart TD | a8247d024cd96e74eb3e3f0ef898612df6ab37fdd454998d82c95a43edf0c7b6 |
| [33](../../../mongodb-enterprise/33-sharded-cluster-architecture.md) | flowchart TD | ed429b018eb919765e2eda05dc87be792bf397339819ec387f7cb26d5b8fb604 |
| [35](../../../mongodb-enterprise/35-build-a-sharded-lab-cluster.md) | flowchart TD | 45b7d2a8da539cc36c25996a5faba276ad946463baeb5ce4da902c17eef26ad2 |
| [38](../../../mongodb-enterprise/38-resharding-and-shard-key-refinement.md) | stateDiagram-v2 | 091694cf052fc3fc7229a60ecd4c596bc2595b2fd80ee568773bc6fb6f1c6419 |
| [39](../../../mongodb-enterprise/39-sharded-cluster-administration-and-recovery.md) | flowchart TD | 04dbb025520d3d0e3dd029edceb6dee5b7ff681e3aab3f6cff5a5e82ee5e3860 |
| [49](../../../mongodb-enterprise/49-backup-architecture-rpo-and-rto.md) | flowchart TD | c5445100efab307a4e0514b7cee92b6c1b2ad6acc4ca9214ca11f42f2b753235 |
| [57](../../../mongodb-enterprise/57-ops-manager-architecture-and-prerequisites.md) | flowchart TD | 547e50d84739eb27931aaa5fa7d4207bdb179488e8feb860770f6eaa925cb141 |
| [58](../../../mongodb-enterprise/58-ops-manager-automation-monitoring-and-agents.md) | flowchart TD | 706c41ba16188e38aab0f25d689645484f600464c91d8a92003f5aafedfc1047 |
| [60](../../../mongodb-enterprise/60-kubernetes-operator-compatibility-and-deployment.md) | flowchart TD | c4eea5f74559bc7a0c1b794f4296c2be88e3e5cf1eabda854ed950e9acd72504 |
