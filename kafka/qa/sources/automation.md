# Automation and AWS · Chapters 091–100 · December 29, 2026

The [review ledger](../../edition-2/source-review.csv) covers 83 teaching points across 59 chapter and reference pairs and 47 distinct destinations. Locators were checked in the cited texts. The case thresholds, named resources, example service objectives and prices are exercise inputs. Reference coverage is separate from production readiness.

## What the checks establish

| Chapter | Evidence and scope |
| --- | --- |
| 091 | The model saves 85 minutes a week at 20 reports and 10 at five. Four scheduled read-only observations left the group commits unchanged. The fixture writer set the positions separately. No remediation or paging ran. |
| 092 | The Bash wrapper now checks the maximum and the threshold against the reported gaps and exit code. The suite covers ten original cases and 20 additional checks including timeout, inconsistent verdicts, leading zeros and signed 64-bit limits. Agreement on a line cannot prove the source data is current. |
| 093 | Terraform 1.12.2 with terraform_data blocked a competing plan, retained the ID after an address change and exposed both replacement orders. Neither replacement was applied. The local file provider failed to start here. Rechecked [the earlier file-provider run](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/runs/52425653733) for file identity and inode preservation. This does not test EBS or a remote state backend. |
| 094 | Checked the simulated resource and both desired configurations against the pinned Strimzi 1.4.0 v1 schema. Generation 8 and observed generation 7 remain unverified even with Ready=True. Rechecked the [hosted release run](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/runs/52426270632) for the move from six partitions to twelve. |
| 095 | The schema permits the one-hour retention value. The independent policy rejected it. The hosted server dry run accepted it. The hosted fault was applied only to an empty disposable topic. Application canary performance remains untested. |
| 096 | A targeted Git revert preserved the handoff. The checker now holds when any of the Kubernetes UID, Kafka cluster ID or topic ID changes. These identity labels and probes are synthetic. The Kafka fixture separately checked 6,000 records and detected a missing range on partition 4. |
| 097 | Checked 1,944 combinations of replica placement, ISR, zone loss and minimum ISR. Local broker loss tests cover one leader election on one host. They do not establish availability during a zone outage or a managed upgrade. |
| 098 | The EKS stub now uses streaming/dashboard. It rejects the wrong cluster, namespace, service account and a same-name role in another account. Tested 32 permission subsets and parsed the five-property consumer fragment with the IAM library. Loopback mutual TLS does not test AWS IAM, VPC routing or actual workload credentials. |
| 099 | Two simulated CLI pages excluded a deprecated entry. The request model checked subnet placement. At 2.5 MiB/s the 48-hour and 60-hour minima are 660 and 811 GiB per broker under the worksheet assumptions. Check actual regional versions and quotas before deployment. |
| 100 | The CloudWatch stub supplies doubles. The worksheet preserves fractional CPU and rejects invalid readings. Fifteen aligned series gave 74% on broker 2 versus 47.3% across brokers. The fictional mid-month subtotal is $657. Storage cooldown can exceed 24 hours. The six-hour automatic scaling interval is a minimum. |

## Reproduction

See [sanitized output](automation-live.txt) and [isolated automation instructions](../automation/README.md). The AWS CLI and service-model checks use loopback or stubbed calls only. No live EKS or MSK requests, IAM changes, CloudWatch measurements or billable resources were used.

Run these supplementary checks from the repository root with Terraform 1.12.2 on PATH, Python 3.12, PyYAML and jsonschema. Supply the [pinned CRD](https://github.com/strimzi/strimzi-kafka-operator/blob/1.4.0/install/cluster-operator/043-Crd-kafkatopic.yaml) as an unmodified local file. The structural check uses JSON Schema keywords only. It does not implement Kubernetes admission or operator reconciliation.

```bash
python3 kafka/qa/automation/rename.py --builtin
python3 kafka/qa/sources/check-topic-schema.py /path/to/043-Crd-kafkatopic.yaml
python3 -B kafka/edition-2/check-automation-msk.py
python3 kafka/qa/sources/source_coverage.py
python3 kafka/edition-2/check-edition.py
```
