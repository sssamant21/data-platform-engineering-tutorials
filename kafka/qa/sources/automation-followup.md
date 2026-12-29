# Operational automation and AWS follow-up · December 29, 2026

[Source ledger](../../edition-2/source-review.csv) · [Selected test output](automation-followup-live.txt) · [Previous review](automation.md)

The 83 previous and 35 additional teaching points have distinct locators within each chapter and reference pair. All 118 were found in the cited texts after normalizing whitespace and page markup. They span 59 pairs and 47 destinations. The edition now has 1,193 mapped points. These counts measure coverage of selected claims. Rates, names, workload thresholds and example version responses are synthetic.

## What changed

| Chapter | Review and evidence |
| --- | --- |
| 091 | Recomputed the break-even point. Three reports cover upkeep and four save five minutes per week. A reporting role has no reason to reset consumer positions. |
| 092 | Bash command substitution can lose NUL bytes. Translate them to line breaks before capture, inspect both pipeline statuses and allow only known reasons. Added two embedded-byte cases, two unrecognized reasons and a simulated 137 exit. All 35 wrapper cases passed, including the real timeout. |
| 093 | Reject empty and whitespace-padded addresses and padded identities. Terraform 1.12.2 with terraform_data blocked a competing plan and preserved the ID on a move. Both replacement orders remained unapplied. |
| 094 | Validate the Kubernetes UID and topic ID as well as the target name. Six missing, blank or replacement identity cases stopped before generation checks. |
| 095 | Reject duplicate nested retention keys and nonstandard numeric constants. The pinned Strimzi 1.4.0 v1 schema accepted the one-hour candidate while the policy rejected it. Schema validation alone cannot establish rollout safety. |
| 096 | The local Git revert preserved the handoff. Added 24 missing-boundary cases across twelve partitions alongside 108 ordering and range checks. An inclusive start and exclusive end have different effects at offset 1,000. |
| 097 | Reviewed node drains and controller availability separately from write eligibility. Enumerated 1,944 combinations of placement, current ISR, lost zone and minimum ISR. A local election cannot establish multi-zone resilience. |
| 098 | Parsed five Java properties with the MSK IAM authentication library 2.3.2. Checked 32 permission subsets and rejected 12 incomplete subnet observations. A matching association does not prove the running client's credential source. |
| 099 | The CLI consumed both synthetic pages. Validated all six adjacent storage boundaries and tied the preflight to the selected recovery duration. A 700 GiB proposal passes the 48-hour storage check and fails the 60-hour check. |
| 100 | Rejected 11 invalid expansion observations, 60 missing fields across 15 metric series and a continuation token in the single-page fixture. The three-broker mean was 47.3% and the peak was 74%. The fictional $657 subtotal covers only the exercise's compute and storage components. |

## Reproduction and scope

Follow the [automation lab](../automation/README.md) and the [supplementary commands](automation.md). The local checker ran 12 tests. The full edition audit, 38 regression tests and 126-page preview passed. The preview included 120 chapters, 1,465 local links and 302 download links. No site was deployed.

The GitHub job logs were rechecked separately. The [earlier local-provider run](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/runs/52425653733/job/162172361442) preserved the file ID and inode. The [earlier hosted GitOps run](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/runs/52426270632/job/162174453662) recorded the one-hour retention fault at generation 3 and the two-day correction at generation 4 with unchanged identity. This review did not rerun either hosted deployment.

AWS CLI 1.46.3 used loopback responses and service stubs. No live IAM credentials, private routes, billable clusters, CloudWatch measurements or current pricing were tested. Remote state locking, EBS recovery, real canary traffic and production resilience remain open.

Additional implementation references include the [CloudWatch GetMetricData response](https://docs.aws.amazon.com/AmazonCloudWatch/latest/APIReference/API_GetMetricData.html) and the [MSK broker-count request](https://docs.aws.amazon.com/msk/1.0/apireference/clusters-clusterarn-nodes-count.html).

## Local Kafka topology

The standard five-broker run failed to complete here. Attempts encountered publication, CLI and controller timeouts. Reducing the heap alone also failed during log cleaner startup. The successful repeat used a temporary three-broker profile with one separate controller. Run the same scenarios with broker IDs 10, 11 and 12, controller 100 and both registration checks set to three. Keep the original replica assignments, checks and deadlines. The temporary JVM settings used 32 MiB initial and 132 MiB maximum heap, serial GC, a 4 MiB cleaner deduplication buffer, two network threads and three I/O threads. These settings were for synthetic data on one host. The repository's normal five-broker runner is unchanged.

Four DESCRIBE-only readings preserved the existing group positions. The latest matched the CLI. The test rejected an unauthorized group and an unavailable endpoint. The replay test compared 6,000 partition, offset and value tuples and detected the deliberately missing interval on partition 4. After broker 10 stopped, broker 11 led partition 4. With two in-sync replicas, the test write succeeded at minimum ISR 2 and failed at 3. A fresh group consumed both expected records and committed position 2. The certificate matched the loopback address and failed the incorrect name check. All three brokers registered again and both test topics returned to full ISR.
