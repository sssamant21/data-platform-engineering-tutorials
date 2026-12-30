# Edition 2 validation tracker

[Master contents](MASTER-TOC.md) · [Curriculum design](CURRICULUM.md)

## Educational release status · December 30, 2026

All 120 chapters of Edition 2 are approved for educational publication with the documented limitations. Edition 1 remains retired. Educational release status does not certify the examples for production, and it supersedes the draft designation in the historical publication assessments below.

Individual runtime certification remains open for all 120 chapters despite scoped review and batch evidence. Pending work includes live managed-cloud identity, networking and service limits; sustained peak and full replay; CDC failure and supported upgrades; regional fencing, failover and failback; native Windows and WSL; and independent technical review. Chapter 050 still needs a valid benchmark window and Chapter 101 a fresh MirrorMaker 2 recovery exercise. Chapter 120 retains the modeled **HOLD production traffic** decision. Use isolated environments and synthetic data, confirm cost limits, and review lab prerequisites and cleanup instructions.

## Maintenance status · December 28, 2026

Edition 2 is the only maintained Kafka tutorial. The [migration table](MIGRATION.md) connects former chapters to current topics. Static checks and the lab inventory now cover only these 120 chapters. Edition 1 results remain archived separately. All 120 chapters have scoped review. Full individual runtime certification remains open for all 120.

## Reference review · December 29, 2026

The source-review.csv ledger now maps 1263 points across 120 chapters to 313 distinct sources. The review covers all 647 distinct chapter and URL pairs. Other claims remain open, including additional claims that share a mapped reference. The offline Kafka 4.1.2 configuration check parsed all 12 properties fragments across nine chapters. Reproduction steps and limitations are in kafka/qa/sources/README.md in the repository.

The release review distinguishes historical runs from current results. Chapter 050 needs a valid benchmark window. Chapter 101 needs a repeat of the MirrorMaker 2 recovery exercise. Chapter 120 remains on HOLD for production traffic.

The final cross-chapter pass checks client defaults, retention, scheduling, storage and recovery settings. The rendered preview checks code text and table structure against the source. See kafka/qa/PUBLICATION-65.md for the review scope and open checks.

Chapters 111–120 have 115 mapped points across all 48 chapter and reference pairs. Reviewed managed Kafka identity, resize limits, monitoring, CDC and upgrade safety. Local broker recovery and replay passed. See kafka/qa/sources/capstone-followup.md for the scope of the production hold and outstanding tests.

Chapters 101–110 have 131 mapped points across 65 chapter and reference pairs. Updated AKS storage guidance, access decisions, Java idle checks, Azure metric handling, Standard tier limits and Google Cloud broker and endpoint capacity planning. See kafka/qa/sources/cloud-followup.md for local tests, historical evidence and outstanding provider checks.

Chapters 091–100 have 118 mapped points across all 59 chapter and reference pairs. The exercises now cross-check reported lag, release identity, Pod Identity bindings and fractional CloudWatch observations. See kafka/qa/sources/automation-followup.md for local tests, simulated AWS evidence and hosted limitations.

Chapters 081–090 have 115 mapped points across all 50 chapter and reference pairs. The review covers PostgreSQL slot observations, binary schema checks, sink error handling, window boundaries and recovery. The CDC model rejects invalid receipts and the recovery exercise checks its source against a fixed manifest. See kafka/qa/sources/streams-followup.md for the new tests and limitations.

Chapters 071–080 have 100 mapped points across all 47 chapter and reference pairs. Updated the regional admission and consumer cleanup checks, separated the replay boundaries and distinguished sampled backlog from the pre-processing peak. The follow-up checks mapping history, complete failback ranges and malformed outcome reports. See kafka/qa/sources/recovery-followup.md for results and limits.

Chapters 061–070 have 109 mapped points across all 55 chapter and reference pairs. The restore test now checks the export against independent expectations. A successful producer rollback leaves unresolved trial outcomes on hold. The restore runner compares both source IDs with the backup session. See kafka/qa/sources/administration-followup.md for the upgrade, recovery and incident evidence.

Chapters 051–060 have 106 mapped points across all 55 chapter and reference pairs. The consumer lab now reports generator delay. The alert examples distinguish missing reconciliation evidence from recovery. The follow-up checks consistent event identity and alert inputs. See kafka/qa/sources/observability-followup.md for scope and results.

Chapters 041–050 have 91 mapped points across all 55 chapter and reference pairs. A fresh post-retirement Red write was acknowledged and consumed at offset 14. Full session closure remains open. The benchmark reports timing decisions for baseline, gzip and rollback. See kafka/qa/sources/delivery-followup.md for the current review, local and hosted results and remaining limits.

Chapters 031–040 have 89 mapped points across all 49 chapter and reference pairs. The quorum worksheet now checks the mapping between voter and directory identities. The Kafka tests ran locally. The Kubernetes evidence comes from an earlier hosted job and offline schema checks. The revised trace checks passed 13 simulated cases. See kafka/qa/sources/quorum-followup.md.

Chapters 021–030 have 92 mapped points covering all 44 chapter and reference pairs. Local Kafka 4.1.2 tests exercised segment deletion, compaction, remote fetches, retries, group recovery and transactions. The SQLite worker passed eight checkpoint refusal tests and 50 ledger recovery cases. See kafka/qa/sources/storage-followup.md for evidence and limitations.

Chapters 011–020 have 106 mapped points covering all 71 chapter and reference pairs. A fresh local Kafka 4.1.2 run passed. The two Kubernetes builds were verified from the earlier artifact. New Chapter 018 evidence checks ran with mocked API responses. The follow-up tests the pre-send topic identity and ISR checks against recorded and simulated responses. See kafka/qa/sources/workspace-followup.md.

The follow-up review of Chapters 001–010 covers event contracts, replay checkpoints, snapshot validation and replica thresholds. See kafka/qa/sources/foundation-followup.md for example boundaries and evidence.

Chapters 001–010 now have 91 mapped points covering all 49 chapter and reference pairs. The review included the 60 numbered sections, worked examples and answer keys. The Linux exercises use a local Kafka cluster and simulated application dependencies. See kafka/qa/sources/foundations.md for test boundaries and results.

Corrected the Connect retry calculation in Chapter 082, clarified dry-run and classic group permissions in Chapters 095 and 111, and separated broker CPU metrics, billing and quota units in Chapter 113.

## Historical publication assessment · Draft PR #63

The shared Pages build includes Kafka at the existing course route. The proposed update is suitable for educational draft review. Merge, deployment and live verification of this revision are pending. The Chapter 120 production exercise remains on HOLD.

- **Curriculum.** Twenty parts contain 120 chapters and 645 timed sections. The complete route takes 123 hours 30 minutes. Choosing one cloud track takes 111 hours 30 minutes. The Kubernetes baseline uses Kafka 4.1.2 and Strimzi 1.0.1. Chapter 064 deliberately tests an upgrade, and the Chapter 094 resource example uses a separate simulated version.
- **Evidence.** The [twelve batch guides](https://github.com/sssamant21/data-platform-engineering-tutorials/tree/20c006bcc1f73643b749c95b8cb1916f5014a280/kafka/qa) separate live experiments, local substitutes and modeled inputs. The inventory counts 413 fenced blocks in chapter files. The two workspace deletion examples in Chapters 013 and 018 require the disposable cluster identity checks in the workspace helper.
- **Remaining work.** Before claiming full operational coverage, map individual lab IDs to reproducible results, exercise managed cloud identities and networks, repeat full-scale peak and replay tests, and verify regional failover and failback. Windows and WSL testing, independent review and a new external destination sweep remain open.

The historical entries below describe the revisions tested at the time of each review. Their PR and publication statuses apply to those revisions only.

## Runtime checks for 111–120 · December 28, 2026

All 120 chapters have now had a scoped runtime review. Full infrastructure certification remains open. See `kafka/qa/capstone/README.md` and `kafka/qa/capstone/results.txt`. Curriculum QA now includes the six capstone regressions.

- **111–114.** A restricted TLS client read by direct assignment but could not join the group. Replayed 36,000 numbered records and verified consumer restart. During one broker outage, the observed ISR left all twelve partitions vulnerable to loss of either remaining replica zone. Google Cloud capacity, cost and permissions remain modeled.
- **115–116.** The [Strimzi run](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/runs/52433446725) used a smaller pool footprint on one kind node. Replaced one pod and recovered all twelve partitions with full ISR and unchanged PVC identities.
- **117.** [Initial diagnosis](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/runs/52433785334) identified three Debezium context headers outside the contract. The connector now removes those exact names. In the [corrected test](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/runs/52434013842), three source IDs reconciled to 6,000 cents and a second bounded read added no effects. The CDC test used a separate single broker.
- **118–120.** HOLD production traffic. The simulated 40-second outstanding age exceeded 30 seconds despite a 250 ms p95. The proposed 5,000 shared events/s left a modeled deficit of 180,000 events at one hour. A local broker restart cannot verify regional recovery.

Open work includes Google Cloud IAM, managed Kafka, network and quota checks, real pricing and monitoring, end-to-end TLS for CDC, sustained peak and timed full replay, binary upgrade, fencing, regional recovery and failback. The isolated tests do not grant production or publication approval.

## Runtime checks for 101–110 · December 28, 2026

See `kafka/qa/cloud/README.md` and `kafka/qa/cloud/results.txt` for commands and evidence. Curriculum QA now includes the eleven offline chapter tests.

- **101–102.** Local MirrorMaker 2 translated 104 to 44, preserved a later target position and supported resume through 46 after source loss. An actual ISR reduction triggered the AWS worksheet hold.
- **103–104.** Copied six events between twelve-partition Kafka topics. The [hosted Kubernetes rehearsal](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/runs/52428299515) blocked incompatible placement and recovered the same volume marker on the original worker.
- **105–108.** Verified read access and write denial twice over TLS, ran two Java fixture logins, reconciled two readers through 2,000 IDs and rejected five invalid metric inputs. Resumed two missing source writes and one missing SQLite effect. A retry inserted zero effects.
- **109–110.** Applied measured ISR membership to both handoff models. Used actual leaders and a substituted closed port in a nine-path TCP matrix. Three consumer groups verified twelve outage writes after recovery.

These are local and hosted lab results. Cloud infrastructure, managed replication and failback, real identity federation, provider networking and storage, monitored service limits, pricing and timed regional objectives remain open.

## Runtime checks for 091–100 · December 28, 2026

See [reproduction steps](https://github.com/sssamant21/data-platform-engineering-tutorials/blob/6f8afe63f6bcd114acba250c987b282d3f79a2c5/kafka/qa/automation/README.md) and [recorded observations](https://github.com/sssamant21/data-platform-engineering-tutorials/blob/6f8afe63f6bcd114acba250c987b282d3f79a2c5/kafka/qa/automation/results.txt). The ten offline tests now run in curriculum QA. The hosted and local experiments are separate runs.

- **091–092.** Four scheduled samples on Kafka 4.1.2 returned OK, REVIEW, REVIEW and OK at maximum gaps of 20, 190, 100 and 99. A restricted observer matched the CLI. Group positions stayed unchanged during each check. An ungranted group and unavailable endpoint both failed.
- **093.** The [hosted Terraform run](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/runs/52425653733) blocked a competing plan, retained identity through an address move and flagged two replacement orders and competing ownership. This used a real local provider with a file stand-in for EBS.
- **094–096.** The [hosted Argo CD and Strimzi run](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/runs/52426270632) verified four revisions on an empty replicated topic. Partitions grew from six to twelve. The policy rejected one hour of retention while server dry run accepted the lab equivalent. After controlled injection, a targeted revert restored 48 hours while retaining the topic identity and unrelated handoff. The first attempt stopped before sync because the Argo CD core server secret was missing. The successful run generated it during bootstrap.
- **096.** A separate Kafka run recovered 6,000 unique records from twelve partitions. After deliberate truncation, the decision escalated the unavailable range [1,000, 1,250) on partition 4. This tests replay boundaries with synthetic release inputs.
- **097–098.** Following one broker stop, writes with all acknowledgements succeeded at minimum ISR two and failed at three. Verified fresh group delivery, commit 2, TLS name checks and full ISR recovery on loopback.
- **097–100.** Exercised the CLI against two synthetic pages and used AWS service models for EKS identity, subnet checks, private IAM endpoint selection, MSK creation and a three-to-six expansion request. The model required 660 and 811 GiB per broker at 48 and 60 hours. Fifteen simulated metric series identified broker 2 at 74% CPU versus 47.3% fleet mean. Four invalid series cases failed closed. The worksheet subtotal of 657 USD uses fictional rates.

Open work includes production scheduling and notifications, remote Terraform state, EBS, end-to-end canary outcomes, timed retention expiry, AWS account and role checks, EKS and MSK deployment, VPC paths, zone loss, CloudWatch delivery, real scaling, reassignment and billing. No cloud infrastructure was provisioned by these AWS checks.

## Runtime checks for 081–090 · December 28, 2026

See `kafka/qa/streams/README.md` and `kafka/qa/streams/results.txt` for reproduction, scope and measured results. The [hosted probes](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/runs/52424122971) use separate CDC and registry environments. The local lab uses three combined Kafka 4.1.2 nodes. Curriculum QA now runs the twelve offline tests.

- **081–084.** Captured two PostgreSQL snapshot rows, stopped Debezium, excluded a rolled-back update and recovered all four committed changes on resume. Inspected the slot in all three phases. Reconciled the SQLite destination and confirmed a fresh insert at 6 and commit 7. Separately paused a Connect sink, verified 26,399 projected IDs and inspected one DLQ record from a 26,400-record burst. WAL loss, timed throughput, remote sink refusal and retry exhaustion remain open.
- **085–086.** Schema Registry 8.1.0 accepted the optional coupon only under backward-transitive compatibility among the three tested policies. Required coupon failed all three. The old validator rejected offset 101 in a live v1/v2/v1 replay. Returning to v1 did not remove the need for v2 readers.
- **087–088.** Two input partitions converged through the named repartition topic. A repeated order increased Ada from 3 to 4. The timed topology returned windows of 3,700 and 1,400 cents, two symmetric matches and one after-only match.
- **089–090.** A separate isolation check hid an aborted value. Interrupted processing at the fifth record. The replacement restored four updates from the changelog and advanced the committed position from 4 to 6. Both boundaries matched independent SQL by customer. Multi-host migration, external notifications, production certification and publishing remain open.

## Runtime checks for 071–080 · December 28, 2026

See `kafka/qa/recovery/README.md` for reproduction and `kafka/qa/recovery/results.txt` for evidence. The [three hosted jobs](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/runs/52411525362) used separate Linux runners. The replication lab used two Kafka clusters on one host. The ten offline tests now run in curriculum QA.

- **071–072.** Held an equal-count report with one missing and one repeated ID. Reproduced group denial over TLS and SCRAM by removing a literal READ grant. Restored the grant and verified both members, all 300 pending IDs and final offsets.
- **073.** Stopped one voter and two brokers per simulated zone. Original partition 1 rejected a write below minimum ISR. Reconciled all nine revised writes after recovery. Original controller concentration, DNS and load limits remain modeled.
- **074–075.** Verified two mirrored batches on three partitions with synthetic ages. Two checkpoints translated 104 to 44. New and previously advanced target groups ended at 44 and 45 respectively. A separate bounded reader at 41 saw three replay candidates before e4.
- **076–078.** The paused consumer recovered all 120 IDs with three consecutive clear samples. Stopped east, used a SQLite ownership gate, checked 12 west records and repaired one missing effect idempotently. Verified all 12 after explicit replay before returning to east at epoch 3. Distributed fencing, geographic isolation, timed service recovery and reverse mirroring remain open.
- **079–080.** Queried worker status and offsets, checked three compacted internal topics and observed B4 and B5 repeat on replacement. The file sink projected the same event ID twice. An independent SQLite consumer preserved one row after repeated delivery and held its commit at 2 when the amount changed. External database connectors and payment outcomes remain open.

## Runtime checks for 061–070 · December 28, 2026

See `kafka/qa/admin/README.md` for reproduction and `kafka/qa/admin/results.txt` for observations. The offline checker now runs in curriculum QA. These are scoped rehearsals. Full runtime certification remains open.

- **061–062.** Verified four configuration sources and restoration after removing a broker override. Confirmed an empty group and unchanged commits after CLI preview. A separate test rewound partition 0 from 104 to 101, read three records and restored 104. Partition 1 retained 202.
- **063–064.** Rolled three controllers and three brokers from 4.1.2 to 4.2.0 on one host. Each restart preserved directory identity and recovered all replicas and voters. Read back six acknowledged writes during broker outages. Verified committed visibility, aborted exclusion and saved progress before upgrade, at the 4.1-IV1 pin and after 4.2-IV1 finalization. The [single-node Strimzi run](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/runs/52409184274) preserved cluster identity and three records through both changes. Multi-node operator availability and downgrade remain open.
- **065.** Recovered the selected four records on a distinct cluster with new topic identity, matching shape and overrides. Positions 70 and 72 on P0 and 15 and 16 on P1 became 0 and 1 on each. Group migration, external effects, full disaster recovery and recovery time objectives remain open.
- **066.** The 20 ms trial saved no requests (200 versus 200) and exceeded the 10 ms relative limit (23.27 versus 9.43 ms p95). Restored 5 ms, passed both recovery windows and reconciled 8,000 measured IDs. Hold expansion.
- **067–068.** Replayed both partitions across seven monitoring samples. P1’s committed gap grew from 145 to 305 and later fell to 15. The complete log directory report located three copies of orders-0. The same broker list failed with 12 absent. Deadline misses, paging, full disks and loss of quorum remain simulations in this batch.
- **069–070.** Reproduced all four consumer snapshots using SQLite. C3 committed 1400 with durable progress at 1300 and no event 1350 in the sink. A caller timed out before the same future returned a successful acknowledgement. The sink contained one copy. The [hosted client checks](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/runs/52409580330) exercised private name resolution, TLS name mismatch, SCRAM rejection and group and topic denials. External DNS and end-to-end incident response remain open.

## Runtime checks for 051–060 · December 28, 2026

See `kafka/qa/observability/README.md` for reproduction and `kafka/qa/observability/results.txt` for observations. The live setup used Kafka 4.1.2, six brokers, three dedicated controllers, JMX Exporter, Prometheus and Grafana. Full certification remains pending.

- **051–052.** Six fixed Java consumers received all 1,200 records per trial. With minimum fetch sizes of 1 and 65,536 bytes, p99 scheduled-to-receipt times were 373.95 and 690.62 ms. Both exceeded 200 ms. These short trials lack the scheduling controls and repetitions needed for capacity approval. Observed JVM and Produce metrics and ran 60 iostat intervals.
- **053–054.** Six replica segment sizes matched their JMX series. After stopping broker 12, monitored partitions reached minimum ISR without a below-minimum signal. Starting the broker with fresh storage restored full ISR for 26 test partitions in 6.41 seconds on tmpfs. Physical disk performance, full-size recovery under target traffic and actual cloud costs remain open.
- **055–056.** An initial attempt reported five active brokers. After adjusting the disposable JVM and scrape settings the independent six-broker run passed. Grafana rendered the 12 titles and first-row counts 6, 3, 1 and 6. Both quorum commands ran. Prometheus detected the subsequent controlled outage. The first attempt's cause was not isolated.
- **057–058.** Verified group lag 0 and 2 against the independent fixture. E02 remained unfinished behind the commit. A local OTLP receiver decoded the linked processing trace, failed child and retry event after isolating the test sampler.
- **059–060.** The live rule fired, stopped firing with stale evidence and fired again after freshness returned. Separate Promtool fixtures exercised sampled counters. The ledger replay still had 250 outstanding at 09:10. It confirmed the final repair at 09:12 and allowed closure review at 09:17. No real alert was delivered or external destination changed.

## Runtime checks for 041–050 · December 28, 2026

The worksheets, live functional checks and performance decisions have separate scopes. See `kafka/qa/delivery/` for commands, captured outputs and limits. Full certification is still pending.

- **041–042.** Adding broker 15 preserved existing assignments. Reassignment changed only P0 and P2 as planned. A separate two-partition topic remained writable during the broker 10 stop. All six moved or unchanged partition values and four maintenance writes matched after recovery.
- **043.** The [Strimzi listener run](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/runs/52402272778) verified both advertised and bootstrap access. DNS worked during a controlled egress denial. Changing the pool selector restored TCP and metadata. Cluster cleanup passed.
- **044–046.** Verified listener name rejection, the local TLS rollover suite, SCRAM over TLS, two ACL listings and both directions of tenant isolation. OAuth service integration and live Kafka CA rotation remain open.
- **047–048.** Repeated headers survived in a separate DLQ copy after advancing the source log start. Reconciled all 12 rotation IDs and rejected both a write by the original client and fresh v1 authentication. The copy was manual and the identities were managed directly. Connect delivery, physical disposal, User Operator rotation and a complete session audit remain open.
- **049–050.** The two runs reconciled 27,000 benchmark records with zero reported producer retries. Generator p99 delay exceeded 5 ms in all nine measured profile phases, including the quarter-rate calibration. Capacity results are invalid. Gzip reduced outgoing bytes on highly repetitive values and restoring the original settings completed successfully. The results do not support capacity or codec approval.

## Runtime checks for 031–040 · December 28, 2026

All eight Python worksheet examples and boundary checks passed. The full certification column stays pending. Reproduction and observed limits are in `kafka/qa/quorum/README.md` and `kafka/qa/quorum/results.txt`.

- **031–032.** Kafka 4.1.2 reported three dynamic voters and a caught-up observer. The decoder and metadata shell showed the same topic in a copied snapshot. Chapter 032 now explains the ignored control records seen in the shell.
- **033–034.** Stopping the leader triggered an election with a higher epoch. With two voters down a topic creation timed out and an existing partition acknowledged a write. Restoring the original directories returned voter lag to zero.
- **035–036.** Verified a follower restart, addition of 104 and removal of a former follower by directory identity. Membership changed from three to four and back to three. The timed-out request had produced the desired topic by the post-recovery inspection. We verified full ISR and a partition write without resubmitting. Chapter 036 records this outcome separately from the paper scenarios.
- **037–040.** The [disposable Strimzi run](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/runs/52400687829) reconciled a 500m to 750m CPU change, preserved claim, volume and topic identities across Pod replacement, accepted rack and spread patches in server dry runs and rejected a dry-run eviction at zero allowance. Cluster cleanup passed. Multi-zone scheduling, actual reclamation and node drains remain open.

## Runtime checks for 021–030 · December 28, 2026

The offline suite and disposable Linux Kafka 4.1.2 lab passed. See `kafka/qa/storage/README.md` and `kafka/qa/storage/results.txt` for the reproduction commands, test boundaries and results. The certification column remains pending for full coverage.

- **021–024.** Verified deletion, compaction with a retained tombstone, a remote read after local eviction, an unavailable segment followed by restoration, and an independent read behind a committed position. The test provider used a second directory on the same filesystem.
- **025–026.** Observed batching and retries on the Java client. Explicit resubmission produced another record. The broker pause did not identify the precise point of acknowledgment loss.
- **027–029.** Ran both lesson Java fragments and the group inspection commands. Confirmed failed and partial receipt checkpoints, sequential consumer replacement and the different output and offset effects of abort and commit. Concurrent revocation and ambiguous transaction outcomes remain open.
- **030.** Reopened the SQLite ledger against a real Kafka checkpoint. Five attempts produced three entries totaling 4,500 cents. A mismatched replay stopped at 42 with 3,700 cents posted. All inputs were synthetic.

## Runtime checks for 011–020 · December 28, 2026

- **011–012.** Verified classic range assignments for four, three and eight readers, independent replay positions, and o42 routing to partition 1 on broker 3. The paper snapshot gives dashboard lag 34 and warehouse lag 5. Removing broker 2 leaves only one in-sync replica for partition 1, so hold that restart.
- **013–018.** The first Linux rebuild delivered matching keyed events but captured a pending client deletion. The revised helper waits for deletion and propagates failures. [Both repeat builds](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/runs/52396192798) verified the pinned Strimzi operator, a bound claim, Kafka readiness, ordered records and client absence before inventory. Five identities changed between builds. Both kind clusters were removed. See `kafka/qa/workspace/` for sanitized results.
- **019.** In two fresh Kafka 4.1.2 runs, expanding from three to six partitions moved new o42 writes from partition 1 to 4. Existing records stayed on partition 1. This does not resolve the sizing exercise's hot key.
- **020.** Stopping brokers 2 and 1 left partition 1 below minimum. An `acks=all` request failed. An `acks=1` record was acknowledged locally but remained invisible during the check. All nine acknowledged records were reconciled after recovery. The four-broker comparison started with P2 fully in sync, so it retained two copies. The worksheet's already degraded P2 retains only one. The single-broker Kubernetes lab was separate from these replication tests.

## Foundations runtime checks · December 28, 2026

Chapters 001–010 were assessed against the teaching objectives at `a9a4e83`. The beginner exercises remain usable without a Kafka installation. The supplemental checks used one local KRaft controller and three separate Kafka 4.1.2 broker processes. All test records were synthetic.

- **001–003.** Verified the two-partition placement after stopping broker 2, duplicate event IDs at distinct offsets, independent saved positions and replay.
- **004–006.** Observed offset distance fall from three to zero, preserved out-of-version-order appends and resumed request r9 at position 77 before explicitly committing 78. The stated throughput, provider ledger and retention budget remain exercise assumptions.
- **007–009.** Verified metadata discovery with an unreachable advertised endpoint, different records at the same offset on two partitions, a gap after an aborted transaction and five Java key assignments before and after adding a partition.
- **010.** With three assigned replicas and minimum ISR two, a write with `acks=all` succeeded with two replicas in sync. With only one in sync the broker rejected the write. Reconciliation after recovery found exactly the three expected acknowledged values.

The reproduction instructions and outputs are in `kafka/qa/foundations/` in the source repository. These results cover the stated scenarios. They do not certify real payment processing, measured production throughput, independent infrastructure failure domains or the full course.

## Combined build with PostgreSQL Chapter 000 · December 28, 2026

Rebuilt the shared site from main at `bd9a6b3` and compared it with the same revision plus the Kafka integration from `ba568bb`. This refresh includes the new PostgreSQL fundamentals page and its navigation. Earlier comparisons used the previous PostgreSQL tree.

- All 1,627 files in the six existing course directories matched byte for byte. The shared landing page retained its six links and added Kafka as the seventh. The only new top-level directory was `kafka/`.
- The PostgreSQL build verified Chapter 000, 100 chapter and lab pairs and 2,857 local links. The Kafka build verified the landing page, 120 chapters, five supporting pages, search coverage and 302 download links. The combined artifact passed local route and asset checks at the project URL prefix.
- These results were recorded on draft PR #55. These local builds exclude artifact upload and deployment. Verify the hosted site after publication. Infrastructure tests and independent review remain open.

## Combined Pages build · December 28, 2026

**Integration tested locally on draft PR #55.** Compared the shared build at `61d0e18` with the proposed artifact. The portal adds a Kafka link at `kafka/`. All 1,620 files under the six existing routes were byte-identical across the two builds. SQL, both PostgreSQL tracks, MongoDB, Snowflake and Redis retain their original routes.

- The strict Kafka build covers 120 chapters, a course home and five supporting pages. Checked all 126 canonical routes and search entries, 1,460 local article links including 302 download links, and the chapter sequence. The workflow checks the seven portal entries before artifact upload.
- Chromium opened all seven portal links using the local artifact at the project URL prefix. Tested Kafka home, first lesson, next lesson, part anchor, final lesson, return to the start and portal navigation. Also checked the mobile course home and its contents link.
- To reproduce the combined artifact, run the two build scripts embedded in the shared Pages workflow in order from a clean checkout's SQL directory with the pinned dependencies and a fresh runner temporary directory. The Kafka preview command below tests the isolated site only. The earlier 125-page result predates the new home page.

No merge or deployment was performed. GitHub Actions execution and live Pages checks remain pending. The live lab, platform, security and independent review limitations below still apply.

## Publication readiness audit · December 28, 2026

**Historical review on draft PR #55.** Reviewed Edition 2 from `7b62e0e`. All 120 chapters have a detailed review. Local checks passed. The workflow at that revision did not yet include Kafka. No deployment, merge or change to the other curricula was made. This entry supersedes the status of earlier preview checks.

### Consistency and regression

- Checked 645 timed sections, 20 part ranges, titles, previous and next labels, the last chapter's return link, all 120 tracker entries and the seven extended lessons. The full route takes 7,410 minutes. One cloud track takes 6,690 minutes across 108 lessons. Chapter 096 now offers three routes. Chapters 102 and 108 link directly to 115, as does 114. The platform learning path now identifies the CDC and Streams prerequisites.
- Clarified the 009 Java 4.1.0 routing example versus the 014 Kafka 4.1.2 lab pin. The earlier routing comparison, operator release and metadata checks remain documented below. The order brief, placement, peak, replay and recovery regressions preserve the same targets across 115–120.
- Ran the edition checker and all eleven companion regression scripts on Linux with Python 3.12.16, Bash and Promtool 3.5.0. All passed. Also ran the 011 assignment example, all three 019 sizing commands, the 020 ISR worksheet and 37 order unit tests. These runs exclude live cluster commands.
- Rechecked 644 chapter references across 310 destinations. All 83 pinned GitHub files and two directory child files matched the recorded blob IDs. Both Quay manifest API responses matched the requested digests. Checked the other 223 destinations through HTTP and web retrieval, including the Python CSV fragment. Checked 236 source records against their chapter links. The [destination inventory](external-links.csv) and [source review](source-review.csv) cover different questions. Reachability alone cannot validate a technical statement or a current image tag.
- Verified 120 distinct legacy paths in the baseline Git tree at `71bbff2`, the Chapter 001 review PR and the existing Kafka README on main.

### Local website preview

The first build left nine headings and eight tables inside collapsible answers as literal Markdown. The [preview builder](preview-edition.py) enables Markdown inside those containers in a staging copy. It rewrites the two parent README links to the repository and preserves the lesson files. Use the same rendering settings when integrating with Pages.

Run from a full trusted checkout in the edition directory with a fresh Python environment, Git and Bash. Pick an unused output directory. Open the MASTER-TOC route through a local static server rooted at the generated site directory.

```bash
python3 check-edition.py
python3 -m pip install mkdocs-material==9.6.23 beautifulsoup4==4.15.0
python3 preview-edition.py /tmp/kafka-edition-preview
```

- Strict build and article audit passed across 125 pages. Checked 512 tables, 26 collapsible answers, 415 preformatted blocks and 1,447 local article links including fragments. All 302 download links resolved to byte-identical working files.
- A separate Chromium 131 smoke test opened the 125 staged pages at 390 and 1,366 CSS pixels. Checked for a single article title and document overflow. All 30 Mermaid diagrams produced SVGs using a locally supplied Mermaid 11 bundle. This checks rendering and layout boundaries. Manual readability and accessibility review remain open.

### Release decision

Keep publication pending. The next integration step is to stage a dedicated Kafka route in the shared build and test the combined artifact, including existing website routes. Verify live Pages navigation after an authorized deployment. Independent technical and security review, Windows/WSL, live infrastructure, authentication, CDC, performance, failover and cleanup remain open. Record any agreed deferrals alongside the candidate before release.

## Detailed review of 111–120 · December 28, 2026

Reviewed from `baf97b4` on draft PR #55. Detailed chapter review now covers **120/120 chapters (100%)**. The final batch contains 50 timed sections, eight teaching subsections, 20 Bash blocks, five expected transcripts, one properties fragment and one JSON event. Earlier entries describe previous revisions. Chapter coverage measures review progress only.

| Chapter | §1 | §2 | §3 | §4 | §5 |
|---|---|---|---|---|---|
| 111 | Isolate the failing request | Verify principal and TLS | Distinguish group Describe, Read and direct assignment | Test denials and unknown coverage | Recheck access after refresh |
| 112 | Separate provisioning and performance | Check 1–10 subnets and growth allowance | Separate follower and application lag | Test broker and address boundaries | Require restart and alert proof |
| 113 | Separate quota failure from latency | Account for sampling and visibility delay | Recompute 53.3% versus 90% | Verify DCUs and USD 216 delta | Test replay with live reads |
| 114 | Require independent evidence | Stop on degraded ISR | Evaluate all three losses | Check shared availability after cleanup | Hold outstanding grant |
| 115 | Define source acceptance | Validate the four-field example | Check replay identity and retention | Allow time for reconciliation | Record evidence per owner |
| 116 | Check prerequisites and Git status | Validate manifests and image capture | Match literal topic and require summary | Exercise rollback and publication | Retain lab cost inventory |
| 117 | Identify equal-value substitution | Check publication, routing and worker setup | Commit and export three acceptances | Reject integer overflow before writing | Separate file replay from group recovery |
| 118 | Check nearest rank | Reproduce 248 ms sampled age | Verify expected HOLD under strict Bash | Trace exact topic and group | Retain the breach through drain |
| 119 | Separate upgrade and disaster drills | Pin metadata during binary rollout | Check weakest complete boundary | Report late verification even with missing fencing | Require reconciled failback |
| 120 | Bound decision scope | Include replica tests | Recompute 180,000-event deficit | Keep production traffic on hold | Distinguish assessment from approval |

### Evidence and limits

- In a trusted checkout run [the offline checks](check-capstone.py) with `python3 -B check-capstone.py` and `python3 -B -m unittest test_orders_replicas test_orders_audit test_orders_peak test_orders_recovery`. Six regression tests and 37 unit tests passed on Python 3.12.16. Bash syntax passed for all 20 blocks. Executed 11 local blocks including both strict-shell stall checks and matched all five transcripts. The cloud worksheets include 81 access combinations, 72 provisioning boundaries, 90 quota checks and 288 zone cases.
- Both 360,000-order simulations returned a 250 ms p95. The stall breached at second 331 and peaked at 40,000 ms sampled age. The SQLite tests covered an exact signed 64-bit maximum, overflow rejection, rollback, substitution and restart. Recovery tests covered missing milestones, exact limits, ties and simultaneous failures.
- Separately ran the migration and both SQL bodies on disposable PostgreSQL 17.6 with logical WAL in single-user mode. Verified duplicate-event rollback, zero remaining rows, the outbox publication and three committed JSON rows totaling 6,000 cents. This excludes libpq, replication streaming and live connector execution.
- Checked all three manifests against the v1 schemas from Strimzi 1.0.1 installation CRDs 040, 045 and 043 with a Draft 7 validator. Checked the pinned version list and Kafka 4.1.2 TopicCommand report fields. Parsed Chapter 111 properties using Kafka 4.1.2 ConsumerConfig on Java 21 with string deserializers. Authentication and operator reconciliation were outside those checks.
- Earlier offline suites including Promtool passed. Edition structure passed across 120 chapters. Matched 644 external chapter link occurrences to 310 destinations and 236 [source checks](source-review.csv) to linked references across 153 destinations. This inventory comparison does not recheck every live URL or independently certify every claim.

Publication remains pending. Open checks include edition-wide consistency, external destination refresh, independent technical review, Windows/WSL, rendered pages and navigation. At this earlier review, infrastructure tests were pending. See the subsequent runtime checks above for coverage and limits.

## Detailed review of 101–110 · December 28, 2026

Reviewed from `fb2b597` on draft PR #55. Detailed coverage now spans **110/120 chapters (91.7%)**. Reviewed 50 timed sections, 19 teaching subsections, ten Python worksheets, ten Bash blocks, ten expected transcripts, two inline Python exercises and one Java client properties fragment. Earlier entries below describe previous revisions.

| Chapter | §1 | §2 | §3 | §4 | §5 |
|---|---|---|---|---|---|
| 101 | Distinguish patching from outage | Check prior ISR membership | Verify both offset paths and event identities | Earliest verified partition bounds exposure | Freeze a final boundary and preserve required reverse replication |
| 102 | Independent regional evidence | Leader timeout versus group access | Include missing and depleted ISR | 811 GiB minimum, USD 90 monthly increase | Require replay evidence independently of CPU |
| 103 | Separate application and broker operation | Identify service responsibilities | Standard partition count fixed at creation | Test 32 partitions and 168 hours | Timed replay and staffing evidence |
| 104 | Zonal LRS constraint | Check advertised paths | Bound PV and worker topology | Filter candidate zones by reachability | Verify attachment and replica recovery |
| 105 | Identify platform | Separate TLS and principal | Distinguish federation audience, Kafka resource and effective permissions | Separate inconclusive probe from forbidden success | Repeat after refresh |
| 106 | Identify startup dependency | Inventory tier and compression | Review commit prefix, transactions and retention units | Distinguish missing evidence from empty export | Preserve source authority until reconciliation |
| 107 | Observed versus required | Align one-minute sums | Six-TU rate floor | Preserve hourly readings and price actual retention duration | Verify secondary roles and data separately |
| 108 | Identify release gaps | Test concurrent replay and freshness | Fence before transfer | Resume partial source restoration independently of sink effects | Distinguish migration fallback from regional recovery |
| 109 | Establish broker owner | Separate managed and client zones | Verify upgrade responsibilities | Preserve known failures alongside unknowns | Identify next responder |
| 110 | Isolate leader path | Check client and volume topology | Verify regional subnet and endpoint budget | Use independent probe groups and validate integer IDs | Retest all paths and downstream results |

### Evidence and limits

- Run [the offline regression](check-cloud-recovery.py) in a trusted checkout with `python3 -B check-cloud-recovery.py`, Bash and Python 3.11+. All 11 tests passed on Python 3.12.16. Ran ten Bash examples and matched all ten transcripts. Ran the two inline exercises and separately tested all six changed-expectation challenges, confirming that the old assertions failed and the corrected expectations passed.
- Tested 108 partition and objective combinations, 32 joint AWS decisions, 108 Azure platform requirements, 32,768 AKS placement and reachability combinations and 81 access probe combinations. Verified 720 event permutations with 20 order-preserving sequences, 256 client evidence combinations, 721 billing schedules and 1,536 export, prior-source and prior-sink combinations. Reproduced the iterator billing error on four units throughout a 720-hour month and verified the corrected USD 115.20 capacity charge at the fictional rate. Checked 324 Google Cloud handoffs and the lab’s 512 path matrices.
- Separately parsed the four Event Hubs Java properties and JAAS login module with Kafka 4.1.2 producer and consumer configuration definitions on Java 21, supplying lab serializers and deserializers. No OAuth callback or network connection was used. Reviewed effective Describe access against Kafka 4.1.2 authorizer source. The AWS final intake pause is a local rehearsal choice to avoid a moving drain boundary.
- Earlier offline suites including Promtool and 34 orders tests passed. Edition structure passed across 120 chapters. Matched 644 external URL occurrences to 310 inventory entries and 223 source review rows to chapter links. Inventory checks do not refresh every URL.

The original offline review excluded runtime execution. See the later runtime entry above for the local and hosted checks. Actual regional pricing, Windows/WSL, independent review, rendered website checks and publication remain open.

## Detailed review of 091–100 · December 28, 2026

Reviewed from `651b622` on draft PR #55. Detailed coverage now spans **100/120 chapters (83.3%)**. Reviewed 50 timed sections, four teaching subsections, 13 Bash blocks, 12 text blocks, an HCL move, a manifest diff, YAML and JSON examples, Java client properties, nine Python worksheets, the lag wrapper and test suite, and the CSV and JSON fixtures. Earlier entries below describe previous revisions.

| Chapter | §1 | §2 | §3 | §4 | §5 |
|---|---|---|---|---|---|
| 091 | Reporting versus resetting | 85 or 10 minutes saved per week | Match all resources and sample timing | Ten cases and 100 to 99 boundary | Compare in shadow mode before enabling alerts |
| 092 | Reject incomplete readings | Exit codes 0 through 3 | Check group, topic, timing and offset range | Preserve line boundaries and discard early output | Verify actual identity and scheduler behavior separately |
| 093 | Replacement risk | Scope of locks and bindings | Entire action array and previous address | Reject malformed inventory | Verify preserved ID and one writer |
| 094 | Stale Ready | Separate controller loops | Compare UID and generations 8 and 7 | Reject noninteger generation evidence | No in-place partition decrease |
| 095 | One hour versus 48 | Schema versus change approval | Preserve duplicate-key checks before editing | 506.25 GiB extra, one broker short 18.75 GiB | Hold for capacity and replay evidence |
| 096 | Contain retention regression | Revert by ID and preserve handoff | Require valid generation and three Boolean probes | Check both ends on all twelve partitions | Verify actual history independently |
| 097 | Choose support model | EKS versus MSK scope | Assign patching and repair | ISR membership after zone loss | Require maintenance and replay rehearsal |
| 098 | Track leadership change | Check DNS, TCP, TLS and return traffic | Pod Identity Agent, classpath and scoped actions | Repeat checks after first fault | Preserve grants during path investigation |
| 099 | Pin version | Filter active versions, verify subnet placement | 660 GiB minimum at 48 h, 811 at 60 h | Check effective settings and peak capacity | Separate sizing from service approval |
| 100 | Replay competes with dashboard | Align dimensions and inspect missing lag | 74% CPU on broker 2 versus 47.3% mean | Half-month expansion costs 657 fictional USD | Budget for reassignment and storage scaling delays |

### Evidence and limits

- Run [the regression](check-automation-msk.py) with `python3 -B check-automation-msk.py` in a trusted checkout using Linux, GNU Coreutils, Bash, Git and Python 3.11+. Ten tests passed on Python 3.12.16. Checked syntax for all 13 Bash blocks and ran the 12 local blocks. Compared the 11 output excerpts and recomputed the storage expression. The 24 lag integration checks include a real timeout. Verified the targeted revert in a disposable Git repository and independently repeated the changed-expectation exercises in 096 and 098.
- Covered 40 ownership/action combinations, 36 generation pairs, 108 replay boundary cases, 1,944 placement combinations, 32 permission subsets with and without leader failure, 802 volume choices and 719 possible whole-hour expansion times within the 720-hour month. The downstream Chapter 102 worksheet also passed its nine decisions and two cost checks.
- Separately checked the HCL with Terraform 1.12.2 fmt and validate. A temporary local terraform_data rename produced previous_address, a no-op action and unchanged ID. No AWS provider or remote state was used. Validated the simulated resource, unsafe candidate and corrected manifest against the Strimzi 1.4.0 KafkaTopic v1 schema offline. The unsafe candidate passed the schema and failed the independent retention policy.
- Parsed the five Chapter 098 properties using Kafka clients 4.1.2 with placeholder bootstrap and deserializer settings on Java 21. Verified the JAAS module and callback types using the bundled AWS MSK IAM auth 2.4.1 JAR. The thin JAR alone lacked AWS SDK classes. Ran the Chapter 099 CLI query with AWS CLI 1.46.3 in unsigned output-skeleton mode only. Verified filtering on synthetic active and deprecated entries and checked the service model for the IAM bootstrap field.
- Earlier offline suites including Promtool 3.5.0 and 34 orders tests passed. The 120-chapter structure check passed. Matched 640 link occurrences to 308 external URL entries and 209 source-review rows to their chapters. This inventory comparison does not refresh all live links.

At the time of this offline review, runtime testing remained open. See the runtime entry above for subsequent results. Windows/WSL, independent review, rendered website checks and publication were outside this review.

## Detailed review of 081–090 · December 28, 2026

Reviewed from `8ce9ad5` on draft PR #55. Detailed coverage now spans **90/120 chapters (75%)**. Reviewed 50 timed sections and 36 teaching subsections, ten worksheets, four schema files, 19 Bash blocks, 12 transcripts, two inline Python exercises, two SQL queries, three properties fragments, two Java blocks, three JSON blocks, one Protobuf block, a registry endpoint and a topology diagram. Earlier entries below describe previous revisions.

| Chapter | §1 | §2 | §3 | §4 | §5 |
|---|---|---|---|---|---|
| 081 | Snapshot versus change | Replica identity and unchanged TOAST placeholders | Boundary 2 excludes rolled-back VOID | Late start misses 3 and 4, replay repeats 3 | Preserve slot, offsets and business evidence |
| 082 | Parse error versus refusal | 26,400 outstanding, 330 s drain, offset-based active count | Framework retry versus batch redelivery | Quarantine malformed IDs only when independent and confirmed | Verify effects before repair |
| 083 | Estimate from 09:15 | Sample one WAL position and inspect validity | 48 min slot, 64 min disk, 24 min burst | Require positive whole-minute margin | Check confirmed position before restart |
| 084 | State and audit obligations | Inspect failed sink after connectivity recovers | Four events at 900–903 | Rollback versus committed replay, missed delete and hidden update | Verify 904 and fresh delivery |
| 085 | Dollars versus cents | Distinguish event ID and order key | Presence, signed limits and numeric representation | Separate subject version and ID | Ledger rejects zero and wrong units for this order |
| 086 | Coupon risk | Compatibility direction and replay | Compare closed schemas and test real discount rules | Optional versus required, inspect registry verdict | Keep compatible readers after writer rollback |
| 087 | Split counts | Distinguish repartition, changelog and output | Verify selected key and grouped Serdes | Same-partition duplicate and hot key | Count records versus unique orders |
| 088 | Choose reporting clock | Half-open window | Equality at cutoff rejects late order | Use returned asymmetric join policy | Reconcile 5,100 versus 5,400 cents |
| 089 | Trace notification separately | Restore replacement totals | Kafka transaction and committed reads | Reject conflicting protected retries | Verify external effects independently |
| 090 | Customer-level comparison | Exclusive boundaries 4 and 6 | Independent SQL sums | Reject repeated IDs, overflow, incomplete and shifted inputs | Hold despite matching grand totals |

### Evidence and limits

- Run [the offline regression](check-cdc-streams.py) in a trusted checkout with `python3 check-cdc-streams.py`, Bash and the pinned jsonschema 4.26.0 package. All 12 tests passed on Python 3.12.16. Ran 27 worksheet commands, checked both dependency instructions against the installed version, matched all 12 transcripts and ran both inline edits in temporary copies. Covered 4,913 WAL capacity combinations, ten order-preserving input interleavings, 301 grace settings, 486 join boundary checks and 12 crash and protection combinations.
- Separately ran the Chapter 083 query on a disposable PostgreSQL 17.6 database in single-user mode because the environment denied Unix socket creation. Verified no matching slot, a reserved pgoutput slot with a 64 MB limit and the same slot with unlimited retention. The capped observation reported 78,545,728 safe bytes and a restart distance of 145,536 bytes. The unlimited observation returned null safe bytes. No streaming client or WAL exhaustion test ran.
- Compiled the Protobuf definition with grpcio-tools 1.86.1. Verified absent versus present zero and eight binary round trips across Protobuf and fastavro 1.14.0 using −1, 0, 2599 and the largest signed 64-bit integer. The negative amount is representable but violates the application contract.
- Compiled both Java fragments on Java 21 with Kafka Streams 4.1.2. TopologyTestDriver showed the by-customer repartition boundary, final counts Ada 3, Bo 1 and Cy 1, then Ada 4 on duplicate input. The sales trace produced 3,700 and 1,400 cents. The symmetric join emitted p1 and p2 and the one-sided join emitted only p2. These are single-partition driver tests. Checked all eight settings against Kafka 4.1.2 ConfigDef types and available individual validators. These fragments are incomplete deployment configurations.
- Earlier offline suites, Promtool, 34 orders tests and the 120-chapter structure check passed. Matched 637 chapter link occurrences to 305 external URLs and 199 source review rows to their lessons. Reviewed the diagram statically. The inventory check does not retest every live URL.

The original offline review excluded live Debezium handoff, Connect delivery, registry enforcement, multi-partition broker routing, transactional visibility, task movement and recovery. Windows/WSL, independent review, rendered website checks and publication remain open.

## Detailed review of 071–080 · December 28, 2026

Reviewed from `5d19638` on draft PR #55. Detailed coverage now spans **80/120 chapters (66.7%)**. This batch covers 50 timed sections, 39 teaching subsections, ten Python worksheets, 21 Bash blocks, five inline Python exercises, nine expected transcripts, a worker configuration fragment, two REST paths, a topology diagram and a JSON record. Earlier entries below describe previous revisions.

| Chapter | §1 | §2 | §3 | §4 | §5 |
|---|---|---|---|---|---|
| 071 | 45 sampled misses | Require current consecutive samples | e44 repeated, e45 absent | Wider scope confirmed at 10:13 | Test report and telemetry fixes |
| 072 | Define customer deadline | Separate lag from impact | Group denial and isolated policy comparison | Hide later evidence at 14:07 | Four healthy windows by 14:12 |
| 073 | Check shared dependencies | Locate voters, replicas and DNS | A loses quorum and p1, B loses DNS | Revised margin 8 MiB/s | Retest with degraded ISR and peak load |
| 074 | Agree on restoration criteria | Common cutoff 11:58:30 | Asynchronous mirror drains in 600 seconds at stated rates | 90 s exposure, 1,380 s recovery | Recovery exceeds target by three minutes |
| 075 | Exclusive end 46 | Distinguish offset sync, checkpoint and commit | Older mapping gives 41 | Target 45 skips e4 | Verify every partition and actual group state |
| 076 | One intake owner | Atomic acceptance and fencing | Block bypass paths | Deny old epochs and flag conflicting content | Reconcile before and after pausing west |
| 077 | Predict catch-up | Scope and stop conditions | 62 before drain, 60 sampled | Abort if monitoring fails during recovery | Verify service and effects separately |
| 078 | Define service boundary | Require consistent coverage for all partitions | Fence east and bound the recovery reader | Separate new intake from historical repair | 105 s exposure and 1,140 s restoration |
| 079 | Distinguish task from connector | Shared worker settings | Separate source cursor and sink progress | Repeated B4 and B5 or missing history | Check assignment independently of status |
| 080 | Trace one event | Enforce UTF-8 and unique fields | Transform, convert, put and preCommit | Four delivery traces and conflicting payload | Verify durable effects before advancing |

### Evidence and limits

- Run [the offline regression](check-recovery-connect.py) with `python3 check-recovery-connect.py` in a trusted checkout with Bash and Python 3.11+. Ten tests passed. Executed 25 worksheet commands, matched nine transcripts and ran all five inline exercises, including the expected SQLite conflict rejection. Checked malformed input, missing observations, late arrivals and unavailable source history.
- Covered 8,192 placement combinations including iterator inputs, 2,048 regional activation decisions, 49 selected mapping comparisons, 16 ownership evidence combinations and 192 stop decisions. The outage worksheet now uses an independent partition list and a separate corrected outcome fixture. Consistency and fence evidence remain supplied assumptions.
- Checked Kafka 4.1 documentation and tagged 4.1.2 implementation details for coordinator discovery, MirrorMaker translation and synchronization, worker delay, REST paths, transformation order and sink progress. Reviewed the worker diagram statically. Matched 635 chapter URL occurrences to 303 inventory entries and 189 source-review rows to chapter links. This comparison does not refresh every external link.
- Edition structure passed for 120 chapters. Earlier offline suites passed, including Promtool and 34 orders tests.

The original offline pass excluded Kafka authorization, fault injection, cross-region recovery, MirrorMaker synchronization, Connect rebalances and external sink durability. Windows/WSL, independent review, rendered website checks and publication remain open.

## Detailed review of 061–070 · December 28, 2026

Reviewed from `209ce18` on draft PR #55. Detailed coverage now spans **70/120 chapters (58.3%)**. This batch covers 50 timed sections, 33 teaching subsections, 22 Bash examples, three YAML fragments, two inline CSV examples, 14 text blocks, ten Python worksheets and four CSV fixtures. Earlier entries below describe previous revisions.

| Chapter | §1 | §2 | §3 | §4 | §5 |
|---|---|---|---|---|---|
| 061 | Startup vs effective value | Integer resize bounds | Check both directions and inheritance | 25 ms to 20 ms or less | Verify the owner and original source |
| 062 | Narrow rewind | Group gap rises from six to nine | Capture and validate dry-run exports | Hold on ambiguous effects | Recheck every partition before restart |
| 063 | P1 depends on 11 and 12 | Quorum separate from ISR | Confirmed loss escalates even during gaps | 768 s exceeds ten minutes | Reassess survivors before each stop |
| 064 | Binary vs feature | 27 and 29, migration caution | Verify pin, actual level and tool version | Only D reaches review | Exclude old binary while 29 is active |
| 065 | Independent history | Four events over five offset positions | Check topic IDs and reject duplicate JSON names | Detect reordered or altered history | Four-minute loss window, 34-minute outage |
| 066 | Timeout minimum 30,020 ms | Control and canary outcomes | Savings fail both latency gates | Missing control stops trial | 11 ms relative gap fails |
| 067 | No loss inference | Adjacent checks only | P1 gap grows by 160 | Reconcile timeout before retry | Monitoring at 10:08, closure pending |
| 068 | Distinguish leaders | Two hours of capacity at observed growth | Handle incomplete directory listing | Leaderless and unknown quorum | Protect last in-sync copies |
| 069 | Separate submission from delivery | Failed future vs caller timeout | Durable prefix and restart position | Commit metrics include failed responses | Reconcile 1350 before replay |
| 070 | Identify endpoint and attempt | Separate coordinator discovery | Require certificate and request evidence | Classify by confirmed stage | Confirm intended group and start position |

### Evidence and limits

- Run `python3 check-administration-triage.py` in a trusted checkout with Bash and Python 3.11+. The [offline regression](check-administration-triage.py) matched all ten expected transcripts and checked shell syntax. It exercised 512 source combinations, 2,080 resize transitions, 126 offset scenarios and membership, probe and telemetry faults. A confirmed survivor loss now stays escalated even when the wider monitoring interval is incomplete.
- Checked 4,608 upgrade decisions, clean recovery and five restore faults, ambiguous JSON, 384 control and canary combinations, all 11 incident cutoffs, 315 valid storage and quorum cases, 768 client snapshots including invalid inputs, and 36 known exception and stage combinations. The worksheet assumes verified membership lists, a fixed lab topology and supplied application evidence.
- Separately checked 29 temporary Bash scenarios with stand-in Kafka commands. Covered nonzero exits, diagnostic text returned with exit zero, final blank CSV lines, quoted paths, dry-run scope and refusal to overwrite earlier evidence. Compared both Kafka versions with Strimzi 1.0.1’s release table and the three partial examples with the v1 Kafka CRD field types. These fragments omit required deployment fields and were never submitted for admission.
- Checked tagged Kafka source for thread validation, configuration sources, offset exports, quorum and directory inspection, feature reporting, producer failure handling, commit metrics and coordinator discovery. Matched 631 chapter URL occurrences to 301 inventory entries and 184 source review rows to their lessons. This is an inventory comparison, not a full link refresh.
- Edition structure passed across 120 chapters. Earlier offline suites including Promtool and 34 orders tests passed.

During the original offline review, no live Kafka configuration, group reset, broker restart, upgrade, restore, producer rollout, authentication attempt or notification was performed. Operator reconciliation, live workload recovery, Windows/WSL, independent review, rendered website checks and publication remain open.

## Detailed review of 051–060 · December 28, 2026

Reviewed from `f2e8e95` on draft PR #55. Detailed coverage now spans **60/120 chapters (50%)**. This review covered 52 timed sections, 38 subordinate headings, three diagrams as source, worked answers, nine Python programs, five CSV files, one JSON Lines trace, a dashboard and Prometheus rules. Earlier results below describe previous revisions.

| Chapter | §1 | §2 | §3 | §4 | §5 | §6 |
|---|---|---|---|---|---|---|
| 051 | Same backlog, different drains | Fetch bounds and poll defaults | Six members need 25.71 or 180 s | Change one fetch control | Disable auto-commit, commit 41 explicitly | — |
| 052 | CPU denominator | Request stages and callback time | Broker 10, 96 to 39 ms | Isolate storage contention | Delivery still needs verification | — |
| 053 | Replay and copy goals | 6,400 GiB steady | Check survivor growth separately | $5,436 fictional subtotal | Hold baseline, measure throughput | — |
| 054 | Count vs arrival schedule | Three leaders at 7,500/s | Moderate misses copy, fast misses latency | $144 upgrade untested | Full rebuild required | Safety rubric |
| 055 | Traffic vs observation | Meter count and rate | Partial coverage, final 6/s | Missing row vs failed scrape | Require independent receipts | — |
| 056 | Five scrapes vs six active | Leader gauges and offline partition scope | 12 panels and two quorum commands | At minimum vs below at 09:06 | Verify identities before combining totals | — |
| 057 | Visibility endpoint | Commit 104 vs unfinished 101 | E02 age 100 s | Detect missing pending timestamps | Confirm actual visibility before scoring | — |
| 058 | Ambiguous outcome | Traceparent and links | 91 s since last observation | Privacy and asynchronous propagation | Version-aware repair | — |
| 059 | Missing confirmation vs proven miss | 10,800 remaining | Strict paired thresholds | Require both counters and complete pipeline reconciliation | Investigate even after clearance | — |
| 060 | Three incident decisions | Fast threshold reached after nine slots | Check pool pressure before rollback | Telemetry loss restarts watch | 250 outstanding at ledger clearance | Closure evidence rubric |

### Evidence and limits

- Run `python3 check-capacity-observability.py --promtool` with Python 3.11+, Bash and Promtool 3.5.0 on PATH. Omitting the flag skips Prometheus tooling. The [regression](check-capacity-observability.py) matched nine output examples and checked Bash syntax for 14 blocks. Separate temporary CLI stand-ins checked quorum success, both failure paths and group inspection. All storage command variants matched, including the two expected rejections.
- Checked 512 assignment cases, 324 capacity combinations, 128 completion patterns, 24 trace orderings, 4,096 nested burn cases and all four windows at every one of 34 incident slots. Faults included inconsistent broker observations, missing evidence, incorrect trace links, stale reconciliation and excessive repairs.
- The Kafka 4.1 monitoring table describes the offline metric as non-internal. The tagged 4.1.2 snapshot and change handlers count leaderless topic partitions without that exclusion. The panel now avoids a false scope restriction.
- Promtool parsed and evaluated eight lesson queries and 12 panel queries against [synthetic data](observability.test.yml). Last-bit tolerance covers an extrapolated rate of 1.9999999999999998 versus 2. It does not relax the alert comparisons. Five rule definitions passed validation. All 18 alert expectations across eight [rule scenarios](order-freshness.test.yml) passed. With the fixture’s sample alignment the alert clears at 09:09:30, while the exact ledger clears at 09:10. Final repair is confirmed at 09:12 and closure review starts at 09:17.
- Edition structure passed across 120 chapters. Reconciled 626 chapter URL occurrences to 297 inventory entries and 176 source review rows to their lessons. This checks inventory consistency without fetching every edition URL. Prior offline suites and 34 orders tests passed.

The original offline review preceded the runtime entry above. Strimzi exporter deployment, production recovery and routing remain open. Windows/WSL, independent review, rendered website checks and publication remain open.

## Detailed review of 041–050 · December 28, 2026

Reviewed from `0ad6e3e` on draft PR #55. Detailed coverage now spans **50/120 chapters (41.7%)**. This batch covers 53 timed sections, 26 subordinate headings, six diagrams, worked answers, configuration fragments, eight Python worksheets, a Bash helper and three CSV fixtures. Diagrams were reviewed as source. Earlier entries describe earlier revisions.

| Chapter | §1 | §2 | §3 | §4 | §5 | §6 |
|---|---|---|---|---|---|---|
| 041 | Scale vs assign | 420 GiB, move 200 across two partitions | 250 GiB at catch-up, 256.25 at one hour | Hold with 310 free | Check automatic movement and throttles | Growth and source headroom |
| 042 | One worker after scope change | w4 and w5, no spare requested memory on w5 | Broker 11 leads both at preflight | Require recorded ISR projections | Stop at 01:25, stable at 01:40 | Eviction and volume safeguards |
| 043 | Bootstrap reachability | Follow advertised leader | Separate name, TCP and metadata failures | Namespace and Pod in one peer | Retest after leader changes | — |
| 044 | Hold on name mismatch | Trust, purpose and SAN | Two roots, three leaves | Overlap trust before switching | Confirm intended routing before reissue | — |
| 045 | Workload ownership | TLS and SASL fragments | Endpoint allowlist and 199 s outage boundary | Distinguish refresh from session reuse | Check fixed outage vs relative delay | — |
| 046 | Empty poll inconclusive | Six literal rules | Producer ID, ACL filters and wildcard fault | Both writer directions and reader isolation | Recheck after reconciliation | — |
| 047 | Copy inventory | Ordered headers, sink logger and DLQ | Segment age must exceed 24 h, three open copies | Restrict replay and preserve evidence | Backup expiry needs proof | — |
| 048 | Identity and latency limits | Fresh login vs existing session | E08 reaches inclusive limits | S7 blocks A, closure supports B | Control rollback and exposure | Evidence rubric |
| 049 | Phase-specific targets | Six million scored events | Clock domains, burst p99 310 ms vs pooled 180 | Hold durability and input constant | Reconcile IDs and delays | — |
| 050 | CPU and network constraints | Partition rates and record overhead | Weighted bytes vs average batch ratios | Cohort rate and two holds | Restore settings and reconcile sends | — |

### Evidence and limits

- Run `python3 check-maintenance-performance.py` from this directory on Linux with Bash and OpenSSL 3. The [offline regression](check-maintenance-performance.py) matched seven deterministic output examples, checked 252 disk and rate combinations and verified each leader against its ISR across eight maintenance samples. The 01:00 leader in the original narrative was outside the recorded ISR.
- Nine local TLS handshakes and two certificate purpose checks produced the expected results. Checked 802 renewal budgets, 24 tenant access decisions, wildcard and deny behavior, incomplete evidence, rotation timing faults and 81 combinations of supplied retirement labels. The retirement worksheet cannot establish the completeness of an actual session inventory.
- Compared 500 p99 calculations against expanded samples. Checked both 1,200-value datasets, all 1,200 JSON order IDs and 504 gzip round trips. The four size ratios matched the example to four decimal places. CPU timings differed as expected.
- Bash syntax passed for 11 blocks and the helper. Separate temporary fixtures covered eight listener paths and three ACL command paths with stand-ins, including failure of the first listing. The inserted wildcard grant failed the reader exercise as expected. Checked the two YAML fragments, including the authorization subtree against the Strimzi 1.0.1 v1 KafkaUser schema, and four properties fragments. These separate checks are outside the Python regression.
- Added 11 source comparisons covering kcat, Strimzi and Kafka 4.1.2 implementation details. Reconciled 616 chapter URL occurrences against 289 inventory entries and all 166 source rows against their lessons. This is an inventory check, not a fresh fetch of every URL.
- Edition structure passed across 120 chapters. Earlier foundation, storage and quorum suites and all 34 orders tests passed.

The original review used local worksheets and stand-ins. The later runtime entry above records measured coverage and remaining limits. Windows/WSL, rendered website checks, independent review and publication remain open.

## Detailed review of 031–040 · December 28, 2026

Reviewed from `dfbff36` on draft PR #55. Detailed coverage now spans **40/120 chapters (33.3%)**. Reviewed 60 timed sections, 25 subordinate headings, the diagram, tables, configurations, commands, eight Python worksheets, two Bash helpers and worked answers. The matrix follows each lesson in order. Earlier results below refer to earlier revisions.

| Chapter | §1 | §2 | §3 | §4 | §5 | §6 |
|---|---|---|---|---|---|---|
| 031 | Metadata vs records | Combined node has one vote | Finalized mode, 104 observes | Two of three, one after stop | Hold 101 until 103 recovers | Process count vs membership |
| 032 | Metadata vs application offsets | Snapshot ends at 120 in term 7 | Replay [120,124), 201 and 48 h | Stop on gap or term regression | Preserve snapshot name, reject multi-file paths | No proof of data deletion |
| 033 | Recovered baseline at 09:16 | Pre-vote and leader quorum timer | Healthy writes vs blocked ISR change | Connected pair vs isolated voters | Restore original voter connectivity | Observer cannot vote |
| 034 | Separate timestamped calls | Voter lag vs time | Aligned watermarks 199/215/220 | 102 closes gap or trails by 35 | Application vs replication progress | 20 behind leader, 19 behind commit |
| 035 | Finalized version and directory | Same identity restart | New majority commits voter record | Hold on timeout, changed leader or term | Protect storage pending confirmation | Process absence cannot confirm removal |
| 036 | Three independent questions | Four cluster timelines | Preserve uncollected checks | Mixed and contradictory cases | Propagation possible, cause uncertain | Owner and closure evidence |
| 037 | 500m to 750m on pool | UID vs labels | Pause at 5/4, recovery at 5/5 | Match generated and current Pod | Correct earliest mismatch | Readiness vs convergence |
| 038 | Pod vs replica placement | Three domains and node inclusion | AAC vs ABC, partial ISR | Losing A leaves 2/1/1 | Move then recover then verify | Separate placement and workload checks |
| 039 | Mount to PVC to PV | Claim deletion vs reclamation | Separate pool for broker 12 | Recheck binding, policy and identities | Reused claim name | Retention does not prove usability |
| 040 | Ready target and one PDB | 2,250m and 4,608 MiB | Minimum two, allowance zero | Quorum independent of ISR | Zone A short by 150m | Verify placement and replication |

### Evidence and limits

- From a trusted checkout run `python3 check-quorum-placement.py` for the [offline Python checks](check-quorum-placement.py). All eight output examples and alternative trials passed. Checked 508 voter availability scenarios, six snapshot boundaries with 60 fault placements, 64 connectivity assignments, 441 lag comparisons and eight invalid samples. The plan passed 2,048 combinations plus a same-leader epoch change. All 81 incident combinations, 160 replica and ISR combinations and 2,304 drain combinations passed.
- Compared Kafka 4.1.2 source for snapshots, command options, pre-votes, quorum timing, voter lag and both membership handlers. In 035 the previous rule delayed the majority change until commitment. Kafka uses the appended configuration to commit its own change. A changed membership display alone cannot confirm success.
- Checked the five YAML fragments against the relevant Strimzi 1.0.1 v1 CRD field paths and types, and validated the two complete lab resources against the release schemas offline. This excludes API admission and operator behavior.
- Bash syntax passed for 17 blocks and both helpers. Separate local fixtures covered 20 command paths with stand-in Kafka tools and 34 helper paths with simulated workspace and kubectl responses and real jq filters. Cases included failed requests, stale identities, missing mounts, policy drift and inconsistent reverse references. The Python checker excludes these fixture trials.
- Matched 605 chapter URL occurrences to 280 inventory entries and all 155 source review rows to their lessons. This comparison does not re-fetch every edition URL.

The original review used offline fixtures. See the later runtime checks above for measured coverage. Windows/WSL, independent review, rendered pages and publication remain open.

## Detailed review of 021–030 · December 28, 2026

Reviewed from `55c1687` on draft PR #55. Detailed coverage now spans **30/120 chapters (25%)**. Checked all 60 timed sections, 25 subordinate headings, tables, answers, three diagrams, settings, examples and ten companion worksheets. The six columns below follow each lesson in order. Earlier dated results describe prior revisions.

| Chapter | §1 | §2 | §3 | §4 | §5 | §6 |
|---|---|---|---|---|---|---|
| 021 | Start 100, end 340 | Seek 167 from 150 at byte 20,480 | Strict age threshold, delayed file removal | 60 versus 61 MiB | Last segment rolls at the 11:35 check, gap 33 | Distinguish orders from positions |
| 022 | Full replacements, stable keys | Null vs bytes, snapshot at 3 | Scans bounded at 8, stale c2 | 27 h exceeds 24 h | Reconcile deletes in empty replacement | Rewinding stale state fails |
| 023 | Upload follows roll | Provider, metadata listener, delete-only lab assumptions | Starts 100/300, end 500, 36/84 GiB | Metadata vs data faults | Preserve 167, verify across 299/300 | 350 proves local access only |
| 024 | Compare identities and positions | Four independent incident timelines | Skip vs repeat, aligned and expired | Preserve original evidence | 33 expired, stale key, repair [167,170), 133 bypassed | Reject blanket resets |
| 025 | Call vs completion | Per-partition batches vs broker requests | 4/3/5 batches | 10 ms total, 30,005 ms minimum | Buffer wait vs failures | Linger vs backpressure |
| 026 | Event, key and sequence | Lost reply vs resubmission | In-flight ordering | Java 4.1.2 configuration validation | K17/K18 and provider uncertainty | Six in flight can fail initialization |
| 027 | Position 43 vs durable 42 | Six crash windows | SQLite duplicate suppression | P0 resumes 41, P1 resumes 87 | 330 s vs 200 s | Valid commit skips missing receipt |
| 028 | Only P1 moves, idle member unspecified | Group overrides vs broker defaults | Revocation, loss, late database work | Resume 42/40/41 or verify | Three describe calls | Ownership vs leadership |
| 029 | Output and offsets share a decision | Poll progress including control records | Retry same decision or close | One result vs one or two charges | Hold unknown settlement | Abort leaves running position advanced |
| 030 | Four offsets, three operations | Stop before saving 42 | Five attempts, 4,500 cents | Hold mismatch at 42 | Pay-C pending, 3,700 cents held | Require individual amounts and checkpoint |

### Reproduction and findings

Run `python3 check-storage-delivery.py` in a trusted edition checkout. The [offline checker](check-storage-delivery.py) invokes local worksheets, including temporary SQLite files and child processes. It never invokes the live group command.

- All 11 displayed output blocks matched on Linux Python 3.12.16. Checked 100 sparse seeks, 810 minute positions, 103 size limits, four keyed updates, 1,506 tier classifications, 1,331 checkpoint comparisons, 84 batching configurations and 12 invalid inputs. The new size trial demonstrates why the partition can stay above target after a successful size check.
- Corrected the 026 worksheet. The tagged Java 4.1.2 ProducerConfig checks the in-flight limit before applying automatic disablement for acknowledgements or retries. In a Java 21 harness the validation method and acknowledgement parser with stubbed configuration access and logging matched the revised Python policy in 240 cases. This supersedes the earlier configuration result. The harness excludes client initialization and network traffic.
- All 16 receipt restart combinations, 24 handoffs and 128 SQLite transaction observations passed. Verified four payment stop points both with and without conflict. The parent now checks stopped and held state as well as the successful final ledger and repeat pass.
- Compared both Java examples with the 4.1.2 signatures. Eight paths passed using Java 21 test doubles for empty polls, control-only progress, successful processing and application failure. Five Bash trials with a stub group command checked argument quoting, missing configuration and short-circuiting at each command. All 14 Bash blocks passed syntax checks.
- Matched 596 chapter link occurrences to 274 inventory URLs and all 146 source-review rows to their respective lessons. This is an inventory comparison. The new links include tagged broker and client code and group configuration documentation.

This earlier review was offline. The runtime entry above records subsequent broker checks. External provider behavior, Windows and independent review remain open.

## Follow-up review of 001–010 · December 28, 2026

Rechecked the 60 sections in the 001–010 matrix below against draft `6f4f66d`, including the introductions, worked answers, diagrams, settings and code. Chapters 011–020 were already reviewed on this branch. This second pass leaves detailed coverage at 20/120.

- **001–003.** Added capacity and incident evidence checks. Rechecked the outbox, 201/202 responses, manual queue acknowledgement and group recovery. A Java poll returning 18–20 can advance to 21. For a rebuild ending before 20, save 20 only after the selected results are durable.
- **004–006.** Distinguished the exclusive end from the last record. Checked the lag example, source clocks and retry assumptions. Fixed a version check that accepted Python `True` or `1.0` as version 1. Made the payment worker's explicit next position and the rebuild's input preservation requirements clear. The fictional ledger and 24-hour retry contract are exercise inputs.
- **007–009.** Separated a client connectivity fault from broker failure. Checked the seed fragment, metadata paths and consumer visibility, including polls that advance over control records. Ran Kafka 4.1.0 Java `murmur2`, `toPositive` and `partitionForKey` in isolation. All five fixture values matched. With two partitions, o42, o81 and o90 map to 0, 1 and 0. The supplied o90 location in 008 requires a different routing choice under those assumptions.
- **010.** Specified the creation event being counted. Checked the stable ISR trace, acknowledgements, ELR and maintenance advice. Kafka 4.1.2 `Partition.scala` uses the effective minimum in its at-minimum and below-minimum tests. These are current counts that can decrease.

On a trusted checkout run `python3 check-foundations.py` from this directory. It executes the inline examples. On Linux Python 3.12.16 all eight programs (nine blocks) matched their output. Checks included JSON and seed fixtures, 10,000 backlog projections, 120 observation permutations, six invalid versions, snapshot boundaries, routing and 48 replica combinations. All 34 existing order project tests passed.

The edition checker previously counted 20 review links as extra chapter evidence rows. It now checks the ordered list specifically under Chapter evidence and still checks links throughout the document. It passed on all 120 chapters and rejected missing, duplicate and swapped rows in three separate altered copies.

No live infrastructure, Windows, rendered pages or independent reviewer acceptance is claimed. No publication.

## Detailed review of 011–020 · December 28, 2026

Reviewed from `e20a647` on draft PR #55. Coverage includes 60 timed sections, 17 subheadings, six diagrams, all tables and worked answers, inline examples, six shell helpers, two Python worksheets and the two-document KRaft manifest. The earlier chapter entries describe prior revisions. This pass brings detailed content review to 20/120 chapters. Practical acceptance remains separate.

| Chapter | §1 | §2 | §3 | §4 | §5 | §6 |
|---|---|---|---|---|---|---|
| [011](011-consumer-groups-and-independent-replay.md) | Group isolation | Range without rack matching or static IDs | 304 can repeat after reassignment | 6 live positions, 24 rebuild records, then 21 | Protect input, output and boundaries | Idle members and shared capacity |
| [012](012-read-a-kafka-metadata-snapshot.md) | Valid commits and visible intervals | o42 to P1 on broker 3 | Surviving ISR counts 2/1/2 | Dashboard 34, warehouse 5 | Hold restart, recheck other topics | Separate reduced ISR from measured lag |
| [013](013-build-a-disposable-kubernetes-workspace.md) | Kubernetes and Kafka roles | kind pin and Docker provider | Verify saved configuration against local node | 3250m and 6656 Mi headroom | Preserve state if node remains | 344 Mi shortfall |
| [014](014-select-compatible-releases.md) | API vs broker vs metadata versions | 4.1.2 with 4.1-IV1 | Index vs platform digest | Reject ambiguous Buildx output | Review changed pins and platform | 4.3.0 outside operator row |
| [015](015-install-the-strimzi-cluster-operator.md) | Cluster-wide effects | Bindings and image mappings | Dry run before non-atomic create | Require current, available Deployment | Preserve partial state | CRDs alone cannot show reconciliation |
| [016](016-bootstrap-a-kraft-cluster.md) | Dual-role single node | 600m and 2560 Mi, one 5 Gi claim | Checksum and fresh namespace checks | Match TCP port, Pod UID and readiness | Claim and generation failures | Stale Ready condition |
| [017](017-create-a-topic-and-exchange-keyed-events.md) | o42 to P1, o43 to P2 | Dry run, limited Pod lifetime | Topic ID and dedicated reader group | Three valid orders and ends 0/2/1 | Preserve failed-run evidence | RF 3 infeasible |
| [018](018-rebuild-the-lab-from-a-clean-environment.md) | Fresh identity vs cached images | Inventory is sequential | Ownership before deletion | Compare identities and unsorted evidence | Unknown volume stops cleanup | Two real runs required |
| [019](019-topic-design-and-partition-growth.md) | Lifecycle and ordering contract | Six workers, skew and indivisible partitions | o42 moves 1 to 4 | Three calculator runs | Latest reset risk and cutover | 9,001/s requires seven workers |
| [020](020-replica-placement-and-in-sync-replicas.md) | Zone A shares two P1 replicas | Effective minimum and visibility | P0 meets threshold, P1 and P2 below | All nine zone results | Defer broker 4 restart | Rejoining ISR vs full recovery |

### Checks on the revised examples

- Chapter 011 reproduced the printed output and passed all ten embedded checks on Linux Python 3.12.16. Checked 1,500 assignment combinations (1–50 partitions and 1–30 readers) and eight invalid inputs. Recomputed 012 from the tables. For the 30-record replay, both retention and visibility must cover [200, 230).
- Compared the kind image with v0.32.0 source, Strimzi 1.0.1 with its support row, deployment and CRDs, and the Kafka metadata level with 4.1.2 source. Inspected CLI options, parsing, formatter and routing. The 4.1.2 routing methods match the 009 Java harness. Reproduced all four three-partition destinations. Checked the manifest digest, namespace and version snippets, client Pod fields and validated KafkaNodePool, Kafka and KafkaTopic against the release v1 schemas offline.
- Bash syntax passed for 30 inline blocks and six helpers. Thirty simulated runs exercised the helper chain with stubbed infrastructure commands, actual shell, jq and awk checks, and selected release binding and Deployment fixtures. Included edited kubeconfig, extra node, terminating namespace, failed discovery, conflicting digest lines, zero replicas, failed dry run, wrong endpoint port or UID, missing topic ID, extra append, all six message permutations and teardown refusals. Three permutations passed the order rule. The other three failed as expected.
- Chapter 019 matched the sample output and both alternatives. Checked 10,000 ceiling divisions and rejected six zero inputs. At a fixed balanced load, five workers sharing six partitions can accumulate 78,000 pending events per minute even though the aggregate lower bound is 54,000.
- Chapter 020 matched the sample and all nine zone counts. Checked 168 combinations of seven nonempty ISR sets, four configured minimums, three acknowledgement choices and two leader states, plus six invalid inputs. The previous model incorrectly rejected a full three-member ISR when the configured minimum was four. The tagged broker implementation caps the effective minimum at three in that example. Added the implementation to both CSV inventories. Historical audit totals below describe their original revisions.

### Practical acceptance at the earlier review revision

Docker, kind and kubectl were unavailable here. No actual cluster was created or deleted. Current Quay tag bindings, image pulls and runtime builds, full upstream installation, admission, storage, reconciliation, message exchange, teardown and two independent rebuilds remain unverified. The registry check used fixtures. Windows/WSL, security review, independent review, rendered diagrams and publication remain open.

## Detailed review of 001–010 · December 28, 2026

Starting revision `6f33bd4` on the Edition 2 draft. Reviewed the introductions, 60 timed sections, 23 subordinate headings, tables, diagrams, examples, settings, worked answers and references. The six columns below follow each chapter in order. They summarize the checks and amended assumptions. The December 24 entries below describe the earlier versions.

| Chapter | §1 | §2 | §3 | §4 | §5 | §6 |
|---|---|---|---|---|---|---|
| [001](001-what-is-apache-kafka.md) | Database and publish gap | Shared failure domain | Count 1, 2, 2 and replay | Two leaders and four replicas | B down leaves A and C, partition 1 needs election | Independent readers and retained input |
| [002](002-when-a-business-event-becomes-a-record.md) | Commands, facts, refund identity | Outbox transaction and retry | Key bytes, headers, UTC and nine-second delay | Three arrivals, two IDs, conflict rejected | Ledger determines captures | Coordinate reuse after truncation |
| [003](003-requests-queues-and-replayable-logs.md) | Checkout persistence before reply | 201/202, manual acknowledgement, poll vs commit | 18/19/21 starts, reset only if needed | Two sends, expired input rejected | Exclusive boundaries, isolated sink, durable handoff | Shared assignments and missing 18 |
| [004](004-latency-throughput-and-backlog.md) | Latency, completions and capacity | 90,000 peak, 45,000 halfway, 300 s recovery | 40 + 10 positions vs client window maximum | 1,100/s needed, 36,000 left at 900/s | Independent partition limits and downstream load | Equal rates preserve backlog |
| [005](005-partial-failures-time-and-event-ordering.md) | Lost request vs lost reply | Clock skew gives apparent −3 s | Retry ordering, keyed routing and duplicate evidence | B reversed, A repeated, missing b1 rejected | Rebuild without payment effects | Versions vs cross-partition offsets |
| [006](006-design-an-order-event-stream.md) | Three records, one ledger capture, hypothetical 24 h protection | Separate groups and permissions | Recover c7 under r9 then commit 78 | 54,000 at restart, 180 s drain, 300 s total, 27 h input age | Estimate measured from restart | Diagram, answer key, late inputs and safety veto |
| [007](007-clusters-brokers-and-client-discovery.md) | Broker vs controller | Seed pair, leader IDs 2/3/1, protocol selection | Advertised DNS failure vs election | A via 2, B no seed, C no leader route, D/E reach 2 | Network, trust, identity and authorization | Cached vs new connections |
| [008](008-topics-partitions-and-offsets.md) | Two distinct records at 18 | Next writes 21 and 20 | Poll to 20, commit and restart | Exact, gap, expired, end and beyond-end cases | All three snapshots and boundaries | Preserve coordinates and check visibility |
| [009](009-keys-and-partition-selection.md) | Per-order vs customer vs constant | Explicit, custom, keyed and sticky precedence | UTF-8 and all routing numbers | o42 moves 1 to 0, prior data remains | Fence writers, reconcile, 12,000/min growth | Serializer and metadata differences |
| [010](010-partition-leaders-followers-and-replication.md) | Nine replicas, one logical write | Offset 21, fetch 22 and stable ISR | Acknowledgements, idempotence and visibility | A waits, B/C/F meet condition, D below minimum, E no leader | Pause restart in C, check all three partition counts and ELR | Under-replicated success at two ISR |

### Evidence and limits

- Compared the lessons with the references at the end of each chapter. Kafka behavior follows the 4.1 documentation and tagged 4.1.0 Java code for routing. Additional implementation checks covered `StringSerializer.serialize`, `CompletedFetch` and `Partition.updateFollowerFetchState`. The KafkaConsumer API describes position changes on poll. The LogTruncationException API explains divergent offsets. The producer configuration describes incompatible idempotence settings. The ELR guide distinguishes new clusters from upgrades.
- Rechecked HTTP status semantics, RabbitMQ manual redelivery, AWS outbox and request identity guidance and Google SRE monitoring guidance. The payment contract, incident timelines and workload rates are assumptions. The calculations and decisions apply to those assumptions.
- Ran all nine Python blocks as eight programs under Linux Python 3.12.16 with assertions enabled. All eight matched the expected output, including the optional appended tests. Parsed the JSON and compared it to the creation fixture. Checked the properties fragment against both seed addresses. Traced nine diagrams against the examples. Total lesson time is 630 minutes.
- Additional offline tests passed. Compared the backlog function against one-second steps for all four inputs from 0 through 9. Checked all 120 permutations of the five observations, three malformed event values, a conflicting refund, a missing version, the five discovery routes and each snapshot from one position below start through one past end. Tested 48 leader-present combinations of ISR and copied sets containing the leader, plus a contradictory follower-only copy.
- Ran the three tagged Java methods named in 009 in an isolated Java 21 harness. Five nonnegative values and ten destinations matched, including the empty key. This verifies the calculation only.
- Open work includes live broker, queue, network, failure and cleanup behavior, Windows execution, rendered diagrams and site navigation, independent review and publication. No live payment or email actions were performed. See the newer review above for 011–020.

## Technical source review · December 28, 2026

The [source review](source-review.csv) records 132 checks against 87 distinct references across Chapters 001–120. Each row names a reviewed point, a source linked in the chapter and a search term for the relevant passage or implementation. Use the term to locate the context, including adjacent conditions. The lessons at `ff14a45` were the starting point. Rows reflect the changes below.

- **100** · Check CloudWatch group state, committed offsets and group name restrictions when MSK lag disappears.
- **101** · Distinguish legacy and enhanced offset synchronization, verify inactive target groups and check consumer progress separately from replication lag on return.
- **106** · Hold a Standard migration that requires Kafka transactions. Separate producer retry checks from the preview feature on eligible tiers.
- **113** · Distinguish replica and consumer group lag and avoid applying a second rate conversion to CPU data.

This is a targeted review of key claims in every chapter. Other statements, scripts and version combinations remain outside this evidence set. The sources support the mechanisms described. Course thresholds, fictional incidents and release decisions are teaching examples.

## External references · December 28, 2026

Checked all 589 external Markdown links across Chapters 001–120 at `c359b98`. The [audit by destination](external-links.csv) records 268 unique URLs, their chapters, prior addresses where changed and verification evidence. The Azure namespace placeholder is example code.

- Opened 215 web destinations and reviewed page titles or identifying content, including the Python DictReader definition. Opened both Quay manifest pages in a browser and confirmed the digest prefixes and Linux amd64 and arm64 entries. This does not verify current tag bindings.
- Resolved 49 pinned GitHub files by blob ID. Confirmed both directory paths through a child file at the cited revision (060-Deployment-strimzi-cluster-operator.yaml and ProducerFencedException.java).
- Rechecked four replacement destinations. Updated Grafana dashboard import in 056, AKS zone and disk guidance in 104 and the 2023 AWS recovery objectives reference in 074, 078 and 119. Kept version-specific teaching references. No unresolved destinations remain in this snapshot.

## Edition-wide review · December 27, 2026

**Draft complete. Publication pending.** This pass covers the Edition 2 tree at `d2aa461` plus the corrections below. Existing chapter entries describe earlier checks. They do not establish a live deployment.

### Reproduce the offline review

From the edition directory in a full checkout, use Python 3.11+ and Bash. The [structural checker](check-edition.py) needs the parent Kafka README for two navigation targets. It checks the inline Markdown links and heading forms used here. It does not render the site or visit web addresses.

```bash
python3 check-edition.py
python3 -m unittest test_orders_replicas test_orders_audit test_orders_peak test_orders_recovery
```

| Scope | Result |
|---|---|
| Navigation | All 120 titles, ordered map and tracker paths, part links and adjacent lessons checked. No missing local targets or fragments detected. |
| Scheduling | Section totals agree with chapter headers. Seven 90-minute and 113 60-minute lessons total 7,410 minutes. Corrected the curriculum estimate for the thirteen shorter checkpoints. |
| Syntax | Compiled Python sources and checked Bash files and fenced Bash examples. Parsed JSON, JSON Lines and Avro JSON. Separately parsed three YAML files and 13 YAML examples with PyYAML. Parsing does not validate server schemas. |
| Regression | Ran 188 distinct standalone Python command lines from the lessons with local files. 177 exited successfully. Expected nonzero results covered evidence review, metadata gaps and epoch regression, a freshness breach, payment conflict, placement drift and five restore faults. Exit status alone does not verify every printed answer. |
| Additional checks | Ran the Chapter 064 upgrade worksheet and Chapter 095 rejection and correction examples. Matched the Chapter 016 manifest digest to its helper. All 34 order project tests passed on Python 3.12.16. |
| Technical correction | Chapter 116 now rejects broker sets incompatible with the three-node lab, contradictory fields, reassignment rows, deletion markers and conflicting topic summaries. Compared the fields with Kafka 4.1.2 TopicCommand. Seven regression tests cover healthy and rejected reports. |

### Remaining publication checks

- [ ] Complete the source-to-claim review, including version-sensitive cloud and operator guidance. Link availability alone does not establish technical accuracy.
- [ ] Verify rendered navigation, code blocks and diagrams on a preview build. Confirm the archived source and migration table remain reachable.
- [ ] Complete or explicitly document outstanding live Kafka, Kubernetes, CDC, security, cloud, load and recovery exercises. Keep offline examples separate from operational evidence.
- [ ] Review unresolved risks, access controls and cleanup instructions with the release owner before publication.

## Chapter evidence

| Chapters | Draft | Reference review | Execution | Publication |
|---|---|---|---|---|
| [001](001-what-is-apache-kafka.md) | Written | Four sources checked | Paper scenarios reviewed | Pending |
| [002](002-when-a-business-event-becomes-a-record.md) | Written | Five sources checked | Offline Python checks passed | Pending |
| [003](003-requests-queues-and-replayable-logs.md) | Written | Six sources checked | Offline Python checks passed | Pending |
| [004](004-latency-throughput-and-backlog.md) | Written | Four sources checked | Offline arithmetic and Python checks passed | Pending |
| [005](005-partial-failures-time-and-event-ordering.md) | Written | Five sources checked | Offline Python checks passed | Pending |
| [006](006-design-an-order-event-stream.md) | Written | Five sources checked | Paper assessment and offline checks | Pending |
| [007](007-clusters-brokers-and-client-discovery.md) | Written | Four sources checked | Offline routing model passed | Pending |
| [008](008-topics-partitions-and-offsets.md) | Written | Four sources checked | Offline snapshot checks passed | Pending |
| [009](009-keys-and-partition-selection.md) | Written | Six sources checked | Java and Python routing checks passed | Pending |
| [010](010-partition-leaders-followers-and-replication.md) | Written | Five sources checked | Offline replication checks passed | Pending |
| [011](011-consumer-groups-and-independent-replay.md) | Written | Four sources checked | Offline group and replay checks passed | Pending |
| [012](012-read-a-kafka-metadata-snapshot.md) | Written | Five sources checked | Offline assessment checks passed | Pending |
| [013](013-build-a-disposable-kubernetes-workspace.md) | Written | Workspace sources checked | Bash and simulated checks passed | Pending |
| [014](014-select-compatible-releases.md) | Written | Release matrix, tagged source and registry checked | Offline checker tests passed | Pending |
| [015](015-install-the-strimzi-cluster-operator.md) | Written | Strimzi 1.0.1 and Kubernetes references reviewed | 13 simulated cases passed | Pending |
| [016](016-bootstrap-a-kraft-cluster.md) | Written | Tagged CRDs and official references checked | Two schemas and 18 simulated cases passed | Pending |
| [017](017-create-a-topic-and-exchange-keyed-events.md) | Written | Tagged Kafka CLI and Strimzi schema checked | 20 simulated cases passed | Pending |
| [018](018-rebuild-the-lab-from-a-clean-environment.md) | Written | Lifecycle, identity, storage and ordering reviewed | 9 simulated inventory cases and 20 event regression cases passed | Pending |
| [019](019-topic-design-and-partition-growth.md) | Written | Kafka 4.1 operations and client settings reviewed | 18 offline calculator cases passed | Pending |
| [020](020-replica-placement-and-in-sync-replicas.md) | Written | Kafka 4.1 rack placement, minimum ISR, acknowledgements and ELR reviewed | Offline worksheet and outage matrix checked | Pending |
| [021](021-log-segments-indexes-and-retention.md) | Written | Kafka 4.1 log, topic and broker documentation reviewed | 956 worksheet checks passed | Pending |
| [022](022-compaction-tombstones-and-state-reconstruction.md) | Written | Kafka 4.1 compaction and tombstone retention reviewed | 4,096 offline histories and four restore scenarios passed | Pending |
| [023](023-tiered-storage-and-remote-reads.md) | Written | Kafka 4.1 tiering requirements and lab manifest checked | 1,506 offline classifications and four invalid calls passed | Pending |
| [024](024-investigate-missing-history.md) | Written | Kafka 4.1 storage and consumer semantics reviewed | Four offline cases and 1,331 checkpoint combinations checked | Pending |
| [025](025-producer-buffers-batching-and-acknowledgements.md) | Written | Kafka 4.1 producer API, configuration and monitoring reviewed | 2,240 offline batch comparisons passed | Pending |
| [026](026-retries-idempotence-and-ordering.md) | Written | Kafka 4.1 producer settings, session scope and batch sequences reviewed | 240 configurations matched Java validation logic offline | Pending |
| [027](027-consumer-polling-and-offset-commits.md) | Written | Java consumer API, poll settings and SQLite conflict handling reviewed | 16 restart combinations and four invalid boundaries passed | Pending |
| [028](028-group-coordination-and-rebalancing.md) | Written | Kafka 4.1 group protocols, callbacks and CLI reviewed | 24 simulated handoff cases and eight Python CLI calls passed | Pending |
| [029](029-transactions-and-external-side-effects.md) | Written | Kafka 4.1 transaction API, visibility and recovery reviewed | 128 SQLite checkpoints across 32 sequences passed | Pending |
| [030](030-replay-a-failed-payment-workflow.md) | Written | Kafka recovery and SQLite duplicate handling reviewed | 13 offline command cases passed | Pending |
| [031](031-controller-roles-and-quorum-membership.md) | Written | Kafka 4.1 KRaft roles, membership and discovery reviewed | 1,032 offline voter scenarios passed | Pending |
| [032](032-metadata-records-snapshots-and-epochs.md) | Written | Kafka 4.1 snapshot operations, KIP-630 and KIP-595 reviewed | Six replay boundaries and 60 fault placements passed | Pending |
| [033](033-quorum-elections-and-majority-loss.md) | Written | Kafka 4.1 quorum rules, KIP-595 and outage behavior reviewed | 5,312 offline connectivity cases passed | Pending |
| [034](034-inspect-quorum-health.md) | Written | Kafka 4.1 quorum commands, replica timestamps and metrics reviewed | 441 lag comparisons and ten rejected samples checked | Pending |
| [035](035-controller-maintenance-and-membership-changes.md) | Written | Kafka 4.1 restart planning and dynamic membership sequence reviewed | 2,048 plan combinations, epoch change and nine examples passed | Pending |
| [036](036-diagnose-a-stalled-metadata-change.md) | Written | KRaft, topic visibility and offline partition evidence reviewed | 81 offline evidence combinations and eight CLI calls passed | Pending |
| [037](037-reconciliation-and-resource-ownership.md) | Written | Strimzi 1.0.1 status, ownership and course manifest reviewed | Nine simulated inspection cases passed | Pending |
| [038](038-node-pools-scheduling-and-rack-awareness.md) | Written | Strimzi rack and scheduling fields, worker and ISR mapping reviewed | 216 offline combinations and six invalid inputs passed | Pending |
| [039](039-persistent-volumes-and-reclaim-policies.md) | Written | Strimzi claim handling and Kubernetes reclaim rules reviewed | 15 simulated inspection cases passed | Pending |
| [040](040-requests-limits-and-disruption-budgets.md) | Written | Strimzi 1.0.1 PDB generation, Drain Cleaner and Kubernetes scheduling reviewed | 2,304 drain scenarios including controller quorum passed | Pending |
| [041](041-scaling-and-partition-reassignment.md) | Written | Strimzi 1.0.1 broker scaling, Cruise Control and Kafka 4.1 reassignment reviewed | 480 offline budget combinations and ten invalid inputs passed | Pending |
| [042](042-review-a-maintenance-window.md) | Written | Kubernetes drain and PV affinity, Kafka minimum ISR and Strimzi handoff reviewed | Eight synthetic observations and placement arithmetic checked offline | Pending |
| [043](043-listeners-dns-and-network-policies.md) | Written | Kafka listeners, Kubernetes DNS and policy selectors, Strimzi peers and kcat reviewed | Bash syntax and 11 simulated cases passed | Pending |
| [044](044-tls-trust-identity-and-certificate-rotation.md) | Written | Kafka TLS, Strimzi CAs and OpenSSL verification reviewed | Nine local TLS cases and two purpose checks passed | Pending |
| [045](045-sasl-scram-and-oauth.md) | Written | Kafka SASL, Strimzi authentication and RFC 6750 reviewed | 540 timing cases and nine invalid inputs passed | Pending |
| [046](046-acls-and-tenant-isolation.md) | Written | Kafka ACLs, operation implications and Strimzi simple authorization reviewed | 86 model checks and wildcard regression passed | Pending |
| [047](047-privacy-retention-and-audit-evidence.md) | Written | Kafka retention, compaction, Connect errors and OWASP logging reviewed | 240 field combinations and 12 register scenarios passed | Pending |
| [048](048-rotate-a-client-identity.md) | Written | Kafka SCRAM, reauthentication, ACL matching and Strimzi user management reviewed | 87 ledger cases and 81 scenario combinations passed | Pending |
| [049](049-workload-profiles-and-benchmark-design.md) | Written | Kafka producer settings, monitoring, ISR and sampling reviewed | 500 percentile, 100 payload, three threshold and seven invalid cases passed | Pending |
| [050](050-producer-batching-and-compression.md) | Written | Kafka producer settings, metrics, topic compression and Python gzip reviewed | Four local compression cases and 504 block round trips passed | Pending |
| [051](051-consumer-fetch-tuning-and-parallelism.md) | Written | Kafka consumer fetch settings, lag metrics, group membership and offset handling reviewed | 500 simulated cases, eight invalid inputs and two capacity boundaries passed | Pending |
| [052](052-broker-cpu-jvm-network-and-disk.md) | Written | Kafka metrics, page cache, JVM pauses and Linux device statistics reviewed | 117 invalid datasets, row ordering, thresholds and zero baseline checked | Pending |
| [053](053-storage-forecasting-and-cloud-cost.md) | Written | Kafka retention, replication throttles and billing categories reviewed | 432 sizing scenarios and 11 invalid inputs passed | Pending |
| [054](054-defend-a-capacity-recommendation.md) | Written | Kafka ISR limits, monitoring and replica throttles reviewed | 486 combinations and 24 missing or duplicate trial cases passed | Pending |
| [055](055-jmx-prometheus-and-metric-collection.md) | Written | Kafka MBeans, Strimzi JMX Exporter and Prometheus collection reviewed | 49 adjacent-slot combinations and 136 invalid inputs passed | Pending |
| [056](056-broker-and-controller-dashboards.md) | Written | Kafka controller and broker metrics, Grafana JSON and Prometheus matching reviewed | 12 panels, 66 layout pairs and shell syntax checked offline | Pending |
| [057](057-client-lag-and-event-freshness.md) | Written | Kafka consumer position, group lag, timestamp settings and Prometheus time reviewed | 128 completion patterns and 64 invalid ledgers passed | Pending |
| [058](058-logs-traces-and-opentelemetry.md) | Written | OpenTelemetry messaging links, Kafka conventions, log fields and W3C context reviewed | 24 orderings, 52 negative cases and diagnostic output checked | Pending |
| [059](059-service-objectives-error-budgets-and-burn-rates.md) | Written | Google SRE objectives and Prometheus alert semantics reviewed | 4,096 combinations, three traffic edge cases, six invalid inputs and YAML structure checked | Pending |
| [060](060-detect-a-delayed-order-pipeline.md) | Written | Burn rates, Prometheus evaluation and Kafka recovery position reviewed | 34 slots, 170 telemetry cases, 136 invalid inputs and three fault exercises passed | Pending |
| [061](061-configuration-sources-and-dynamic-changes.md) | Written | Kafka broker precedence, thread resize limits, Admin API sources and Strimzi ownership reviewed | 512 combinations, 15 invalid values, four boundaries and shell syntax checked | Pending |
| [062](062-topic-and-consumer-group-administration.md) | Written | Kafka group state, offset semantics, dry-run and export source reviewed | 828 combinations, 14 invalid file pairs and Bash syntax checked | Pending |
| [063](063-rolling-maintenance-and-broker-recovery.md) | Written | Kafka shutdown, ISR, quorum, CLI options and Strimzi rolling updates reviewed | 1,296 health combinations, 54 invalid observations, three faults and Bash syntax checked | Pending |
| [064](064-version-upgrades-and-feature-levels.md) | Written | Kafka KRaft features and Strimzi version support and upgrade sequence reviewed | 4,608 decisions, 12 invalid inventories and Bash syntax checked | Pending |
| [065](065-backup-scope-and-restore-rehearsal.md) | Written | Kafka topic settings, replication, consumer positions and KRaft scope reviewed | Local file rehearsal, five faults and input checks passed | Pending |
| [066](066-execute-a-controlled-change.md) | Written | Java producer batching, timeouts, monitoring and shutdown reviewed | Four synthetic scenarios and 320 decision combinations passed | Pending |
| [067](067-triage-escalation-and-incident-command.md) | Written | Group offsets, client lag metrics and incident roles reviewed | 11 timeline cutoffs, seven partition gap pairs and 15 invalid cases checked | Pending |
| [068](068-broker-quorum-and-storage-failures.md) | Written | Kafka 4.1 quorum, replica metrics, minimum ISR and CLI options reviewed | 315 diagnostic combinations, 18 invalid inputs and Bash syntax checked | Pending |
| [069](069-producer-errors-and-consumer-stalls.md) | Written | Producer deadlines, consumer positions, polling and client metrics reviewed | 24 producer cases, 150 consistent and 618 inconsistent consumer snapshots checked | Pending |
| [070](070-dns-tls-authentication-and-authorization-errors.md) | Written | Kafka listeners, TLS, SASL, ACLs and exception types reviewed | 36 stage combinations, 18 unresolved cases and 10 invalid inputs checked | Pending |
| [071](071-recovery-verification-and-blameless-reviews.md) | Written | Kafka positions, lag and blameless review practices checked | 512 combinations, eight invalid cases and three worksheet edits checked | Pending |
| [072](072-run-an-on-call-simulation.md) | Written | Group access, committed offsets and incident command reviewed | Five rounds, 27 evidence entries, 12 invalid inputs and recovery calculations checked | Pending |
| [073](073-availability-zones-and-correlated-failures.md) | Written | Kafka rack awareness, controller majority and ISR requirements reviewed | 256 modeled combinations, 12 invalid inputs and three variations checked | Pending |
| [074](074-recovery-objectives-and-replication-strategy.md) | Written | Recovery objectives, source acknowledgements and cross-cluster mirroring reviewed | 1,250 combinations, 12 invalid inputs and three variations checked | Pending |
| [075](075-mirrormaker-2-and-offset-translation.md) | Written | Kafka 4.1.2 translation, checkpoint filtering and group synchronization reviewed | 800 modeled combinations, nine restart positions and eight invalid inputs checked | Pending |
| [076](076-cutover-fencing-and-failback.md) | Written | Kafka transactional fencing scope and remote topic names reviewed | 640 activation combinations, 40 admission cases and three variations checked | Pending |
| [077](077-safe-failure-injection-and-game-days.md) | Written | Kafka pause, polling, reassignment, lag metrics and stop conditions reviewed | Seven scenarios, 480 decisions, 16 invalid inputs and three boundary examples checked | Pending |
| [078](078-rehearse-a-regional-outage.md) | Written | Recovery objectives, mirrored topics and target group synchronization reviewed | Four stages, 16 activation decisions, 256 objective combinations and 144 ID checks passed | Pending |
| [079](079-workers-tasks-and-internal-topics.md) | Written | Distributed Connect state, source offsets, rebalance delay and REST paths reviewed | 2,431 restart combinations, eight invalid inputs and three scenarios checked | Pending |
| [080](080-source-and-sink-connector-lifecycles.md) | Written | Source and sink task lifecycle and converter behavior reviewed | Four SQLite scenarios, 12 rejected records and conflict exercise checked | Pending |
| [081](081-debezium-snapshots-and-transaction-logs.md) | Written | PostgreSQL snapshot handoff, logical decoding, replica identity and event types reviewed | Three SQLite scenarios, rollback, event sequences and final states checked | Pending |
| [082](082-backpressure-retries-and-dead-letter-queues.md) | Written | Connect retry handling, sink batch redelivery, DLQ reporting and metrics reviewed | Five scenarios, 400 policy combinations and backlog calculations checked | Pending |
| [083](083-database-log-retention-and-restart-safety.md) | Written | PostgreSQL 17 slot fields, WAL functions, retention and Debezium restart guidance reviewed | 1,080 estimates, 12 safety checks and nine invalid inputs checked | Pending |
| [084](084-recover-a-stalled-cdc-pipeline.md) | Written | Connect status, CDC deletes, slot status and SQLite triggers reviewed | Six SQLite cases, rollback, repeat delivery and conflicting IDs checked | Pending |
| [085](085-event-contracts-and-schema-registries.md) | Written | Avro, Protobuf, JSON Schema and registry subject guidance reviewed | Eight examples, 21 additional JSON inputs, ledger exercise and static field comparisons checked | Pending |
| [086](086-compatibility-and-rollout-order.md) | Written | Registry compatibility, subject history and JSON content models reviewed | 84 input combinations, two reader matrices and replay outputs checked | Pending |
| [087](087-streams-topologies-and-repartitioning.md) | Written | Kafka Streams 4.1.2 DSL, task ownership and internal topics reviewed | 2,592 routing checks, seven invalid cases and skew exercise passed | Pending |
| [088](088-event-time-windows-and-joins.md) | Written | Kafka Streams 4.1.2 fixed-window closure, join boundaries and partitioning reviewed | 300 window cases, 1,803 join checks and three grace settings passed | Pending |
| [089](089-state-stores-changelogs-and-transactions.md) | Written | Kafka Streams restoration, transaction scope and consumer isolation reviewed | 256 simulated crash combinations and five SQLite scenarios checked | Pending |
| [090](090-recover-a-stateful-application.md) | Written | State restoration, internal topics, committed reads and reset behavior reviewed | 800 replay combinations and six SQLite scenarios checked | Pending |
| [091](091-operational-toil-and-automation-boundaries.md) | Written | Toil, lag reporting and offset reset boundaries reviewed | Ten offline cases, threshold variation and effort estimates checked | Pending |
| [092](092-bash-and-python-health-checks.md) | Written | Lag, target checks, process timeout and exit handling reviewed | 24 offline integration checks passed on Linux | Pending |
| [093](093-terraform-state-and-infrastructure-ownership.md) | Written | State bindings, locking, action order and ownership reviewed | 17 offline checks and three fixture variations passed | Pending |
| [094](094-argo-cd-reconciliation-and-drift.md) | Written | Argo CD sync, Strimzi generation and Kafka expansion reviewed | Seven snapshots and eight extra checks passed offline | Pending |
| [095](095-ci-policy-checks-and-progressive-delivery.md) | Written | Retention, manifest policy, dry runs and canary design reviewed | 20 offline checks, examples and capacity arithmetic passed | Pending |
| [096](096-recover-from-a-failed-release.md) | Written | Targeted revert, convergence, replay and reconciliation reviewed | Temporary Git revert, 12 scenarios and boundary exercise passed | Pending |
| [097](097-eks-with-strimzi-and-amazon-msk.md) | Written | EKS managed nodes, Strimzi, MSK Standard and ISR thresholds reviewed | 144 offline combinations and six invalid inputs passed | Pending |
| [098](098-vpc-connectivity-and-client-identity.md) | Written | Same-VPC connectivity, EKS Pod Identity and MSK IAM group consumption reviewed | 12 offline scenarios and five permission omissions passed | Pending |
| [099](099-provisioning-and-configuration.md) | Written | MSK Standard version selection, placement, storage and configuration reviewed | 60 boundary checks and six invalid inputs passed offline | Pending |
| [100](100-cloudwatch-scaling-and-spend.md) | Written | CloudWatch dimensions, scaling options and Standard broker pricing units reviewed | Eight results and ten invalid inputs checked offline | Pending |
| [101](101-maintenance-and-regional-recovery.md) | Written | Rolling maintenance, active-passive replication, offset translation and failback reviewed | 12 offline scenarios and nine RPO/RTO boundary checks passed | Pending |
| [102](102-review-an-aws-deployment.md) | Written | AWS connectivity, incident response and two-Region cost assessment reviewed | Eleven decisions and two subtotals checked, five prior labs rerun | Pending |
| [103](103-aks-with-strimzi-and-azure-event-hubs.md) | Written | AKS ownership, Strimzi, Kafka protocol and Event Hubs Standard limits reviewed | Ten offline scenarios and six invalid inputs passed | Pending |
| [104](104-aks-networking-storage-and-placement.md) | Written | AKS listener paths, zonal disks, scheduling and replica placement reviewed | 512 zone combinations and nine offline scenarios passed | Pending |
| [105](105-microsoft-entra-id-tls-and-authorization.md) | Written | Entra Workload ID, Event Hubs roles, TLS and Strimzi ACLs reviewed | 13 offline scenarios and 24 grant combinations passed | Pending |
| [106](106-kafka-client-compatibility-and-migration.md) | Written | Producer, consumer and admin test plans, Event Hubs limitations and reconciliation reviewed | 12 synthetic scenarios and 720 event permutations checked | Pending |
| [107](107-azure-monitor-capacity-and-resilience.md) | Written | Azure Monitor metrics, TU sizing, cost drivers and regional recovery reviewed | 36 boundaries, four invalid inputs, two profiles and three estimates passed offline | Pending |
| [108](108-review-an-azure-migration.md) | Written | Compatibility gaps, cutover criteria and fallback after target writes reviewed | 16 scenarios and 48 replay combinations passed, five preceding labs rerun | Pending |
| [109](109-gke-with-strimzi-and-managed-service-for-apache-kafka.md) | Written | GKE, Strimzi and managed Kafka infrastructure, upgrades and client ownership reviewed | Eight handoffs and 324 evidence combinations passed offline | Pending |
| [110](110-gke-placement-and-networking.md) | Written | GKE placement, volume topology, internal listeners and managed Kafka private connectivity reviewed | 512 path combinations and six invalid inputs passed offline | Pending |
| [111](111-iam-tls-and-kafka-permissions.md) | Written | Managed Kafka IAM, SASL, mTLS, resource ACL defaults and Strimzi comparison reviewed | 13 scenarios and 81 evidence combinations passed offline | Pending |
| [112](112-managed-provisioning-and-client-compatibility.md) | Written | Managed Kafka capacity, broker allocation, private endpoints, client tests and monitoring reviewed | 12 scenarios and 72 boundary checks passed offline | Pending |
| [113](113-cloud-monitoring-capacity-and-cost.md) | Written | Cloud Monitoring metric types, regional quota and DCU charges reviewed | 90 boundaries, six invalid cases, two samples and four estimates verified offline | Pending |
| [114](114-review-a-google-cloud-deployment.md) | Written | Incident response, zonal ISR analysis and cleanup evidence reviewed | 288 zone combinations and five cleanup scenarios passed, five preceding labs rerun | Pending |
| [115](115-business-requirements-and-architecture-decisions.md) | Written | Project ownership, event contract, CDC, load and recovery targets reviewed | 108 workload combinations and 35 invalid briefs checked offline | Pending |
| [116](116-build-the-order-platform.md) | Written | Deployment and source transaction reviewed | YAML, Bash syntax and replica fixtures checked offline | Pending |
| [117](117-integrate-cdc-and-streaming-analytics.md) | Written | CDC mapping and bounded replay reviewed | Ten local tests and three simulated capture cases passed | Pending |
| [118](118-operate-under-peak-load.md) | Written | Peak delay and incident response reviewed | Nine tests and three simulated workloads passed expected checks | Pending |
| [119](119-upgrade-and-recover-the-platform.md) | Written | Upgrade sequence and recovery criteria reviewed | Eight tests and four simulated timelines checked | Pending |
| [120](120-defend-the-production-readiness-decision.md) | Written | Project targets and assessment rubric reviewed | 27 project tests passed offline and decision arithmetic checked | Pending |

## 001 · December 24, 2026

- Added a beginner introduction before the first record exercise. Checked the definitions, server roles and partition leadership against the linked Apache Kafka and AWS sources.
- Reviewed the three-event count and broker placement exercise. The exercise assumes independent broker hosts, caught-up followers and available controllers. No live failure was induced.
- Moved the prior lessons to 002 and 003. Combined partial failure and ordering in planned Chapter 005 to preserve the 120-chapter structure. See [learning progression](CURRICULUM.md#from-beginner-to-professional).

## 002 · December 24, 2026

- Reviewed Kafka 4.1 event, key, timestamp, offset and producer retry semantics against the four Apache references in the lesson. Checked the dual-write and duplicate caveats against AWS transactional outbox guidance.
- Ran the two Python blocks together under Python 3.12.16 with assertions enabled. Observed `arrivals=3 distinct_events=2 repeats=1` and `8 checks passed`. Confirmed that the JSON value equals the Python creation fixture.
- Positive cases covered fixture counts, empty input, two distinct facts and an additional repeat. Negative cases covered a mismatched key, empty ID, missing UTC offset and a conflicting payload.
- The fixture models decoded records. No Kafka cluster, payment provider or Kubernetes environment was involved. Windows execution, independent review and security review remain unverified.
- Editorial decision — introduce event identity before broker setup. Preserve the source edition and revisit its deployment examples in Part 03.

## 003 · December 24, 2026

- Reviewed HTTP 201 and 202 against RFC 9110, manual acknowledgement and redelivery against the RabbitMQ work queue tutorial, and consumer assignment, commits, reset policy and retention against the four Kafka 4.1 references.
- Ran the embedded Python exercise under Python 3.12.16. Seven assertions and the expired-offset exception check passed. Output matched the lesson, including two delivery attempts, zero dashboard records, two analytics records and three rebuild records.
- Preserved the Chapter 002 offsets and event IDs. The queue and partition are in-memory models. No live HTTP, RabbitMQ, Kafka or email services were tested. Independent review and security review remain open.

## 004 · December 24, 2026

- Checked consumer metrics, committed positions, offset gaps and group report columns against Apache Kafka 4.1 documentation. Reviewed the monitoring discussion against Google SRE guidance.
- Python 3.12.16 reproduced the printed output and passed all ten embedded checks. Compared remaining backlog with a separate simulation that adds arrivals and removes up to capacity once per second. All 10,000 combinations of initial backlog, arrivals, capacity and duration from 0 through 9 matched.
- Verified the three-minute exercise. At 600 arrivals per second, capacity of 900 leaves 36,000 pending after 180 seconds. Capacity of 1,100 clears the backlog in exactly 180 seconds.
- The constant-rate model uses synthetic inputs. Live Kafka metrics, production performance, Windows execution and independent review remain unverified.

## 005 · December 24, 2026

- Checked ambiguous publication outcomes, partition order, record timestamps, retry scope and ordering constraints against five Apache Kafka 4.1 references.
- Python 3.12.16 reproduced the expected output and passed eight checks. Removing row 3 also triggered the expected incomplete-history error.
- All 120 permutations of the five observations yielded the same source histories and one repeated copy. This tests the offline reconstruction algorithm under the stated version contract. Some permutations cannot occur in a single forward partition read.
- Synthetic fixtures only. Live broker failure, application retries, Windows execution and independent review remain unverified.

## 006 · December 24, 2026

- Reviewed keyed routing, independent groups, committed positions, external effects, retention and retry identity against the five linked sources. The 24-hour provider protection period is a case assumption.
- Verified the fixture has three positions, two distinct facts and one referenced capture. The supplied provider ledger separately confirms one capture. Checked the next request offset, replay window, section timings and ten-point rubric.
- A one-second simulation confirmed 54,000 pending at restart, clearance in 180 more seconds and no reduction at equal rates. Re-ran the 34 embedded Python checks in Chapters 002–005 and checked relative navigation across all six lessons.
- Part 01 has six drafts. No live Kafka, provider, independent review or publication sign-off is claimed.

## 007 · December 24, 2026

- Reviewed producer bootstrap and metadata refresh, advertised addresses, direct partition leader routing and KRaft roles against the four Apache Kafka 4.1 references.
- Python 3.12.16 reproduced the expected output and passed ten embedded assertions. Checked all five paper cases against the model, including a reachable leader with no available seed and a change in leadership.
- The exercise uses supplied metadata and simulated reachability. No live network, broker election, authentication, write or Windows execution was tested. Independent review remains pending.

## 008 · December 24, 2026

- Checked partition ordering, current and committed positions, compaction gaps and offset reset behavior against four Apache Kafka 4.1 references.
- Python 3.12.16 reproduced the expected output. All ten embedded assertions passed. The six paper cases agreed with the model, including the distinction between an exact match and a later surviving record.
- The fixed snapshots model visible records without automatic resets. Live Kafka reads, cleanup, transactions, Windows execution and independent review remain unverified.

## 009 · December 24, 2026

- Reviewed key handling, explicit targeting, sticky batching, partition ordering and expansion. The [ProducerRecord overview](https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/producer/ProducerRecord.html) describes keyless routing as round-robin. For the 4.1.0 default Java producer, the configuration guide and tagged implementation support sticky batching.
- Ran the tagged partitionForKey, murmur2 and toPositive methods in an isolated Java 21 harness. Verified four UTF-8 order keys plus the empty string with three and four partitions. All ten destinations agreed with the Python model. Checked every numerical row of the lesson table.
- Python 3.12.16 reproduced the displayed output and passed ten embedded assertions. The model uses supplied values. Live Kafka traffic, keyless batch behavior, migration, Windows execution and independent review remain unverified.

## 010 · December 24, 2026

- Reviewed follower replication, ISR membership, minimum ISR, producer acknowledgements, monitoring and election caveats against five Apache Kafka 4.1 references.
- Python 3.12.16 reproduced the expected output and passed ten assertions. All six paper snapshots matched the Python fixtures. Checked the 60-minute section total.
- The model assumes stable ISR membership, replication factor three, minimum ISR two and acks=all. Live broker failures, election timing, Windows execution and independent review remain unverified.

## 011 · December 24, 2026

- Reviewed automatic assignment, independent group progress, the classic range assignor, rebalancing and offset reset behavior against four Apache Kafka 4.1 references.
- Python 3.12.16 reproduced the printed output and passed ten embedded assertions. Checked the five scaling rows, six partition snapshots and worked answers. Across 600 combinations of 1–30 partitions and 1–20 readers, the single-topic model assigned each partition once, balanced counts within one and produced the expected idle count.
- This is an offline model with consecutive visible offsets. Live coordinator behavior, replay load, Windows execution and independent review remain unverified.

## 012 · December 24, 2026

- Reviewed leader routing, ISR requirements, group reports, saved positions and monitoring against five Kafka 4.1 references.
- Parsed the synthetic tables and verified the key destination, remaining ISR sets, leader change, lag by partition, totals of 34 and 5 positions, and 30-record replay interval. Checked the 90-minute schedule and ten-point rubric.
- Re-ran all 50 embedded Python checks in Chapters 007–011 and compared their output with the published examples in the draft. Checked relative navigation across Part 02.
- Part 02 has six drafts. No live broker maintenance, Kubernetes deployment, Windows execution or independent acceptance was performed for this assessment.

## 013 · December 24, 2026

- Selected kind v0.32.0, its tagged Kubernetes v1.36.1 node image digest and kubectl v1.36.1. Checked the Strimzi compatibility matrix for a candidate combination. The complete deployment version record belongs to Chapter 014 before operator installation.
- Bash 5.2.37 syntax checks passed for [workspace.sh](workspace.sh) and all inline Bash blocks. Parsed the namespace YAML, compared it with the helper and verified the CPU and memory examples.
- Fourteen temporary-directory tests used substituted Docker, kind and kubectl executables. Three success paths covered create, check and delete. Eleven expected refusals covered absent state, a remote endpoint, Docker host override, unexpected kind version, duplicate cluster, readiness timeout, denied Pod creation, missing storage class, missing deletion confirmation, changed node ID and changed context.
- No Docker daemon, kind, kubectl or WSL environment was available for live execution. CLI interoperability, image pulls, resource capacity, storage provisioning, live teardown and independent security review remain open.

## 014 · December 25, 2026

- Checked Strimzi 1.0.1 support for Kubernetes 1.36 and Kafka 4.1.2, the tagged deployment image mapping, Java 21 base recipe, three v1 CRDs and Kafka 4.1-IV1 metadata source. The tagged example uses 4.2.0 and 4.2-IV1. Recorded both multi-platform digest references from the exact Quay tag rows.
- Verified Bash syntax, parsed the YAML fragment and checked the 60-minute schedule. Ten simulated cases passed for [release-check.sh](release-check.sh). These covered amd64, arm64/v8, workspace failure, registry failure, server mismatch, either digest changing, unsupported architecture and two platform mismatches.
- Docker, kind and kubectl were unavailable. Live Buildx output, image pulls, exact Java runtime builds, deployed CRDs, operator readiness, workload execution and security review remain open.

## 015 · December 25, 2026

- Reviewed Strimzi 1.0.1 at commit 833dbbd4fc745678f11ad96ed66571704cd73cd0, including the operator Deployment, namespace bindings, resource requirements and the three course CRDs. Verified Bash syntax for the chapter and [operator.sh](operator.sh).
- Exercised the actual shell transformations with eight selected upstream YAML fixtures, parsed the rendered objects and tested the Deployment checks with jq. Substituted Git retrieval, prerequisites and Kubernetes responses. All 13 scenarios passed, covering plan, install, verify, missing confirmation, failed prerequisites, source mismatch, existing resources, failed dry run, CRD wait, rollout and an incorrect watch setting.
- Full checkout, live server validation, installation, image pulls, RBAC behavior, event inspection, Windows execution and independent security review remain pending. Kafka reconciliation requires the Chapter 016 resources.

## 016 · December 25, 2026

- Compared the single-node design with the Strimzi 1.0.1 example at 833dbbd4fc745678f11ad96ed66571704cd73cd0. Parsed both YAML documents and checked them against the v1 OpenAPI schemas with a Draft 4 validator and a field-name walk. Kubernetes admission and operator logic require live tests.
- Verified Bash syntax, the 60-minute schedule and manifest checksum. Eighteen fixture-based cases covered plan, create, verify, missing confirmation, failed operator prerequisite, existing resources, failed dry run, edited input, timeout, stale generation, false readiness, wrong metadata version, cluster ID mismatch, missing role, absent Pod, pending claim, incorrect port and unavailable endpoint.
- No live Docker, kind or kubectl tools were available. Actual image startup, PVC binding, operator reconciliation, Topic Operator health, network access, Windows execution and independent review remain pending. The single-node design offers no failover.

## 017 · December 25, 2026

- Checked Kafka 4.1.2 console options, key parsing, output format and latest offset reporting against source. Ran the tagged Java partitioning methods locally for o42 and o43 with three partitions. Results were 1 and 2 respectively.
- Validated generated KafkaTopic YAML against the Strimzi 1.0.1 v1 schema offline, parsed client Pod YAML and checked token and deadline settings. Verified Bash syntax and the example output.
- Twenty simulated scenarios covered three valid interleavings, plan mode, incorrect order, repeated, missing and altered records, prerequisite and wait failures, unsuccessful CLI calls, nonempty input and extra appends. Verified cleanup requests for successfully created test Pods.
- No live Kubernetes API admission, image pull, topic reconciliation, Kafka message exchange, Windows execution or real cleanup was tested. The generated KafkaTopic is retained for Chapter 018.

## 018 · December 25, 2026

- Reviewed the two-run assessment against the preceding lab scripts and linked kind, Kubernetes and Kafka documentation. The six Part 03 chapters are now drafted.
- Checked Bash syntax for six scripts and ten lesson examples. Parsed both KRaft manifest documents and verified the pinned file digest. The six lesson blocks total 90 minutes.
- Passed nine simulated inventory tests and reran the 20 simulated Chapter 017 event scenarios. The inventory helper is read-only. It cannot establish ownership or identify every external dependency.
- Live Docker, kind, Strimzi and Kafka execution, teardown, clean rebuild, Windows testing and independent review remain pending.

## 019 · December 25, 2026

- Checked expansion, existing record placement, keyed routing assumptions and the latest offset reset hazard against Apache Kafka 4.1 documentation. The four hash fixtures come from Chapter 009.
- Ran 18 Python calculator cases on Linux covering routing, capacity thresholds, worker limits, hot keys, preserved counts and invalid inputs. Compared the default output with the lesson and checked both alternative runs.
- The rates are teaching examples. Live expansion, consumer position checks, throughput benchmarking, replay, Windows execution and independent review remain pending.

## 020 · December 25, 2026

- Reviewed replica placement, stable ISR acknowledgement rules, consumer visibility and eligible leader replicas against Kafka 4.1 documentation. The incident uses synthetic snapshots with a supplied election outcome.
- Checked 168 offline predictions across seven nonempty ISR subsets, four minimums, three acknowledgement settings and two leader states. Verified six invalid inputs, all nine zone-loss counts and the full example output on Linux.
- Live multi-broker failure, elections, actual producer and consumer outcomes, recovery, Windows testing and independent review remain pending.

## 021 · December 25, 2026

- Reviewed sparse index lookup, segment timestamp selection, independent time and size limits, retention scans and delayed file deletion. The timestamps and segment sizes are synthetic.
- On Linux, verified 100 offset lookups, 122 time retention checks, 729 replay positions and five invalid inputs. Matched the worksheet output to the lesson. Checked the separate size example arithmetically.
- Live segment rolling, physical index reads, cleanup timing, disk reclamation, consumer recovery, Windows testing and independent review remain pending.

## 022 · December 25, 2026

- Checked compacted offset gaps, key replacement, tombstone semantics, scan duration and cleaner eligibility against Apache Kafka 4.1 documentation. The restore example uses fixed single-partition fixtures.
- On Linux, compared full and checkpointed replay with expected state for 4,096 four-record histories across two keys and four values including null, empty text and literal null text. Checked four restore scenarios, snapshot isolation, four invalid inputs and the exact printed output.
- Live broker compaction, serializer behavior, concurrent rebuilds, multi-partition restoration, Windows testing and independent review remain pending.

## 023 · December 25, 2026

- Reviewed provider requirements, metadata management, retention scope, compacted topic limitations and remote fetch behavior against Kafka 4.1 documentation. The course manifest does not configure tiered storage.
- Checked positions 0 through 501 in three simulated conditions on Linux, four invalid command lines and the exact output of all three examples. Verified the storage and skipped-position arithmetic.
- Live uploads, metadata lookups, provider integration, cross-tier reads, failure recovery, Windows execution and independent review remain pending.

## 024 · December 25, 2026

- Completed the six Part 04 drafts with a 90-minute incident assessment. Reviewed segment expiry, compacted offset gaps, consumer checkpoints, reset behavior and remote reads against Kafka 4.1 documentation.
- Ran all seven worksheet commands on Linux. Checked the earlier worksheets against the incident fixtures and matched all four audit outputs. Tested 1,331 checkpoint combinations at a fixed end and five invalid command lines.
- The cases use synthetic evidence. Live broker and provider behavior, actual recovery, billing reconciliation, Windows testing and independent review remain pending.

## 025 · December 25, 2026

- Reviewed asynchronous sends, acknowledgement conditions, client defaults, timeout scopes and producer metrics against Apache Kafka 4.1 documentation.
- Compared the offline readiness model against a separate per-partition grouping calculation on Linux for 64 partition sequences, seven linger settings and five capacities. Checked three command examples, four invalid argument cases and the sample timing arithmetic.
- The model uses equal-sized slots and expires the earlier batch first on ties. Actual Java client scheduling, broker requests, callback latency, pressure testing, Windows execution and independent review remain pending.

## 026 · December 25, 2026

- Reviewed duplicate detection, producer session scope, client retry ordering and configuration conflicts against Kafka 4.1 documentation. The payment incident uses synthetic evidence.
- Checked the Python model on Linux across 108 configuration combinations, four lost-reply scenarios and 12 command invocations. Verified all five lesson comparisons, the default output and explicit configuration rejection.
- The worksheet uses fixed traces. Live Java client initialization, broker retry behavior, failure injection, payment reconciliation, Windows execution and independent review remain pending.

## 027 · December 25, 2026

- Reviewed Kafka 4.1 consumer polling, per-partition next positions, partial batch commits, automatic commits and restart behavior. Checked SQLite conflict handling.
- Tested 16 combinations of completed receipts and simulated group commits using temporary SQLite files on Linux, plus four invalid boundaries. Verified the six printed examples and the processing budget calculations.
- The Java fragment is illustrative and uncompiled. Live Kafka commits, forced process crashes, ownership changes, Windows execution and independent review remain pending.

## 028 · December 25, 2026

- Reviewed classic and consumer protocols, callback ownership rules, membership timeouts and group inspection against Kafka 4.1 documentation.
- Checked eight completion subsets under three handoff outcomes on Linux. Verified four printed examples and four invalid invocations. Tested Bash syntax, missing variables and the three inspection command argument lists with a local stand-in.
- Live Kafka group inspection, protocol negotiation, rebalances, late database completions, Windows testing and independent review remain pending.

## 029 · December 25, 2026

- Reviewed Kafka 4.1 offset staging, isolation, producer fencing and uncertain commit outcomes. Checked SQLite uniqueness handling for the separate mock ledger.
- Verified 128 checkpoints across 32 four-attempt sequences using two temporary SQLite files on Linux. Checked the printed output and rejection of an unknown outcome. The simulated stream models committed visibility only.
- The Java fragment remains uncompiled. Live Kafka transactions, broker failure, fencing, real provider integration, Windows testing and independent review remain pending.

## 030 · December 25, 2026

- Completed all six Part 05 drafts. Reviewed the replay assessment against Kafka 4.1 producer, consumer and delivery documentation and SQLite conflict semantics.
- On Linux, ran four normal stop points, four conflict scenarios, three invalid stop arguments and both default examples. Compared the full sample outputs and checked the final ledger by ID, amount and checkpoint. The controlled worker exits use real Python subprocesses and temporary SQLite files.
- Kafka records and checkpoints are simulated. Live Kafka rebalances, abrupt failure during a write, concurrent workers, real provider integration, Windows testing and independent review remain pending.

## 031 · December 25, 2026

- Reviewed Kafka 4.1 process roles, static and dynamic voter membership, controller discovery and runtime status fields. The ticket and node inventory are synthetic.
- Tested 1,032 offline voter scenarios for one through five voters on Linux. Verified five printed cases, invalid inputs and the two inspection command argument lists using local stand-ins.
- Live Kafka CLI execution, voter connectivity, controller failover, Windows testing and independent review remain pending.

## 032 · December 25, 2026

- Reviewed metadata snapshot boundaries, recovery paths, leadership epochs and inspection tools against Kafka 4.1 documentation and the Kafka design proposals.
- Tested six replay boundaries and 60 fault placements on synthetic records under Linux. Verified example output, invalid ranges and the inspection command arguments with local stand-ins.
- Live snapshot decoding, controller catch-up, quorum recovery, Windows execution and independent review remain pending.

## 033 · December 25, 2026

- Reviewed election voting, leader isolation and the distinction between metadata changes and existing partition traffic. The incident is synthetic.
- Tested 5,312 labeled connectivity scenarios for three and five voters on Linux, plus six malformed inputs. Verified the displayed output and compared one surviving voter with three isolated voters.
- The worksheet assumes symmetric connectivity groups. Live elections, network faults, ISR changes, actual broker traffic, Windows testing and independent review remain pending.

## 034 · December 25, 2026

- Reviewed Kafka 4.1 status and replication inspection, replica timestamps and controller monitoring. Samples are synthetic and normalized.
- Verified 441 lag comparisons, ten rejected samples, all four worksheet commands and the printed output on Linux. Tested Bash syntax, missing inputs and the argument lists for both describe commands with a local stand-in.
- Live quorum inspection, monitoring correlation, controller recovery, Windows testing and independent review remain pending.

## 035 · December 25, 2026

- Checked Kafka 4.1 membership modes, joining controller provisioning, catch-up requirements and removal identity against the KRaft operations guide. The restart and replacement tickets are independent synthetic examples.
- Exercised 1,024 combinations of plan step, readiness, feature level, identity, outcome certainty and leadership on Linux. Verified the output of all eight offline examples.
- No controller was changed. Live restart, membership operations, operator integration, Windows execution and independent review remain pending.

## 036 · December 25, 2026

- Completed the six Part 06 drafts. Checked the four incident cases against Kafka 4.1 quorum, topic description, Admin API and controller monitoring documentation.
- Verified 81 evidence combinations, eight Python command invocations and the printed case summary on Linux. Checked Bash syntax, argument lists and stopping on failure with local stand-ins.
- Live broker and controller faults, real CLI execution, recovery, Windows testing and independent review remain pending.

## 037 · December 25, 2026

- Checked the Kafka 4.1.2 course manifest, Strimzi 1.0.1 resource model, reconciliation status, pause handling and Kubernetes owner references. The change to 750m is hypothetical.
- Verified Bash syntax and exercised jq with nine simulated workspace and kubectl cases on Linux. Checked current, stale, paused and missing status, failed workspace validation, denied access, malformed JSON and empty Pod or PodSet lists. Parsed the example YAML and confirmed the unchanged lab request is 500m.
- No live operator or cluster was queried. Actual reconciliation, rollout, Windows execution and independent review remain pending.

## 038 · December 25, 2026

- Reviewed node pool scheduling and Kafka rack placement against Strimzi 1.0.1, Kubernetes and Apache Kafka 4.1 documentation. Parsed the two illustrative fragments and checked rack and spread settings against the local v1 CRD schemas.
- Verified 216 zone and ISR combinations, six invalid inputs and four worksheet invocations on Linux. Matched baseline output and checked both proposed changes and the conflicting rack case.
- No manifests applied. Live admission, scheduling, effective rack discovery, reassignment, zone failure, Windows testing and independent review remain pending.

## 039 · December 25, 2026

- Reviewed Strimzi 1.0.1 claim deletion, Kubernetes in-use protection, PV reclamation and topology-aware binding. Confirmed the original lab manifest uses one shared 5Gi persistent volume with deleteClaim false.
- Verified Bash syntax and 15 simulated workspace and kubectl cases on Linux using real jq. Covered both reclaim policies, incorrect bindings, changing identities, missing or multiple targets, access failures and malformed responses.
- No storage was changed. Live inspection, provider behavior, scheduling, reattachment, recovery, Windows execution and independent review remain pending.

## 040 · December 25, 2026

- Reviewed resource requests, runtime limits, healthy Pod eviction, Strimzi budget conversion and Drain Cleaner modes. Checked resource and PDB fragments against local v1 CRD field schemas.
- Tested 864 combinations and six invalid inputs on Linux. Verified the combined worksheet output against the lesson and all five individual trials.
- No live eviction, node drain, webhook, scheduling, Kafka recovery, Windows execution or independent review was performed.

## 041 · December 25, 2026

- Reviewed dedicated broker pool scaling, automatic and manual Cruise Control workflows, replica placement and Kafka reassignment operations. The movement proposal and rates are illustrative.
- Checked 480 rate, growth, disk and window combinations against exact arithmetic on Linux. Verified five invalid assignments, five invalid command arguments and four worked examples.
- No cluster changes were made. Live scaling, Cruise Control proposals, reassignment throughput, Windows execution and independent review remain pending.

## 042 · December 25, 2026

- Part 07 capstone uses a fictional three-broker maintenance window. Checked eight CSV observations, projected ISR membership, the escalation signal, stability interval, scheduling cutoff and spare capacity offline.
- Thresholds and timings are exercise assumptions. No live drain, volume reattachment, client recovery or independent grading was performed.

## 043 · December 25, 2026

- Checked the two-broker paper case separately from the Chapter 016 single-broker lab. The policy fragment illustrates a single destination peer with both selectors.
- Checked Bash syntax and 11 offline cases with stubbed commands on Linux. No live DNS, TCP, Kafka metadata, policy enforcement, Windows execution or independent review.

## 044 · December 25, 2026

- Reviewed broker SAN coverage, independent issuer rollover, client trust and rollback. Verified nine local socket-pair handshake outcomes and two OpenSSL purpose checks with disposable certificates on Linux.
- Live Kafka, Strimzi rotation, intermediate chains, end-to-end mTLS, revocation, Windows execution and independent review remain pending.

## 045 · December 25, 2026

- Reviewed mechanism selection, credential ownership and token renewal. The exercise uses synthetic timing assumptions and no credentials.
- Compared 540 combinations with timestamp arithmetic on Linux, checked nine malformed or out-of-range inputs and matched four worked outputs.
- Live SCRAM and OAuth, broker reauthentication, retirement, Windows execution and independent review remain pending.

## 046 · December 25, 2026

- Verified 16 write cases, 64 topic-and-group combinations and six wildcard, prefix and deny cases on Linux. Adding the wildcard to the local model triggered the expected failure.
- Checked Bash syntax and parsed the YAML fragment. Live broker authorization, cross-tenant delivery tests, Strimzi reconciliation, Windows execution and independent review remain pending.

## 047 · December 25, 2026

- Reviewed field minimization, disposal scope, segment timing, DLQ and log exposure. The five-copy register uses fictional evidence references.
- Checked 240 field combinations and 12 Linux CLI scenarios covering the supplied register, five missing rows, five invalid files and one complete register.
- Live access review, broker and downstream disposal, backup restore, Windows execution and independent review remain pending.

## 048 · December 25, 2026

- Part 08 capstone separates event continuity, fresh authentication failures, effective permissions and existing session closure. All observations are synthetic.
- Linux checks covered two valid ledger orders, 85 invalid ledgers, 81 outcome combinations and both documented fault exercises.
- Live delivery, authentication failures, session inventory, Strimzi reconciliation, Windows execution and independent review remain pending.

## 049 · December 25, 2026

- Verified the synthetic benchmark schedule, weighted payload totals and phase-versus-pooled percentile example. Checked worksheet output against the lesson.
- Linux tests passed for 500 percentile samples, 100 block counts for the specified payload mix, three threshold cases and seven invalid inputs.
- Live throughput, scheduling accuracy, delivery reconciliation, Windows execution and independent review remain pending.

## 050 · December 25, 2026

- Ran the synthetic Python gzip exercise on Linux with Python 3.12.16. Checked two payload distributions of identical sizes, 1,200 JSON values, 48 partition and size combinations, and 504 gzip block round trips per run.
- Verified fill times, network and CPU calculations. The Kafka comparison uses fictional results. Live benchmarking, rollback, Windows execution and independent review remain pending.

## 051 · December 25, 2026

- Checked the fixed-assignment model against 500 simulated scenarios on Linux, eight invalid inputs and two capacity boundaries. Verified the printed results and slower-handler exercise.
- Live Kafka fetch tuning, rebalances, downstream completion, rollback, Windows execution and independent review remain pending.

## 052 · December 25, 2026

- Verified nine synthetic broker windows on Linux. Checked 117 invalid datasets, reversed row order, both documented fault exercises, the 50 and 51 ms decisions and zero baseline handling.
- Live JMX, device sampling, controlled load, remediation, Windows execution and independent review remain pending.

## 053 · December 25, 2026

- Checked 432 sizing combinations, 11 invalid inputs and four worked forecasts on Linux. Reviewed reserve arithmetic, gross versus net rebuild rate, volume rounding and the illustrative monthly subtotal.
- No provider quote, live storage benchmark or recovery drill was performed. Windows execution and independent review remain pending.

## 054 · December 25, 2026

- Verified 12 synthetic trial summaries, 486 threshold combinations, 24 missing or duplicate trial cases and both latency edits on Linux. Checked the illustrative monthly cost and upgrade arithmetic.
- No broker failure, full rebuild, billing validation, Windows execution or independent review was performed.

## 055 · December 25, 2026

- Verified 49 adjacent-slot combinations, 136 invalid inputs, reversed row order and two controlled changes to the synthetic scrape history on Linux.
- Live JMX export, Strimzi deployment, Prometheus scraping, PromQL execution, Windows testing and independent review remain pending.

## 056 · December 25, 2026

- Checked dashboard JSON, 12 panel IDs, 66 panel pairs for overlap, data source references, seven lab metric aliases, query structure and Bash syntax.
- Live Grafana import, exporter mappings, PromQL execution, KRaft commands and independent review remain pending.

## 057 · December 25, 2026

- Verified 128 completion patterns, 64 invalid ledgers, reversed input order, both fault exercises and Bash syntax on Linux. The ledger uses dense synthetic offsets.
- Live group inspection, PromQL, application instrumentation, destination repair, Windows testing and independent review remain pending.

## 058 · December 25, 2026

- Verified all 24 permutations of four synthetic records, 52 malformed or inconsistent fixture cases and command-line error handling without echoing the test marker on Linux.
- Live Kafka propagation, SDK instrumentation, Collector export, trace backend lookup, Windows execution and independent review remain pending.

## 059 · December 25, 2026

- Verified 4,096 synthetic burn combinations, three empty or partial traffic cases, six invalid inputs and both fault exercises on Linux. Parsed the YAML and checked recording rule references.
- Promtool was unavailable. PromQL evaluation, notification routing, Windows execution and independent review remain pending.

## 060 · December 25, 2026

- Ran the synthetic deadline replay with Chapter 059 on Linux. Verified all four windows across 34 observations, 170 telemetry cases, 136 invalid inputs and three fault exercises.
- Live Prometheus, Alertmanager, Kafka, destination recovery, Windows execution and independent review remain pending.

## 061 · December 25, 2026

- Checked 512 source combinations, 15 invalid layer values, four resize boundaries, changed inheritance and Bash syntax on Linux.
- Live Kafka CLI inspection, operator reconciliation, dynamic updates, rollback, Windows tests and independent review remain pending.

## 062 · December 25, 2026

- Checked 828 group-state, membership, target and baseline combinations, 14 invalid file pairs, reversed baseline order and Bash syntax on Linux. Confirmed the reviewer preserves both input files.
- No offset reset was applied. Live topic and group inspection, dry-run export, Windows testing and independent review remain pending.

## 063 · December 26, 2026

- Verified the nine observations from minute 0 through minute 8, 1,296 health combinations, 54 malformed observations, three fault exercises and Bash syntax on Linux. Compared topic and quorum options with Kafka 4.1.2 source.
- Live restart, replication recovery, operator behavior, application probes, Windows testing and independent review remain pending.

## 064 · December 26, 2026

- Verified 4,608 synthetic upgrade decisions, 12 invalid node inventories and Bash syntax on Linux. Checked version mappings and metadata pinning for the fixed example.
- Live upgrade, client interoperability, feature changes, downgrade rehearsal, Windows testing and independent review remain pending.

## 065 · December 26, 2026

- Ran the clean Python rehearsal and five fault cases on Linux. Confirmed configuration failure prevented target data creation. Rejected 16 missing event fields, a missing file and malformed JSON.
- Live Kafka restore, consumer position mapping, downstream reconciliation, measured recovery objectives, Windows testing and independent review remain pending.

## 066 · December 26, 2026

- Ran all four Python scenarios on Linux and checked 320 combinations of latency, requests, errors and outcome counts. Confirmed the default transcript and Bash syntax.
- Live producer rollout, measured batching and latency, sink reconciliation, rollback, Windows testing and independent review remain pending.

## 067 · December 26, 2026

- Verified all 11 synthetic UTC cutoffs, seven pairs of partition gaps, 15 invalid input cases, the 10:03 transcript and Bash syntax on Linux.
- Live alert routing, Kafka observations, rollback and reconciliation, Windows testing and independent review remain pending.

## 068 · December 26, 2026

- Checked 315 synthetic combinations, 18 invalid inputs, five example outputs, three worksheet edits and Bash syntax on Linux. Compared command options with Kafka 4.1.2 source.
- Live Kafka commands, broker and disk failure drills, quorum elections, recovery probes, Windows testing and independent review remain pending.

## 069 · December 26, 2026

- Checked 24 producer combinations, 150 consumer snapshots, 618 rejected combinations, seven example outputs and three worksheet edits on Linux. Checked Bash syntax.
- Live Java client behavior, timeout injection, rebalances, downstream reconciliation, Windows testing and independent review remain pending.

## 070 · December 26, 2026

- Checked 36 combinations of known exceptions and stage evidence, 18 unresolved cases, 10 malformed inputs, four example outputs and four worksheet edits on Linux. Checked Bash syntax.
- Live DNS resolution, TLS verification, SASL authentication, authorization and consumer recovery, Windows testing and independent review remain pending.

## 071 · December 26, 2026

- Confirmed the 45 sampled deadline misses and 10:08 gaps against Chapter 067. Checked 512 synthetic combinations, eight invalid cases, three worksheet edits, the output transcript and Bash syntax on Linux.
- Live Kafka monitoring, independent ledger reconciliation, service-owner review, Windows testing and independent editorial review remain pending.

## 072 · December 26, 2026

- Checked five cumulative rounds, 27 timestamped entries, 12 invalid inputs, partition gaps, recovery streaks and Bash syntax on Linux. Policy comparisons are synthetic scenario evidence.
- Live Kafka authorization, worker recovery, ledger reconciliation, Windows testing and independent review remain pending.

## 073 · December 26, 2026

- Verified 256 combinations across two layouts, eight outage sets, eight demand levels and two starting ISR states. Checked 12 invalid inputs, eight example outputs, three variations and Bash syntax on Linux.
- Live zone failover, DNS independence, measured capacity, recovery timing, Windows testing and independent review remain pending.

## 074 · December 26, 2026

- Checked 1,250 synthetic combinations, 12 invalid inputs, four example outcomes, three worksheet edits, catch-up arithmetic and Bash syntax on Linux.
- Live replication, ledger comparison, measured failover and throughput, Windows testing and independent review remain pending.

## 075 · December 26, 2026

- Compared the selected mapping rule with Kafka 4.1.2 source. Checked 800 Python combinations, nine target positions, eight invalid inputs, seven example results, three variations and Bash syntax on Linux.
- Live MirrorMaker replication, mapping selection, checkpoint emission, target commits, replay behavior, Windows testing and independent review remain pending.

## 076 · December 26, 2026

- Verified 640 activation combinations, 40 writer admission and retry cases, cross-region duplicate checks, the output transcript, three variations and Bash syntax on Linux.
- Distributed enforcement, live cutover, reverse replication, failback, Windows testing and independent review remain pending.

## 077 · December 26, 2026

- Verified seven scenarios together and individually, 480 decision combinations, 16 malformed inputs, three boundary examples and Bash syntax on Linux.
- Live consumer pause and recovery, reassignment, independent stop controls, sink reconciliation, Windows testing and independent review remain pending.

## 078 · December 26, 2026

- Verified four synthetic briefings, 16 activation combinations, 256 recovery objective cases, 144 ID substitutions, the answer transcript and Bash syntax on Linux.
- Live regional outage, write fencing, consumer recovery, downstream reconciliation, Windows testing and independent review remain pending.

## 079 · December 26, 2026

- Checked 2,431 synthetic source restart combinations, eight invalid inputs, three command scenarios, the output transcript and Bash syntax on Linux.
- Live Connect worker restart, REST responses, task reassignment, offset persistence, downstream effects, Windows testing and independent review remain pending.

## 080 · December 26, 2026

- Checked four synthetic delivery paths with separate in-memory SQLite databases, 12 malformed or conflicting records, the conflict exercise, sample JSON, output transcript and Bash syntax on Linux.
- Live Kafka Connect, converter interoperability, durable restart, concurrency, external effects, Windows testing and independent review remain pending.

## 081 · December 26, 2026

- Checked normal, late-start and replay paths with two SQLite connections on Linux. Verified snapshot rows, committed sequences, rollback, repeated IDs, final states, sample output and Bash syntax.
- Live PostgreSQL logical decoding, Debezium snapshot and restart behavior, WAL retention, Kafka delivery, Windows testing and independent review remain pending.

## 082 · December 26, 2026

- Verified five offline scenarios together and individually, 400 combinations of failure location, retry count, reporting and ordering, backlog arithmetic, output transcript and Bash syntax on Linux.
- Live connector retries, destination outages, DLQ delivery, offset commits, repair, Windows testing and independent review remain pending.

## 083 · December 26, 2026

- Checked 1,080 synthetic estimates, 12 safety cases, nine invalid inputs, six example outputs, three worksheet edits and Bash syntax on Linux. Reviewed SQL against PostgreSQL 17 documentation.
- Live SQL execution, WAL and storage measurements, Debezium restart, snapshot recovery, Windows testing and independent review remain pending.

## 084 · December 26, 2026

- Ran six disposable SQLite scenarios together and individually on Linux. Checked rollback, replay and conflicting event IDs for inserts, updates and deletes, both sample transcripts and Bash syntax.
- Live Debezium, Kafka Connect, group offsets, external effects, Windows testing and independent review remain pending.

## 085 · December 26, 2026

- Ran eight Python examples and 21 additional JSON inputs with jsonschema 4.26.0 on Linux. Tested the ledger variation and Bash syntax. Compared Avro and Protobuf field declarations statically.
- Avro encoding, Protobuf compilation, registry registration, live Kafka interoperability, Windows testing and independent review remain pending.

## 086 · December 26, 2026

- Verified 84 input combinations, both four-pair reader matrices, replay offsets, unchanged schema files, sample transcripts and Bash syntax with jsonschema 4.26.0 on Linux.
- Live registry checks, client serialization, staged deployment, billing reconciliation, Windows testing and independent review remain pending.

## 087 · December 26, 2026

- Checked 2,592 four-record routing cases, seven invalid inputs, three command scenarios, skew variation, example output and Bash syntax on Linux. Reviewed Java fragment against Kafka Streams 4.1.2 API source.
- Java compilation, live partitioning, internal topics, state restoration, Windows testing and independent review remain pending.

## 088 · December 26, 2026

- Checked 300 fixed-window boundary cases, 1,803 key and time combinations, three grace settings, default output, sales arithmetic and Bash syntax on Linux.
- Java compilation, live Kafka Streams, join state retention and scheduling, Windows testing and independent review remain pending.

## 089 · December 27, 2026

- Checked 256 combinations of input keys, crash position, commit outcome and external deduplication in SQLite. Verified five scenarios, the output transcript and Bash syntax on Linux.
- Live Kafka Streams transactions, RocksDB recovery, external idempotency, Windows testing and independent review remain pending.

## 090 · December 27, 2026

- Verified 800 combinations of input keys, boundaries, restart positions and changelog representations. Ran six scenarios together and individually, checked independent SQLite totals, sample output and Bash syntax on Linux.
- Live Kafka Streams task migration, RocksDB restoration, transactional visibility, downstream verification, Windows testing and independent review remain pending.

## 091 · December 27, 2026

- Independently computed the decisions and maximum lag values for ten CSV cases with Python on Linux. Verified the 100-to-99 threshold exercise, weekly savings, break-even estimates and 60-minute schedule.
- This is a tabletop exercise. Live Kafka collection, permission checks, production timing and independent review remain pending.

## 092 · December 27, 2026

- Ran all three Bash examples, including shell syntax validation, on Linux with Python 3.12.16 and GNU Coreutils 9.7. Verified ten CSV cases and eight additional tests including a real process timeout and suppression of premature output.
- Live Kafka collection, group and topic identity checks, permission failures, scheduler integration, Windows/WSL and independent review remain pending.

## 093 · December 27, 2026

- Verified the sample output and 17 checks with Python 3.12.16 on Linux. Reversed the replacement order, removed the replacement and introduced a second disk writer in separate synthetic runs. All three produced the expected findings.
- Terraform CLI and provider-backed plan validation, live state locking, Kafka and GitOps verification, Windows testing and independent review remain pending.

## 094 · December 27, 2026

- Verified all seven snapshot rows against the Python fixtures, eight additional cases, exact command output and 60-minute timing on Linux with Python 3.12.16. Parsed the illustrative YAML and checked its generation and Ready fields.
- Installed CRD validation, live Argo CD and Strimzi reconciliation, Kafka metadata checks, downstream probes, Windows testing and independent review remain pending.

## 095 · December 27, 2026

- Ran 20 policy checks and both documented Bash examples on Linux with Python 3.12.16. Verified expected output, rejection of reduced replicas, missing-file handling, incremental storage and per-broker shortfall.
- CI integration, server-side dry run, live Strimzi and Kafka rollout, storage observations, replay testing, Windows testing and independent review remain pending.

## 096 · December 27, 2026

- Ran a targeted revert in a temporary repository with Git 2.56.1 and Python 3.12.16 on Linux. Verified the manifest, intervening handoff, clean working tree, 11 simulated decisions and exact sample output. Confirmed that advancing the earliest offset by one triggers escalation and the original assertion fails as intended.
- Live GitOps delivery, Strimzi reconciliation, broker configuration, service probes, historical replay, Windows testing and independent review remain pending.

## 097 · December 27, 2026

- Checked 144 combinations of placement, ISR membership, zone loss and minimum ISR plus six invalid inputs using Python 3.12.16 on Linux. Verified exact output, the alternate lost zone and the empty surviving ISR.
- Live EKS, Strimzi and MSK maintenance, failure recovery, client traffic, replay, Windows testing and independent review remain pending.

## 098 · December 27, 2026

- Verified 12 synthetic cases, five permission omissions, exact output and the two-fault challenge on Linux with Python 3.12.16. Compared the four Java authentication properties with AWS documentation.
- Live VPC traffic, EKS credentials, Java client execution, effective IAM evaluation, MSK consumption, Windows testing and independent review remain pending.

## 099 · December 27, 2026

- Verified 60 storage boundaries, six invalid inputs, exact output and the 810/811 GiB exercise with Python 3.12.16 on Linux. Checked Bash syntax for the optional AWS command only.
- Regional version and broker availability, AWS CLI execution, provisioning, performance and recovery tests, Windows testing and independent review remain pending.

## 100 · December 27, 2026

- Verified seven calculated results, eight invalid inputs, the dashboard table, exact sample output, traffic increase and mid-month storage example using Python 3.12.16 on Linux. Measurements and prices are synthetic.
- Live CloudWatch observations, replay throttling, scaling benchmarks, regional billing reconciliation, Windows testing and independent review remain pending.

## 101 · December 27, 2026

- Verified 12 simulated recovery decisions, nine paired RPO/RTO boundary cases, exact output and the 60-second challenge using Python 3.12.16 on Linux. Checked the 60-minute lesson schedule.
- Live MSK patching, writer fencing, replication and offset translation, regional failover and failback, downstream reconciliation, Windows testing and independent review remain pending.

## 102 · December 27, 2026

- Ran all five preceding Part 17 scripts on Linux with Python 3.12.16 and matched their documented outputs. Verified nine combined decisions, two fictional subtotals, exact sample output, storage margins and the 60-minute schedule.
- Live EKS and MSK connectivity, IAM evaluation, replay, regional failover and failback, current account pricing, Windows execution and independent review remain pending.

## 103 · December 27, 2026

- Verified ten synthetic platform decisions and six invalid inputs on Linux using Python 3.12.16. Checked exact output, the 32 versus 33 partition challenge and the 60-minute schedule.
- Live AKS and Strimzi operation, Event Hubs client compatibility, throughput, replay, regional recovery, Windows testing and independent review remain pending.

## 104 · December 27, 2026

- Verified 512 combinations of capacity, scheduling and volume topology plus nine synthetic scenarios on Linux using Python 3.12.16. Checked exact output, both challenge edits and the 60-minute schedule.
- Live AKS scheduling, Azure Disk CSI attachment, Strimzi reconciliation, listener connectivity, zone recovery, Windows testing and independent review remain pending.

## 105 · December 27, 2026

- Verified 13 synthetic identity and permission cases and 24 grant combinations on Linux using Python 3.12.16. Matched the sample output and tested the scope correction in G while retaining the missing group permission in H.
- Live federation, token refresh, TLS handshakes, role and ACL evaluation, positive and negative client probes, Windows testing and independent review remain pending.

## 106 · December 27, 2026

- Verified 12 synthetic migration scenarios and all 720 six-event permutations on Linux using Python 3.12.16. Confirmed 20 valid per-key sequences, exact sample output and the case H correction.
- Live Kafka and Event Hubs producer, consumer and admin operations, Azure provisioning, replay, cutover and fallback, Windows testing and independent review remain pending.

## 107 · December 27, 2026

- Verified 36 boundaries, four invalid inputs, two synthetic traffic profiles, three fictional monthly subtotals and exact output using Python 3.12.16 on Linux. Checked the event-rate challenge, replay duration and retention arithmetic.
- Live Azure Monitor collection, capacity benchmarks, AKS and Event Hubs recovery, actual billing, Windows testing and independent review remain pending.

## 108 · December 27, 2026

- Verified 12 fallback scenarios and 48 combinations of target export order and prior sink effects using Python 3.12.16 on Linux. Reproduced the five preceding Part 18 lab outputs and confirmed the TU calculation, sample output and 60-minute schedule.
- Live Azure compatibility, load and recovery tests, fencing, cutover, durable deduplication, source restoration, Windows testing and independent review remain pending.

## 109 · December 27, 2026

- Verified eight simulated handoffs and 324 evidence combinations using Python 3.12.16 on Linux. Checked exact output, the missing sink evidence challenge and the 60-minute schedule.
- Live GKE and managed Kafka operations, rolling upgrades, client compatibility, downstream recovery, Windows testing and independent review remain pending.

## 110 · December 27, 2026

- Verified 512 synthetic path combinations and six invalid inputs using Python 3.12.16 on Linux. Checked exact sample output, the second leader change, the TLS failure variation and the 60-minute schedule.
- Live GKE scheduling, DNS, Private Service Connect, Strimzi listeners, cross-zone client traffic, Windows testing and independent review remain pending.

## 111 · December 27, 2026

- Verified 13 synthetic cases and 81 combinations with Python 3.12.16 on Linux. Checked sample output, the 60-minute schedule and the group grant correction with a separate matching denial.
- Live GKE identity, token refresh, TLS, managed Kafka and Strimzi ACL evaluation, client probes, Windows testing and independent review remain pending.

## 112 · December 27, 2026

- Verified 12 synthetic provisioning and compatibility scenarios and 72 boundary checks with Python 3.12.16 on Linux. Checked exact output, the 45/46 vCPU exercise and the 60-minute schedule.
- Live quota and network checks, provisioning, Kafka client and Admin operations, replay, load and alert validation, Windows testing and independent review remain pending.

## 113 · December 27, 2026

- Verified 90 quota checks, six invalid inputs, two synthetic telemetry samples and four fictional compute subtotals with Python 3.12.16 on Linux. Confirmed exact output, the quota challenge and the 60-minute schedule.
- Live Cloud Monitoring, project quotas, replay and scaling benchmarks, actual billing, Windows testing and independent review remain pending.

## 114 · December 27, 2026

- Verified 288 zone-loss combinations and five simulated cleanup cases using Python 3.12.16 on Linux. Matched the documented outputs of all six Part 19 labs, checked the alternate ISR assignment and confirmed the quota gap and compute delta against Chapter 113.
- Live Google Cloud operations, zonal recovery, application probes, actual inventory and billing verification, Windows testing and independent review remain pending. No cloud resources were modified.

## 115 · December 27, 2026

- Verified 108 synthetic workload combinations and 35 invalid inputs with Python 3.12.16 on Linux. Matched the Chapter 085 acceptance contract, exact calculator output, 30-minute replay exercise and 60-minute schedule.
- Deployment, actual CDC and sink reconciliation, peak load, recovery, Windows testing and independent review remain pending. The brief contains proposed targets.

## 116 · December 27, 2026

- Parsed three YAML resources and compared pool size, topic, partition count, replication, minimum ISR and retention time with the brief. Bash syntax passed for four blocks.
- Replica checker accepted a healthy sample and rejected eight synthetic reports covering empty input, repeated and missing partitions, unavailable leader, incomplete ISR, duplicate replicas, incorrect topic and out-of-range partition.
- PostgreSQL 17 is a prerequisite. SQL reviewed only. Live server validation, deployment, placement, configuration, source transaction and version evidence remain pending.

## 117 · December 27, 2026

- Parsed connector JSON, checked table and topic patterns against sample names and syntax-checked four Bash blocks.
- Ten Python/SQLite tests passed including replay, duplicate delivery, equal-total omission, malformed input, sink drift and transactional rollback. A simulated consumer accepted a fixed range and rejected an offset gap and moving end.
- Live PostgreSQL execution, worker configuration and plugin validation, Kafka capture and end-to-end reconciliation remain pending. File replay does not verify continuous group commits or latency.

## 118 · December 27, 2026

- Nine Python tests passed. Checked Bash syntax in three blocks. Each synthetic run modeled 360,000 commitments over 900 seconds. Normal and stalled runs both returned 250 ms p95. Maximum sampled age rose from 248 ms to 40,000 ms, triggering HOLD at second 331. The shorter stall exercise reached 20,000 ms and passed.
- Live rate, record sizes, timestamp instrumentation, continuous group behavior, sink reconciliation and incident recovery remain unverified.

## 119 · December 27, 2026

- Checked the teaching versions against the Strimzi 1.0.1 version table and syntax-checked both Bash blocks. Eight Python tests passed. The baseline passed at 45 s exposure and 840 s verified restoration. Stale history, delayed verification and unknown boundaries triggered HOLD.
- Verified inclusive limits of 60 s and 900 s and a HOLD after removing fencing evidence. Live upgrade, downgrade, regional recovery, reconciliation, replay and failback remain pending.

## 120 · December 27, 2026

- Reproduced the workload calculator, normal and stalled peak simulations, four recovery scenarios and all 27 offline tests from Chapters 117–119. Verified the shared-capacity example leaves 180,000 replay events unfinished. The worked decision is HOLD.
- Checked the course map and tracker for 120 matching, ordered chapter paths in the draft. This check covers chapter entries only.
- Drafting is complete. Repository-wide content, link and regression checks, outstanding live exercises, security review and publication remain separate work. No production approval is implied.
