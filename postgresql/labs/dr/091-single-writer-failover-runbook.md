# Chapter 091 — Single-Writer Failover Runbook

**Status:** NOT EXECUTED

## Incident authority
- Incident ticket:
- Service disruption, detection and declaration UTC:
- Controller identity, exclusive grant and generation:
- Competing promotion mechanisms inhibited:
- Commander and approver:
- Old primary / region:
- Candidate standby / region:
- RPO and RTO:

## Mandatory STOP gates
- Old primary fenced:
- Completed fence action ID, immutable resource identity and UTC:
- Independent evidence source, verifier, expiry and restart protection:
- Local HA candidates, bypass paths and scheduled jobs isolated:
- Direct and pooled write routes blocked:
- Candidate WAL receive/replay position:
- Confirmed cluster ancestry, candidate timeline and archive continuity:
- Last contiguous checkpoint, missing acknowledged IDs and uncertain outcomes:
- Bounded loss within approved policy and data owner signoff:
- DR capacity and dependencies ready:
- Backups and archive available:
- Authorized promotion method:

Require evidence for every gate before submission. An unknown or stale result means STOP. Recheck the fence, authority and target identity immediately before submission and before releasing traffic. Escalate changed evidence to incident command.

## Exceptional outcomes

- **Timeout or lost reply** — Retain the fence and write hold. Reconcile the existing operation ID, controller term, database role and timeline. Do not resubmit or select another node while uncertain.
- **Conflicting writes** — Block writes on both sides, verify isolation independently and preserve both histories. Require incident command and data owner reconciliation before any rewind, reseed or reopening.
- **Stale pool or failed canary** — Keep general traffic closed. Drain and reconnect pools, check acknowledgment requirements and resolve any unknown commit outcome before another attempt.

## Approved promotion
- Promotion UTC start/end:
- Operator/provider action reference:
- New primary role confirmed:
- Controller grant and database identity agree:
- Synchronous acknowledgment paths ready:
- Canary ID committed and read back through fresh writer connection:
- Old pooled connections drained and scheduled jobs controlled:
- All old-primary write paths rejected:
- Application read/write and p95/p99:
- Replication and backups reestablished:
- Validated application restoration UTC:
- Recovery point age, missing acknowledged operations and total disruption duration:
- New timeline archive retrieval and independent restore evidence:

## Former primary handling
- Quarantine evidence:
- Timeline divergence:
- pg_rewind eligibility or fresh rebuild:
- Rejoined as standby:
- Independent reviewer signoff:

DNS change is not fencing. Do not store secrets in the runbook.
