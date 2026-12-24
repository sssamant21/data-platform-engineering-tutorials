# Chapter 092 — Isolated Restore Automation Runbook

**Status:** NOT EXECUTED

## Inputs
- Incident/change ID:
- Run ID, independent lock owner and outer deadline:
- Recovery target (time/LSN/restore point):
- Approved RPO/RTO:
- Backup generation and WAL chain:
- Source and DR storage locations:
- PostgreSQL version and timeline:
- Recovery operator and independent verifier:

## STOP gates
- Destination is isolated and disposable:
- Backup manifest and WAL continuity verified:
- Independent storage credentials and encryption keys available:
- Restore target is reachable:
- No production routes, archive writes, external jobs or competing controllers:
- Verified working directory, mount targets, signal files and effective settings:
- Sufficient compute/storage and approved data access:

## Restore sequence
1. Allocate isolated destination with explicit run ID.
2. Copy/decrypt verified base backup and WAL.
3. Validate backup manifest and permissions.
4. Review the isolated working copy and configure archive retrieval, target, timeline and pause action. Confirm hot standby is enabled and automatic promotion disabled.
5. Start PostgreSQL and monitor the deadline. Require the intended target in logs and a confirmed paused state.
6. Verify the earlier marker exists and the later marker is absent. Record timeline, replay LSN, endpoint and UTC times.
7. Run read-only application checks. Keep write tests separate under single-writer controls.
8. Save redacted evidence and record restore duration separately from service RTO and recovery point age.
9. Shut down the isolated copy without resuming replay. Release the run lock after confirming shutdown. Remove only approved disposable resources.

## Production cutover
**Separate authorization required.** Confirm old primary fencing and single-writer authority per Chapter 091 before any client write routing.

## Failure handling
- Timeout, unexpected writer or lost lock — hold routing, isolate the target and reconcile controller state before retrying in a fresh directory.
- Wrong boundary — preserve logs and marker results. Never silently relax the target.
- Missing WAL: fail closed; preserve evidence.
- Decryption failure: escalate IAM/KMS; do not bypass controls.
- Corrupt backup: select independent verified generation.
- Unmet RPO/RTO: incident commander decides recovery alternative.
