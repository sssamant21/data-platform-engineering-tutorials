# Recovery and Kafka Connect · Chapters 071–080 · December 29, 2026

The [review ledger](../../edition-2/source-review.csv) maps 65 teaching points to all 47 chapter and reference pairs in this batch. The 35 distinct destinations include Kafka 4.1 documentation, Kafka 4.1.2 implementation details, Google SRE guidance, AWS recovery and experiment guidance, and SQLite conflict behavior. Each locator was checked in the cited text. Coverage counts references with at least one reviewed point. The numeric thresholds, approval roles and example timelines are local exercise decisions.

## What to check during recovery

| Chapter | Finding and evidence boundary |
| --- | --- |
| 071 | A missing e45 and a second e44 left the count at 45 and blocked closure. Validate IDs before checking uniqueness, then compare multiplicity and require current, consecutive windows. Check the durable effects separately. |
| 072 | The same authenticated identity lost access after removal of a group READ grant. Classic coordinator discovery can fail before JoinGroup. Retain both committed positions. The two gaps were 180 and 120 positions. The fixture independently checked the 300 IDs. |
| 073 | Tested 8,192 offline placement cases across two layouts, eight zone subsets and 512 stale replica masks. The live fixture uses the revised voter distribution for both topics. It isolates replica placement and cannot reproduce the original controller majority loss, DNS failures or capacity limits. |
| 074 | Four ordered records per partition established the synthetic boundaries. The weakest of three complete prefixes gives 90 seconds of exposure. Missing or inconsistent evidence leaves exposure unknown. This does not measure cross-region delay. |
| 075 | Compared the model with Kafka 4.1.2 OffsetSyncStore for 49 single-sync cases and 14 unavailable states. For the pinned translator, an older sync adds one to the mapped position. Both live checkpoints mapped 104 to 44. The previously advanced target stayed at 45. Inspect actual commits and reconcile e4 before deciding where to start. |
| 076 | Only east or west can own intake. The SQLite fixture now rejects a caller presenting the pause marker even with the current epoch. Admission and Kafka publication remain separate. Failback involved copying and comparing 12 records, then enabling east at epoch 3. |
| 077 | The normal model peaks at 62 before processing at second 31. Five-second observations peak at 60. Stop on assignment changes even if the same partition returns. Cleanup can resume only a still-paused, retained assignment. Callback tests simulate lost and revoked assignments. |
| 078 | Tested 2,048 combinations of evidence, consistency and activation gates. The worksheet processes offsets 41–44 inclusive. The separate Kafka fixture read 41–45 inclusive with different IDs. Reapplying the verified e12 repair produced one durable effect. |
| 079 | The FileStream task saved byte position 9. Its replacement repeated B4 and B5 and reached byte 24. Checked the offsets and status endpoints and the three compacted worker topics. Other connectors define their own source positions. |
| 080 | The file sink projected two event IDs and committed 2. A separate SQLite reader verified full-row equality and refused conflicting cents at offset 2. Ignoring a uniqueness error alone cannot prove payload equality. No database connector or distributed transaction was tested. |

## Reproduce

From the repository root use the [isolated lab instructions](../recovery/README.md) for dependencies and the four runtime commands. In the same environment set KAFKA_HOME to the extracted Kafka 4.1.2 directory and run these checks. The Java probe uses a test constructor and bypasses log startup. It checks the translation rule for a single sync per store. It does not exercise mapping eviction or concurrent updates.

```bash
python3 -I kafka/edition-2/check-recovery-connect.py
python3 -I kafka/qa/recovery/check-guards.py
python3 -I kafka/qa/sources/check-translation.py "$KAFKA_HOME"
python3 kafka/qa/sources/source_coverage.py
python3 kafka/edition-2/check-edition.py
python3 -B -m unittest discover -s kafka/edition-2 -p 'test_*.py'
```

The [sanitized observations](recovery-live.txt) distinguish live processes from simulated inputs. The replication process loaded the earlier admission helper before the pause guard was added. The new SQLite test exercises the updated helper through activation without starting Kafka. The game process loaded the updated cleanup logic. The mock tests cover changes of ownership during cleanup. Live rebalance races, independent infrastructure failure, external effects and production recovery objectives remain unverified.
