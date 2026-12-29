# Quorum and placement review · December 29, 2026

Reviewed 60 numbered sections, eight worksheets, the CLI examples and the two read-only trace helpers. The [source ledger](../../edition-2/source-review.csv) covers 51 points across 49 chapter and reference pairs and 27 distinct destinations. The protocol proposals explain the design. Version-sensitive behavior was checked against the 4.1 operations guide and release source where linked.

| Chapter | Evidence and decision | Scope |
|---|---|---|
| 031 | The live dynamic quorum had three voters and a caught-up observer. Restarting 101 with 103 down would leave just one vote in the worksheet. | Discovery addresses do not confer voting rights. |
| 032 | Decoded a copy of a populated snapshot and found orders through the metadata shell. The worksheet applies offsets 120 through 123, leaving leader 201 and 48 hours. | The live restart used intact directories. No damaged metadata was restored. |
| 033 | Stopping the leader produced a new leader at a higher epoch. With a second voter stopped the create timed out and the orders write succeeded. | The leader check timer is not a failover deadline. Network splits were modeled. |
| 034 | After recovery all three voters reported zero lag. The worksheet rejected 11 invalid or changed directory mappings and accepted the same mapping in a different order. | Identity labels are synthetic. One zero-lag sample does not establish sustained health. |
| 035 | The live follower restart preserved its identity. Membership changed from three to four to three and the topic ID stayed stable. Adding 104 to three voters raises the majority to three. Removing the retired voter leaves three voters requiring two. | A displayed membership change alone cannot prove commitment. |
| 036 | The timed-out topic existed after recovery. The runner skipped a duplicate create, verified RF3, three partitions, minimum ISR two and full ISR, and obtained a partition 1 acknowledgement. | These results cannot date the commit of the original request. |
| 037 | The previous operator roll changed the pool, generated Pod and running Kafka request from 500m to 750m. Match generations within one object UID. | No induced pause or operator failure. |
| 038 | In the six-broker worksheet, zone A loss leaves two, one and one in-sync copies. The rack and spread fields passed offline schema checks. | The hosted job used server dry runs. No live three-zone deployment. |
| 039 | The earlier roll preserved PVC and PV identities. The worksheet rejects deleting a bound zonal claim to solve scheduling. | No actual volume deletion, reclamation or data restoration. |
| 040 | A request of 2,250m and 4,608 MiB leaves w4 short by 150m. The worksheet covers 2,304 combinations plus stale status and webhook cases. | The earlier single-Pod dry-run eviction was denied. No real drain or live Drain Cleaner test. |

## Reproduction

Use the [quorum runner instructions](../quorum/README.md). The [fresh Kafka output](quorum-live.txt) is separate from the earlier Kubernetes evidence. Run the revised worksheet checks with Python assertions enabled. The replacement test should exit with code 2.

```bash
python3 -I kafka/edition-2/check-quorum-placement.py
python3 kafka/edition-2/quorum-health.py replacement
```

Rechecked [job 162088048639](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/runs/52400687829/job/162088048639) against its logs and commit 0cf8b717a6a266d27a6aae35ab81ff8c15483c38. The placement script, setup helpers, KRaft manifest and both trace scripts matched the job revision. Its log confirms the rollout, dry runs, storage identity, PDB denial and cleanup. This pass did not provision another Kubernetes cluster.

For offline validation, merged each of the five YAML fragments in 037, 038 and 040 independently into its matching lab resource. Checked the result against the served and stored v1 OpenAPI schema for Kafka or KafkaNodePool from Strimzi 1.0.1 using jsonschema Draft4Validator. These are partial examples. The check does not run admission or validate cross-resource consistency.
