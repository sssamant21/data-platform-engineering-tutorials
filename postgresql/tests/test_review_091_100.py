"""Offline template, example and script checks. No service acceptance."""
import csv
import hashlib
from pathlib import Path
import re
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
LABS = ROOT / "labs"


def asset(folder, pattern):
    path, = (LABS / folder).glob(pattern)
    return path


def records(folder, pattern):
    with asset(folder, pattern).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        rows = list(reader)
        if (len(reader.fieldnames) != len(set(reader.fieldnames))
                or any(None in r or None in r.values() for r in rows)):
            raise ValueError(pattern)
        return rows


def sql(n):
    return asset("sql", f"{n:03}*.sql").read_text(encoding="utf-8")


class FinalReview(unittest.TestCase):
    def test_gate_inventory(self):
        for n, (prefix, count) in enumerate(zip(
                ("FAIL", "REC", "OBS", "CAP", "ORR", "INC", "RCA", "AUTO", "REL", "FINAL"),
                (18, 18, 18, 19, 19, 18, 15, 16, 16, 16)), 91):
            rows = records("acceptance", f"{n:03}*scorecard.csv")
            self.assertCountEqual([r["gate_id"] for r in rows],
                                  [f"{prefix}{i:02}" for i in range(1, count + 1)])
            for row in rows:
                self.assertEqual(row["mandatory"], "yes")
                self.assertIn(row["result"], ("NOT VERIFIED", "PENDING"))

    def test_failover_outcomes(self):
        rows = records("dr", "091*matrix.csv")
        decisions = {r["scenario"]: r["expected_decision"] for r in rows}
        self.assertEqual(len(decisions), 13)
        for case in ("clean_primary_stop", "network_partition", "expired_evidence",
                     "lost_quorum", "unknown_loss", "fencing_api_failure"):
            self.assertEqual(decisions[case], "STOP")
        self.assertEqual(decisions["promotion_timeout"], "RECONCILE")
        self.assertEqual(decisions["competing_writes"], "CONTAIN")

    def test_restore_marker_order(self):
        lab = asset(".", "092*.md").read_text(encoding="utf-8")
        steps = [lab.index(token) for token in ("VALUES ('r001_before')",
                 "pg_create_restore_point(", "VALUES ('r001_after')", "pg_verifybackup ./",
                 "recovery_target_action = 'pause'", "pg_get_wal_replay_pause_state()")]
        self.assertEqual(steps, sorted(steps))
        self.assertIn("(1, 1, 0)", lab)

    def test_feedback_age(self):
        for n in (91, 93, 94):
            self.assertIn("client_addr,reply_time", sql(n))

    def test_dr_contract(self):
        rows = records("dr", "094*matrix.csv")
        self.assertCountEqual([r["scenario_id"] for r in rows],
                              [f"SIM{i:02}" for i in range(1, 14)])
        self.assertTrue(all(r["fencing_before_writer_activation"] == "yes" for r in rows))
        self.assertTrue(all(r["status"] == "PENDING" for r in rows))

    def test_orr_template_blocks(self):
        run = subprocess.run([sys.executable, str(asset("acceptance", "check_orr_095.py")),
                              str(asset("acceptance", "095*scorecard.csv")),
                              "2026-12-23T12:00:00Z", "v1"], capture_output=True, text=True)
        self.assertEqual(run.returncode, 1)
        self.assertEqual(run.stdout.count("lacks a mandatory pass"), 19)

    def test_incident_inspection(self):
        for n in (96, 97):
            script = sql(n)
            self.assertIn("BEGIN READ ONLY", script)
            self.assertIn("pg_blocking_pids(pid)", script)
            self.assertNotRegex(script, r"pg_(cancel|terminate)_backend\s*\(")
        self.assertIn("WHERE NOT granted", sql(96))
        self.assertIn("clock_timestamp()-waitstart", sql(96))

    def test_collector_pin(self):
        runner = asset("scripts", "098*.ps1").read_text(encoding="utf-8")
        digest = hashlib.sha256(sql(98).encode("utf-8")).hexdigest()
        self.assertIn(digest, runner.lower())
        for marker in ("PG098_BEGIN", "PG098_COMPLETE"):
            self.assertIn(marker, runner)
            self.assertIn(marker, sql(98))

    def test_collector_scope(self):
        for term in ("inet_server_addr()", "inet_server_port()",
                     "pg_has_role(current_user, 'pg_read_all_stats', 'USAGE') AS has_read_all_stats"):
            self.assertIn(term, sql(98))

    def test_scheduled_activity_visibility(self):
        runner = asset("scripts", "098*.ps1").read_text(encoding="utf-8")
        self.assertIn('-v require_activity_stats=on', runner)
        gate = sql(98).split('AS approved_session', 1)[0]
        self.assertIn("NOT :'require_activity_stats'::boolean", gate)
        self.assertIn("pg_has_role(current_user, 'pg_read_all_stats', 'USAGE')", gate)

    def test_schedule_mapping(self):
        rows = records("automation", "098*.csv")
        gates = {r["gate_id"] for r in records("acceptance", "098*scorecard.csv")}
        mapping = {r["control_id"]: set(r["gate_ids"].split()) for r in rows}
        self.assertEqual(len(mapping), 8)
        self.assertTrue(all(ids and ids <= gates for ids in mapping.values()))
        self.assertIn("AUTO06", mapping["AUTO02"])
        self.assertNotIn("AUTO02", mapping["AUTO02"])

    def test_preflight_contract(self):
        for n in (99, 100):
            script = sql(n)
            for term in ("session_user <> current_user", "NOT rolsuper", "pg_monitor",
                         "server_start", "server_ip", "server_port", "wal_sample_utc"):
                self.assertIn(term, script)
            self.assertLess(script.index("ROLLBACK;"), script.index("PREFLIGHT_COMPLETE"))

    def test_scenario_coverage(self):
        for n, field, prefix, count, manual in [
                (99, "test_id", "T", 10, {"REL01", "REL14", "REL15", "REL16"}),
                (100, "exercise_id", "EX", 12, set())]:
            rows = records("acceptance", f"{n:03}*matrix.csv")
            gates = {r["gate_id"] for r in records("acceptance", f"{n:03}*scorecard.csv")}
            self.assertCountEqual([r[field] for r in rows],
                                  [prefix + str(i).zfill(3 if n == 99 else 2)
                                   for i in range(1, count + 1)])
            mapped = {gate for row in rows for gate in row["gate_ids"].split()}
            self.assertEqual(mapped, gates - manual)
            for row in rows:
                self.assertIn("scope_id", row)
                self.assertEqual(row["status"], "NOT VERIFIED")
                self.assertEqual(row["approval_required"], "yes")
            for gate, expected in ({"REL10": {"T005", "T010"}} if n == 99 else {
                    "FINAL02": {"EX02", "EX07"}, "FINAL09": {"EX06", "EX07"},
                    "FINAL10": {"EX09", "EX11"}}).items():
                self.assertEqual({r[field] for r in rows if gate in r["gate_ids"].split()}, expected)

    def test_shell_syntax(self):
        for n in range(91, 101):
            for folder in ("labs", "chapters"):
                path, = (ROOT / folder).glob(f"{n:03}*.md")
                for _, block in re.findall(r"(?m)^(~~~|\x60{3})(?:bash|sh)\n(.*?)^\1$",
                                           path.read_text(encoding="utf-8"), re.S):
                    subprocess.run(["bash", "-n"], input=block, text=True, check=True)
