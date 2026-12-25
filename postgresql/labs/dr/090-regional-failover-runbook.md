# Chapter 090 — Regional Failover and Failback Runbook

**Status:** DESIGN / NOT EXECUTED

## 1. Incident declaration
- Service disruption UTC and detection UTC:
- Incident ID and declaration UTC:
- Incident commander:
- Original primary and region:
- DR candidate and region:
- RPO/RTO target:
- Application owner and approver:

## 2. Pre-promotion STOP gates
- Writes paused and competing HA actions inhibited under one authority:
- Fence mechanism, resource identity, UTC completion and independent verifier:
- Restart protection, direct clients, scheduled jobs and old HA candidates covered:
- Evidence old writer cannot accept writes:
- Network partition vs confirmed primary loss distinguished:
- Physical cluster identity, timeline history and candidate selection:
- Last confirmed flush, replay and archive availability with sample UTC:
- Last contiguous recoverable operation, missing acknowledged IDs and uncertainty:
- Loss assessment compared to approved RPO and business loss policy:
- Backup/archive and alternate recovery options reviewed:
- DR capacity and application routing ready:
- Promotion explicitly authorized:

**If fencing or writer authority is uncertain: STOP. Do not promote.**

Missing evidence, a stale controller view or an unresolved loss decision blocks the exercise. Escalate to incident command. Keep the old writer isolated even if the promotion request times out.

## 3. Promotion (approved disposable test or real incident only)
Use one controller for one designated candidate. If the response is ambiguous, freeze further actions and reconcile controller ownership, recovery state and timeline. Never retry blindly or redirect traffic back to a divergent writer.

- UTC start and completion:
- Supported operator/provider/HA promotion method:
- Resulting timeline and primary status:
- Check synchronous standby requirements and available acknowledgment paths:
- Commit an approved unique synthetic marker and read it back via a fresh writer connection:
- Drain stale pools and verify direct connections cannot bypass the fence:
- Application routing updated:
- Old primary access still blocked:
- UTC service restoration:
- Recovery point age at disruption and acknowledged operations missing:
- Elapsed seconds from disruption to application acceptance versus RTO:

## 4. Verification
- Exactly one writable primary:
- Application read/write and p95/p99:
- Replica health and WAL archive:
- New timeline WAL archived and retrievable, independent backup and isolated restore verified:
- Security, secrets and monitoring:
- Stakeholder notification:

## 5. Failback
- Preserve and quarantine old primary:
- Identify timeline divergence:
- Determine supported pg_rewind/reseed/rebuild:
- Rejoin as standby only after validation:
- Verify catch-up and reconcile divergent writes before switchover:
- Obtain separate approval and quiesce writes on the current primary.
- Record a new committed marker, post-commit flush position and timeline. Verify replay through that barrier and marker visibility on the returning standby using the [planned transfer checks](../074-postgresql-cross-region-replication-dr-cutover-and-failback-lab.md).
- Keep the freeze in force. Repeat the fencing, authorization, promotion, routing and reconciliation gates with regions reversed.
- Final evidence and signoff:

Do not treat DNS updates alone as sufficient fencing.
