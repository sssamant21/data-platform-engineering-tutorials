# Chapter 075 — High Availability and Disaster Recovery Acceptance Lab

**PostgreSQL 18 · [Partial PostgreSQL 18.7 evidence](../REVIEW-071-080.md)**

## 1. Prepare the exercise

Use dedicated disposable infrastructure, three zones, a separate DR environment, one coordinated HA controller per regional cluster, independent fencing, an external observer, a lab-only application route and an isolated restore target. Keep the test away from production DNS, DCS, data and alert receivers. Record access references without copying credentials. Establish the approved loss, interruption, latency, disk and WAL budgets before testing.

Copy the [scorecard](acceptance/075-ha-dr-acceptance-scorecard.csv) to assessment.csv and the [evidence record](acceptance/075-ha-dr-evidence-template.md) to a private run folder. Preserve the repository templates. Use one assessment ID in every run_id cell. Record distinct attempt IDs in the linked evidence. The checker expects a single run_id across all 18 gates. Agree on the start event, success window, probe frequency and clock uncertainty. For each fault require authorization, a recovery channel outside the affected domain, timed fault reversal and an observer with stop authority.

## 2. Instrument before injecting failures

From the postgresql directory run [inspection SQL](sql/075-ha-dr-acceptance-inspect.sql) using a direct TLS monitoring profile per node with access to control functions and statistics.

~~~bash
psql -X "service=${NODE_SERVICE:?}" -f labs/sql/075-ha-dr-acceptance-inspect.sql
~~~

Match addresses and system identifiers to inventory. Checkpoint timeline can lag promotion. Verify ancestry from history and controller records. Collect the actual writer's transaction settings separately from the monitoring session. Treat missing telemetry as unknown.

Use [Chapter 070](070-postgresql-planned-switchover-failover-and-split-brain-prevention-lab.md)'s fresh lab070 fixture, UUID probe and external ledger through the writer endpoint. Use a fresh database for independent runs. Record attempted keys before submission and keep raw acknowledgments, warnings and uncertain outcomes. Reconcile every ID against an export from the authorized recovered writer. Reuse the original key when resolving a retry. Protect the evidence outside both regions.

## 3. Run the matrix

Start each independent case from verified health. Capture before and after observations. Preserve continuity from regional transfer through the associated failback. Repeat for both regional paths in separate environments. Retain all attempts and report the worst observed interruption and exposure for the applicable scenario.

| Gate | Exercise | Evidence required |
|---|---|---|
| CAP01 A | [Chapter 067](067-postgresql-streaming-replication-and-high-availability-architecture-lab.md) and [Chapter 072](072-postgresql-high-availability-observability-and-failure-recovery-lab.md) baseline | Direct stream identity, alert delivery, application latency and fresh reads |
| CAP02 B | [Chapter 068](068-postgresql-replication-slots-wal-retention-and-lag-management-lab.md) and [Chapter 069](069-postgresql-synchronous-replication-and-commit-durability-lab.md) standby interruption | Slot headroom, effective commit policy, IPC/SyncRep when expected and safe recovery |
| CAP03 C | [Chapter 070](070-postgresql-planned-switchover-failover-and-split-brain-prevention-lab.md) planned transition | Write freeze, final barrier, exclusion before promotion and route verification |
| CAP04 D | Controlled primary loss | Eligible replacement, fencing chronology and ledger reconciliation. A local restart leaves this gate unverified |
| CAP05 E and CAP15 E1 | [Chapter 073](073-postgresql-multi-zone-high-availability-and-disaster-recovery-design-lab.md) primary and standby zone loss separately | Actual placement, surviving capacity, quorum, commit behavior and service recovery |
| CAP16 E3 | [Chapter 071](071-postgresql-ha-automation-leader-election-and-failover-orchestration-lab.md) one voter unavailable | Remaining majority can coordinate and no competing authority emerges |
| CAP06 E2 and CAP17 E4 | Separate majority loss and network partition drills | Effective failsafe policy, peer responses, independent isolation and no overlapping writers |
| CAP07 F | [Chapter 074](074-postgresql-cross-region-replication-dr-cutover-and-failback-lab.md) sudden regional loss | Exclusion of every old writer, last trusted evidence, authorized risk decision and sustained recovery |
| CAP18 F1 | Separate planned regional move | Verified final marker and flush barrier on the remote branch |
| CAP08 G | Managed failback | Rejoin as follower, fresh reverse barrier, exclusion of B, restored routing and B-era transactions |
| CAP09 H | [Chapter 066](066-postgresql-backup-and-disaster-recovery-acceptance-lab.md) independent restore | Backup copy, keys, history, complete WAL chain and a verified post-promotion marker |
| CAP10–14 ALL | Review across every phase | Single-writer safety, complete reconciliation, objectives, alert clearance, restored backups and redundancy |

Stop on uncertain fencing, competing authority, unsafe resource pressure or unexplained divergence. Freeze traffic and escalate. On a promotion timeout inspect the original request before taking further action. Do not reverse DNS to a former writer. Restore the baseline through controlled rejoin and verify all injected faults are removed.

## 4. Score and review

Keep the gate definitions unchanged. Fill run_id, execution, result, owner, evidence and approval_ref. Use LIVE for a genuinely exercised claim, SIMULATED for a model or tabletop and NOT RUN otherwise. A simulated zone cannot establish physical isolation. Record PASS, FAIL, PENDING, BLOCKED or NOT VERIFIED per gate.

For C, D, E, E1, F, F1 and G enter both approved limits and measured values in nonnegative decimal seconds. Keep local and regional budgets separate. If a measurement is unknown, leave it blank and withhold PASS. Other phases may omit irrelevant numeric pairs. Attach the detailed evidence, including the gap analysis and approval record. Use FAIL for a breach even if the system eventually recovered.

~~~bash
python3 scripts/check_075.py assessment.csv
~~~

The [checker](../scripts/check_075.py) returns nonzero for incomplete, invalid or failed assessments. READY FOR HUMAN REVIEW means the supplied fields passed structural and numerical checks. Reviewers still verify the raw timestamps, ledger, signed limits, authentic approvals and independence of the tested environment. No command awards acceptance.

[Return to Chapter 075](../chapters/075-postgresql-high-availability-and-disaster-recovery-acceptance-project.md) · [Course index](../README.md)
