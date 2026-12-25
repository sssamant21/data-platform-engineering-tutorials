# Chapter 068 — Replication Slots, WAL Retention and Lag Management Lab

**PostgreSQL 18 · Disposable primary only** · [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-061-070.md)

## 1. Prepare a dedicated primary

Use a fresh isolated cluster with no senders, slots, CDC clients or other writers. Use a direct TCP connection and a dedicated psql service named lab068 with verified TLS and protected credentials. Create an empty lab068 database with a trusted public schema. The lab role needs REPLICATION, CREATE on that schema, monitoring access and permission to call pg_control_system(). Use wal_level replica or logical and at least one available slot.

From the provisioning record set LAB_ID to the cluster system identifier, LAB_IP to the server IP and LAB_PORT to the port. Verify all three independently. Identify the actual pg_wal filesystem, record free bytes, set a minimum free-space reserve and monitor it separately throughout. Stop on unexpected activity or falling headroom. The row limit cannot guarantee a byte ceiling.

## 2. Record a baseline

Run these Bash commands from the postgresql tutorial directory. Use separate psql processes without a pooler. Stop after any error and verify cleanup.

~~~bash
psql -X "service=lab068" -f labs/sql/068-slot-and-lag-inspect.sql
~~~

Save the [inspection output](sql/068-slot-and-lag-inspect.sql), including sample time, wal_bytes, stats_reset, archive settings, slot limit and idle timeout. Confirm the slot list is empty and public.ch068_wal_probe does not exist.

## 3. Observe WAL retention

~~~bash
psql -X "service=lab068" -v expected_id="${LAB_ID:?}" -v expected_ip="${LAB_IP:?}" \
  -v expected_port="${LAB_PORT:?}" -v confirm=isolated068 -f labs/sql/068-slot-probe.sql
~~~

The [probe](sql/068-slot-probe.sql) reserves WAL immediately for a temporary physical slot owned by this session. Its active PID identifies the lab session even without a streaming consumer. A regular logged table generates WAL during 1,000 inserts. Rolling back undoes the table creation and inserts while the WAL already generated remains. A pre-existing table causes an error. Never change the script to reuse one.

Record the printed name, stable restart position, positive generated span and final restart distance. The insert position includes WAL still buffered in memory. The inspection query uses the write position, which can trail it. These spans include concurrent cluster activity. Expect a protected slot and no invalidation. A NULL safe_wal_size is possible with unlimited retention.

## 4. Verify cleanup and take a second sample

~~~bash
psql -X "service=lab068" -v ON_ERROR_STOP=1 -c "SELECT to_regclass('public.ch068_wal_probe') IS NULL AS table_absent, NOT EXISTS (SELECT FROM pg_replication_slots) AS slots_absent"
psql -X "service=lab068" -f labs/sql/068-slot-and-lag-inspect.sql
~~~

Require both booleans true after the probe session exits. If either fails, stop and investigate the endpoint and session. Do not delete objects by name. WAL files can remain for recycling after the slot disappears.

## 5. Estimate response time

Allow statistics to refresh and take another fresh sample if needed. Fill a new row in the [worksheet](monitoring/068-wal-capacity-worksheet.csv) using the same primary and matching reset timestamps. Divide the increase in wal_bytes by elapsed seconds. Measure net filesystem growth separately. Leave unavailable estimates blank. Use a peak-rate scenario for planning, since the short lab burst is unrepresentative.

Run `python3 scripts/wal_budget_068.py` for the chapter example. Compare 300 seconds of slot headroom with 1,200 seconds to the disk reserve. Explain why the 900-second outage needs intervention. For an unreserved slot, escalate immediately. For an invalid slot, identify the reason and plan recovery with the owner. Simulate these decisions on paper.

## 6. Acceptance

| Evidence required | Status |
|---|---|
| Verified endpoint, free-space reserve and baseline | Pending |
| Temporary slot identity, WAL progression and status | Pending |
| Fresh connection confirms table and slot absent | Pending |
| Rate, independent budgets, alert lead time and missing data documented | Pending |
| Archive health, consumer ownership and reseed decision reviewed | Pending |

This exercise leaves persistent-slot disconnection, real CDC recovery and checkpoint invalidation untested.

[Return to Chapter 068](../chapters/068-postgresql-replication-slots-wal-retention-and-lag-management.md) · [Course index](../README.md)
