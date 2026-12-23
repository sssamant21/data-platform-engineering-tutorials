"""Bounded commit and cleanup replay checks for the Chapter 004 lab."""
import argparse
import json
import os
from pathlib import Path
import re
import runpy
import secrets
import subprocess
import tempfile
import time

HERE = Path(__file__).resolve().parent
H = runpy.run_path(str(HERE / "012-hba-lab.py"))
SQL = HERE.parent / "labs/sql"
PORTS = {"primary": 55432, "standby1": 55433, "standby2": 55434}


def check(ok, message):
    if not ok:
        raise ValueError(message)


def lsn(value):
    check(isinstance(value, str) and re.fullmatch(r"[0-9A-F]{1,8}/[0-9A-F]{1,8}", value),
          "Missing or malformed WAL position")
    hi, lo = value.split("/")
    return (int(hi, 16) << 32) + int(lo, 16)


def ready(row, baseline, target, needed):
    check(row["identity"] == baseline["identity"], "Node identity, timeline or start changed")
    check(row["streaming"] is True and row["pause"] == "not paused", "Receiver unavailable or paused")
    check(row["schema_clear"] is True and row["probe"] in ("absent", "match"),
          "Unexpected schema or probe collision")
    if target is not None and lsn(row["position"]) < lsn(target):
        return False
    check(row["probe"] == needed, "Fresh snapshot disagrees with the replay target")
    return True


def drill(root):
    H["guard"](root)
    H["check_client"](root)
    start = H["admin_start"](root)
    system = H["admin_value"](root, "(SELECT system_identifier::text FROM pg_control_system())", start)
    check(re.fullmatch(r"[0-9]+", system), "Unexpected cluster identifier")
    env = H["env_for"](root / "credentials.pgpass")
    env["PGAPPNAME"] = "chapter048"
    folder = Path(tempfile.mkdtemp(prefix="evidence-048-", dir=root))
    print(folder, flush=True)
    token = "ch048_" + secrets.token_hex(16)
    key = -1 - secrets.randbelow(2**30)
    def save(name, data):
        H["private_write"](folder / name, data)

    save("attempt.json", json.dumps(dict(token=token, id=key, system=system, start=start)).encode())

    def call(node, query=None, script=None, label=None, position=None):
        primary = node == "primary"
        gate = H["predicate"](root, "lab_admin")
        if primary:
            gate += f" AND extract(epoch FROM pg_postmaster_start_time())::text='{start}'"
        else:
            gate = gate.replace("NOT pg_is_in_recovery()", "pg_is_in_recovery()")
            gate = gate.replace("/primary", "/" + node).replace("=55432", "=" + str(PORTS[node]))
        gate += f" AND (SELECT system_identifier::text FROM pg_control_system())='{system}'"
        cmd = H["args_for"](root, "lab_admin")
        cmd[cmd.index("-p")+1] = str(PORTS[node])
        cmd += ["-v", "confirmation=reserved-ch048", "-v", f"probe_id={key}", "-v", f"token={token}",
                "-c", "SELECT 1 / CASE WHEN " + gate + " THEN 1 ELSE 0 END"]
        if position:
            cmd += ["-c", "SELECT " + position]
        cmd += ["-f", str(SQL/f"048-{script}.sql")] if script else ["-c", query]
        p = subprocess.run(cmd, env=env, capture_output=True, timeout=15, stdin=subprocess.DEVNULL)
        if label:
            save(label+".out", p.stdout)
            save(label+".err", p.stderr)
        check(p.returncode == 0 and not p.stderr.strip() and p.stdout.startswith(b"1\n"),
              f"{node} query or identity check failed")
        return p.stdout[2:].decode().strip()

    def sample(node):
        if node == "primary":
            extra = """'streaming',(SELECT count(*)=2 AND count(*) FILTER
              (WHERE application_name IN ('standby1','standby2') AND state='streaming'
               AND sync_state='async')=2 AND count(DISTINCT application_name)=2 FROM pg_stat_replication),
              'pause','not paused'"""
            timeline = "NULL::integer"
        else:
            extra = """'streaming',EXISTS(SELECT FROM pg_stat_wal_receiver
              WHERE status='streaming' AND sender_host='127.0.0.1' AND sender_port=55432),
              'pause',pg_get_wal_replay_pause_state()"""
            timeline = "(SELECT received_tli FROM pg_stat_wal_receiver)"
        # Take the visibility snapshot in a separate statement after observing replay.
        position = "pg_current_wal_flush_lsn()" if node == "primary" else "pg_last_wal_replay_lsn()"
        raw = call(node, position=position, query=f"""SELECT json_build_object(
          'identity',json_build_array(current_setting('data_directory'),pg_postmaster_start_time(),{timeline}),
          'schema_clear',to_regnamespace('ch048') IS NULL,
          'probe',COALESCE((SELECT CASE WHEN payload='{token}' THEN 'match' ELSE 'collision' END
                            FROM public.lab_probe WHERE id={key}),'absent'),{extra})""")
        pos, body = raw.splitlines()
        lsn(pos)
        return dict(json.loads(body), position=pos)

    def diagnostics(stage):
        for node in PORTS:
            call(node, script="primary" if node == "primary" else "standby", label=stage+"-"+node)

    diagnostics("before")
    baseline = {node: sample(node) for node in PORTS}
    for row in baseline.values():
        ready(row, row, None, "absent")
    save("baseline.json", json.dumps(baseline).encode())
    results = {}
    for stage, expected in (("workload", "match"), ("cleanup", "absent")):
        target = call("primary", script=stage, label=stage)
        lsn(target)
        if stage == "cleanup":
            check(lsn(target) > lsn(results["workload"]["target"]), "Cleanup boundary did not advance")
        began = time.monotonic()
        for attempt in range(60):
            rows = {node: sample(node) for node in PORTS}
            save(f"{stage}-{attempt}.json", json.dumps(rows).encode())
            states = [ready(rows[node], baseline[node], target, expected) for node in PORTS]
            elapsed = time.monotonic() - began
            check(elapsed <= 60, "Replay observation deadline exceeded")
            if all(states):
                break
            time.sleep(0.5)
        else:
            raise ValueError("Replay not confirmed on every node")
        results[stage] = {"target":target, "observation_seconds":elapsed}
        diagnostics(stage+"-observed")
    save("verified.json", json.dumps(results, indent=2).encode())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reserved-disposable-lab", required=True, action="store_true")
    parser.parse_args()
    drill(Path(os.environ["PG_LAB_ROOT"]))
