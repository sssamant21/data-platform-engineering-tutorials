# Chapter 093 — Terraform state and infrastructure ownership

[Previous · 092](092-bash-and-python-health-checks.md) · [Master contents](MASTER-TOC.md#part-16) · Part 16 · Automation, Terraform and GitOps

**60 minutes** · Advanced · [Offline Python 3.11+ lab](terraform-review.py) · No Terraform installation, cloud account or Kafka credentials required

## 1. Review a maintenance request · 5 minutes

A pull request promises to standardize resource names. The author expects no interruption to order processing. The proposed change includes a broker disk, a topic manifest and a lag alarm. The pipeline reports that it acquired the Terraform state lock.

Would you approve the maintenance window? By the end of this lesson you will be able to identify the objects at risk, separate a naming change from a replacement and specify what evidence you need before reconsidering the request.

## 2. Connect the configuration to the real object · 15 minutes

Start with one broker. Its disk holds Kafka partition data. Three different records describe that disk.

| Evidence | Example | Question it answers |
|---|---|---|
| Terraform configuration | Resource address `aws_ebs_volume.broker_2` and desired attributes | What should Terraform manage? |
| Terraform state | That address is bound to volume `vol-demo2` | Which existing object does Terraform associate with the address? |
| Cloud inventory and broker records | The lab account and region contain that volume, attached to broker 2 and mounted at its log directory | What is using the object now? |

**State** preserves the association between a resource instance and its remote object. Terraform expects a one-to-one mapping. A disk's resource address is meaningful within the configuration and state being reviewed. Another workspace could use the same address for an entirely different disk. Two different addresses could also mistakenly point to the same disk. Compare the account, region and actual volume ID.

A **backend** determines where Terraform stores state. With a backend that supports locking, a lock coordinates operations that could write that state. A different workspace, another controller or an operator using the cloud console can still affect the real object. A successful lock tells you nothing about whether the disk is safe to replace.

Treat state and saved plans as sensitive. JSON output can expose values hidden in a terminal summary. Use an access-controlled review environment and share only the minimal sanitized evidence. The lab uses invented identifiers throughout.

## 3. Read the proposed actions and check ownership · 15 minutes

A Terraform plan describes proposed changes. For a resource in the JSON plan, read the entire `change.actions` array in order. These examples cover the managed resources in this lab.

| Actions | Interpretation | Review question |
|---|---|---|
| `["no-op"]` | No change proposed | Does the binding still belong here? |
| `["create"]` | Create an object | Does the intended object already exist elsewhere? |
| `["update"]` | Change the existing object | Which attributes and clients are affected? |
| `["delete"]` | Destroy the object | Which data or dependencies would be lost? |
| `["delete", "create"]` | Destroy first, then create a replacement | How would service and data be restored? |
| `["create", "delete"]` | Create first, then destroy the old object | How will data move and how will cutover be verified? |

A reviewer who checks only the first action misses the deletion in the last row. A newly created blank volume does not inherit the old volume's log files merely because it exists before deletion.

**Ownership** means who is authorized to change a particular object or field. In this exercise each object has one approved writer. The platform team independently collected the following evidence from configuration repositories, Terraform bindings and controller records.

| Object | Proposed actions | Approved writer | Observed writers |
|---|---|---|---|
| Broker 2 disk in the lab account | delete, create | Terraform workspace tf-lab | tf-lab |
| KafkaTopic named orders in namespace streaming on lab-7 | update | Argo CD | tf-lab and Argo CD |
| Lag alarm in the lab account | no-op | tf-lab | tf-lab |

Both systems declare the partition count on the **same Kubernetes manifest**. One requests six partitions, the other twelve. The overlap is already visible before any Kafka operation. A controller reading that manifest to reconcile the underlying Kafka topic works at a different layer. Identify the exact object and fields before declaring a conflict.

**Predict the result.** If the disk changes to no-op, can the team proceed? What if the disk stays unchanged but a second Terraform state also claims it?

## 4. Run the offline review · 15 minutes

Save [terraform-review.py](terraform-review.py) and run it from its directory.

```bash
python3 terraform-review.py
```

Expected output

```text
PASS 17 checks
HOLD aws_ebs_volume.broker_2 destructive delete then create
HOLD kubernetes_manifest.orders ownership conflict
Decision: HOLD
```

The first line means the review logic passed its tests. The last line is the decision on the fictional request. The script exits successfully when the exercise runs as expected, including when the decision is HOLD. Do not use its process exit code as a deployment gate.

Read `CHANGES` and `INVENTORY` separately. The first contains reduced examples of plan entries. The second supplies evidence that the plan alone cannot provide. In a real JSON plan, inspect `previous_address` for moves and check for deposed objects before matching addresses. An object can have a move even if its infrastructure action is no-op. This reduced model holds repeated addresses for investigation. The exercise requires one entry for every object in its small, fixed inventory. A real inventory needs a defined scope and current, independent evidence.

Try the following in a scratch copy. Restore the original before each experiment and edit only the indicated fixture, leaving the tests in place.

1. In `CHANGES`, reverse the disk actions to `["create", "delete"]`. The destructive finding remains and its order changes.
2. Change the disk actions to `["no-op"]`. Only the manifest conflict remains.
3. With the original disk actions, add `"tf-other"` to the disk's observed writers in `INVENTORY`. The disk now produces both a destructive finding and an ownership conflict.

The script deliberately recognizes a small set of actions. It cannot inspect provider-specific changes, prove that inventory is authentic, or discover other workspaces. Even a clean result means **continue review**. For example, an in-place change that shortens retention deserves a separate data-impact review.

**Resolve ambiguous identities first.** If one inventory row names `disk` and another adds a trailing space, hold the review and correct the inventory at its source. For a replacement, inspect `replace_paths` when present and compare the affected attributes with the approved change. If a plan is locked, confirm the lock owner and operation before considering recovery. A competing plan is expected to wait or fail.

## 5. Write the review decision · 10 minutes

A useful response says what to hold, who should investigate and what would change the decision.

> Hold this plan. The storage owner should explain why the broker 2 volume would be replaced and identify the affected partitions. The platform and GitOps owners should resolve who manages the orders manifest. Please return a fresh plan and evidence that each object has one approved writer.

For a pure address rename within the same state, Terraform 1.1 and later support a `moved` block. For example, if the original address was `aws_ebs_volume.old_name`, the proposed mapping would be

```hcl
moved {
  from = aws_ebs_volume.old_name
  to   = aws_ebs_volume.broker_2
}
```

Use this only after verifying both names refer to the same intended object. A same-address replacement like the lab's may be caused by an attribute change. Inspect the plan's replacement paths when available. A move cannot fix a provider requirement to replace the disk. For a naming-only request, require a fresh plan showing the existing volume ID preserved with no destructive action.

If replacement is intentional, separate it into a storage change. Check replica placement and in-sync replicas for affected partitions, remaining capacity, recovery procedures and how the team will verify reads and writes after cutover. Preserve the existing recovery path until data and service checks pass.

For the manifest, agree on one desired partition count and one writer. Coordinate a reviewed handoff that preserves the live resource. Simply deleting a Terraform declaration can propose destroying the object. Verify the new plan and GitOps diff together, then check the live manifest and Kafka topic after reconciliation.

**Exit check.** Removing the disk replacement leaves the manifest conflict open. A second state claiming the disk adds a separate problem even if both plans show no changes today. Record the object identity, conflicting writers and required evidence for each finding.

**Lab observation.** The local-provider rehearsal used a file in place of a volume. A second plan failed while a Terraform console held the state lock. Applying the move preserved both the file ID and its inode. Both replacement orders triggered the review gate and neither replacement plan was applied. Remote state and AWS lifecycle behavior require separate checks.

### Primary references

- [HashiCorp — Terraform state and object bindings](https://developer.hashicorp.com/terraform/language/state)
- [HashiCorp — State locking](https://developer.hashicorp.com/terraform/language/state/locking)
- [HashiCorp — JSON plan format and action arrays](https://developer.hashicorp.com/terraform/internals/json-format)
- [HashiCorp — Sensitive values in JSON output](https://developer.hashicorp.com/terraform/cli/commands/show)
- [HashiCorp — Refactoring with moved blocks](https://developer.hashicorp.com/terraform/language/modules/develop/refactoring)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 094, Argo CD reconciliation and drift](094-argo-cd-reconciliation-and-drift.md)
