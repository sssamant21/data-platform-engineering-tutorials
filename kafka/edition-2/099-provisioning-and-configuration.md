# Chapter 099 — Provisioning and configuration

[Previous · 098](098-vpc-connectivity-and-client-identity.md) · [Master contents](MASTER-TOC.md#part-17) · Part 17 · AWS and Amazon MSK

**60 minutes** · Professional · [Offline storage calculator](msk-storage.py) · Python 3.11+ · No AWS account required for the exercise

## 1. Review the request · 5 minutes

A team wants to provision the orders workload from Chapters 097 and 098 on Amazon MSK Provisioned with Standard brokers. The request says “latest Kafka, three brokers, 600 GiB each.” Would you approve it?

**Provisioning** creates the cluster and its infrastructure. **Configuration** sets how brokers, topics and clients behave. A cluster can reach the ACTIVE state while its topic still has the wrong retention period or a consumer lacks access. Your review should separate those decisions.

| Input | Proposed value |
|---|---|
| Region and network | us-east-1, private IPv4, three subnets in distinct Availability Zones |
| Broker candidate | Three kafka.m5.large Standard brokers, subject to regional availability and load testing |
| Storage | 600 GiB of EBS per broker, no tiered storage |
| Orders topic | 12 partitions, replication factor 3, minimum in-sync replicas 2 |
| Workload | 2 MiB/s of compressed data across all leaders, projected to grow by 25% |
| Recovery requirement | Read the previous 48 hours of orders |
| Client | EKS consumer using the private IAM listener from Chapter 098 |

Your deliverable is a decision with a version selection method, a storage calculation, a test plan and explicit reasons to hold any unverified item.

## 2. Resolve the version and placement · 10 minutes

“Latest” does not identify a reproducible release. Record the exact MSK version identifier, the Region, the date checked and the evidence that the applications and tools support that choice.

An authorized reviewer can run this optional read-only AWS CLI query in the target account. The offline lab below does not depend on it.

```bash
aws kafka list-kafka-versions --region us-east-1 \
  --query 'KafkaVersions[?Status==`"ACTIVE"`].Version' --output json
```

Use the result as a shortlist. Keep automatic pagination enabled. An empty array supplies no approved version. A failed command is a collection error. Neither result justifies choosing a version from memory. Check AWS version support dates, the intended broker type, required features, client libraries, connectors, monitoring agents and custom configuration compatibility. Test the selected combination. Record the approved version in the provisioning request and schedule a review before support ends. Leave the decision open if you lack that evidence.

For this three-zone design, choose one eligible subnet per zone and plan one broker per zone. Check free subnet addresses, account quotas, client routes and security groups. Confirm the actual broker locations after creation. Validate private DNS and the IAM bootstrap path from the EKS workload.

**Placement check.** Twelve partitions with three replicas produce 36 replica assignments. With exactly three brokers each broker carries all twelve partitions once. An even leader distribution would give four leaders per broker. Four busy leaders can still produce much more traffic than four quiet ones. Inspect both placement and measured load.

## 3. Size the storage · 20 minutes

Use the compressed log rate before replication. The input is already the sum across all twelve partitions. Multiplying it by twelve again would overstate storage.

For this exercise reserve 40 GiB per broker for other data and overhead, then require the total modeled footprint to stay at or below 70% of provisioned storage. These are local planning assumptions. Replace them with measurements of other topics, internal data, indexes, segment cleanup delays and recovery needs before deployment.

| Calculation at projected load | Result |
|---|---:|
| Compressed rate across leaders, 2 × 1.25 | 2.5 MiB/s |
| One copy for 48 hours, 2.5 × 48 × 3,600 ÷ 1,024 | 421.875 GiB |
| Three copies across the cluster | 1,265.625 GiB |
| Per broker including overhead, 1,265.625 ÷ 3 + 40 | 461.875 GiB |
| Allowed footprint on a 600 GiB volume, 600 × 0.70 | 420 GiB |
| Shortfall against the target, 461.875 − 420 | 41.875 GiB |
| Minimum whole GiB per broker, round 461.875 ÷ 0.70 upward | 660 GiB |

The shortfall measures how much the plan exceeds the chosen utilization target. A 600 GiB disk would still have physical free space. At 660 GiB the allowable footprint is 462 GiB, leaving only 0.125 GiB inside the target. That is a mathematical minimum for a new request. For an existing cluster separately check storage update restrictions and the time needed for expansion.

Download [msk-storage.py](msk-storage.py) and run it from its directory.

```bash
python3 msk-storage.py
```

Expected output in GiB per broker

```text
PASS 60 boundary checks and 6 invalid inputs
baseline: payload=337.500 minimum=540 margin=+42.500 FITS
growth: payload=421.875 minimum=660 margin=-41.875 HOLD
revised: payload=421.875 minimum=660 margin=+28.125 FITS
longer: payload=527.344 minimum=811 margin=-77.344 HOLD
```

The script accepts whole KiB/s, hours and GiB. For example, 2.5 MiB/s equals 2,560 KiB/s. It uses exact fractions for decisions and rounds only the displayed values. **FITS** covers the storage model alone. The calculator does not enforce MSK service limits or regional availability. The model assumes three brokers with replication factor three. Revisit the placement calculation if either changes.

**Challenge.** The recovery owner needs 48 hours of history plus 12 hours of additional margin for delayed recovery. At 2.5 MiB/s the 60-hour scenario needs at least 811 GiB per broker. In a scratch copy, change only the final scenario's volume from 700 to 810 and then 811. Predict which value passes. Check that 810 still falls short and 811 passes.

Storage alone cannot extend history. If the additional window is required, also review the topic retention setting, any size-based limits and the measured replay rate. Increasing retention after records have expired cannot restore them. AWS allows Standard broker EBS storage to grow but does not support shrinking it in place. Review the cost of each candidate before committing.

## 4. Separate configuration from capacity · 15 minutes

Keep an owner and a verification method for each layer.

| Layer | Proposed setting or decision | Acceptance evidence |
|---|---|---|
| MSK cluster | Exact Kafka version, Standard broker type, subnet IDs and volume size per broker | Approved request matches the observed cluster and broker inventory |
| Broker configuration | Document AWS defaults and any required overrides. Pin the custom configuration ARN and revision when used. | Review the selected revision against the Kafka version and inspect effective settings |
| Orders topic | 12 partitions, replication factor 3, min.insync.replicas 2, cleanup.policy delete | Describe every partition and inspect effective topic settings |
| Retention | 172,800,000 ms for 48 hours or 216,000,000 ms for 60 hours, subject to owner approval | Check retention.ms and retention.bytes, then replay known records near the required age |
| Clients | Producer acks=all and the intended consumer group and IAM role | Observe acknowledged writes, group progress and reconciled order IDs |

A healthy storage projection cannot establish whether the proposed broker type can sustain peak traffic. Use an isolated benchmark with representative message sizes, compression, keys, consumer groups and replay traffic. Record per-broker CPU, disk activity, network throughput, producer latency, consumer lag and in-sync replicas. AWS recommends keeping Standard broker CPU User plus CPU System below 60% to leave headroom. Check each broker and the application objectives together.

Rehearse a controlled broker disruption in an approved test environment. Confirm that the remaining brokers can serve the workload, that the ISR recovers and that clients catch up within the team's objective. Do not infer these outcomes from the calculator.

**Bind the storage check to the recovery requirement.** At the projected rate, 700 GiB per broker clears the 48-hour estimate of 660 GiB but falls below the 60-hour minimum of 811 GiB. Record which window the owner approved. A longer recovery requirement changes both the storage calculation and the retention review. Hold the request if any selected subnet lacks a usable zone ID.

## 5. Record the decision · 10 minutes

Write a short recommendation. Include the specific condition that would change your choice.

> Hold the original request. The platform team must pin a supported version and demonstrate the proposed broker type under peak and recovery load. For 48 hours at projected traffic, evaluate 700 GiB per broker. If the recovery owner requires 60 hours, evaluate at least 811 GiB under the current assumptions and revise topic retention as well. Confirm cost, replay behavior and per-broker headroom before provisioning production.

**Exit check.** Explain why each broker stores all twelve partitions in this design, why the 41.875 GiB shortfall requires 60 GiB of additional volume, and why a successful 48-hour storage estimate cannot prove that a consumer can recover two days of data. Bring the candidate sizes and benchmark measurements to Chapter 100.

**Lab observation.** The CLI read two pages from a local endpoint and filtered out deprecated entries. Offline checks rejected the 600 GiB request, a deprecated version and repeated zone labels. A 700 GiB candidate fit the 48-hour model but fell below the 811 GiB minimum at 60 hours. The simulated API returned CREATING. No AWS resources were provisioned.

### Primary references

- [AWS — Create an MSK Provisioned cluster](https://docs.aws.amazon.com/msk/latest/developerguide/msk-create-cluster.html) · [Provisioning fields and units](https://docs.aws.amazon.com/cli/latest/reference/kafka/create-cluster-v2.html)
- [AWS — List Kafka versions](https://docs.aws.amazon.com/cli/latest/reference/kafka/list-kafka-versions.html) · [Supported versions and lifecycle](https://docs.aws.amazon.com/msk/latest/developerguide/supported-kafka-versions.html)
- [AWS — Standard broker best practices](https://docs.aws.amazon.com/msk/latest/developerguide/bestpractices.html) · [EBS storage expansion](https://docs.aws.amazon.com/msk/latest/developerguide/msk-update-storage.html)
- [AWS — MSK Provisioned configuration](https://docs.aws.amazon.com/msk/latest/developerguide/msk-configuration.html)
- [Apache Kafka — Topic retention and replication settings](https://kafka.apache.org/41/configuration/topic-configs/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 100, CloudWatch, scaling and spend](100-cloudwatch-scaling-and-spend.md)
