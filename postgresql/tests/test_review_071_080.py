"""Offline examples and evidence contracts. No PostgreSQL connection required."""
import csv
import io
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import chronology_071
import replica_072
import zone_073
import check_075
import audit_delivery_080


def read(folder, n, suffix="*.md"):
    path, = (ROOT / folder).glob(f"{n:03}{suffix}")
    return path.read_text(encoding="utf-8")


def samples(n, kind):
    return re.findall(r"~~~" + kind + r"\n(.*?)~~~", read("labs", n), re.S)


class Review(unittest.TestCase):
    def test_replacement(self):
        sample, = samples(71, "csv")
        for end, result in [("1100", "ORDERED"), ("1200", "INCONCLUSIVE")]:
            self.assertEqual(chronology_071.assess(io.StringIO(sample.replace("1100", end))), result)
        self.assertEqual(chronology_071.assess(io.StringIO(
            sample.replace("1010,1100", "1300,1400"))), "REVERSED")

    def test_replica(self):
        data = json.loads(samples(72, "json")[0])
        self.assertEqual(replica_072.assess(**data), "NO_REPLAY_PROGRESS+GROWING")
        data["now"] = data["after"]["t"] + data["budget"] + 1
        self.assertEqual(replica_072.assess(**data), "UNKNOWN")

    def test_uninitialized_stream(self):
        data = json.loads(samples(72, "json")[0])
        for key in ("before", "after"):
            data[key].update(primary="0/0", flush="0/0", replay="0/0")
        self.assertEqual(replica_072.assess(**data), "UNKNOWN")

    def test_security_guards(self):
        for n, suffix in [(76, "-security-login-tests.sql"), (77, "-session.sql"),
                          (78, "-tenant-tests.sql")]:
            guard = read("labs/sql", n, suffix)
            for term in ("MAINTAIN", "TRIGGER", "SELECT WITH GRANT OPTION"):
                self.assertIn(term, guard)
        self.assertIn("has_any_column_privilege(c.oid,'SELECT')",
                      read("labs/sql", 76, "-security-login-tests.sql"))

    def test_voters(self):
        for count in (1, 2):
            rows = zone_073.model("ABC", count)
            self.assertEqual(len(rows), 4)
            for row in rows:
                self.assertTrue(row["majority_possible"])
                self.assertEqual(row["remote_count_possible"], count == 1)
        for row in zone_073.model("AAB", 1):
            self.assertEqual(row["majority_possible"], row["lost_zone"] != "A")

    def test_barrier_contract(self):
        sql = read("labs/sql", 74, "-check-barrier.sql")
        for term in ("received_tli", "sender_host", "flushed_lsn", "pg_last_wal_replay_lsn",
                     "pg_is_in_recovery()", "public.ch070_marker", "ON_ERROR_STOP"):
            self.assertIn(term, sql)
        self.assertLess(sql.index("AS ready"), sql.index("public.ch070_marker"))

    def test_objectives(self):
        headers, rows = check_075.read(check_075.TEMPLATE)
        for row in rows:
            row.update(result="PASS", execution="LIVE", run_id="synthetic",
                       owner="tester", evidence="example", approval_ref="sample",
                       measured_rpo_seconds="0", rpo_limit_seconds="0",
                       measured_rto_seconds="78", rto_limit_seconds="78")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "synthetic.csv"
            timed = next(row for row in rows if row["phase"] == "D")
            for value, expected in [("78", "READY FOR HUMAN REVIEW"),
                                    ("78.01", "FAIL"), ("", "INCOMPLETE")]:
                timed["measured_rto_seconds"] = value
                with path.open("w", newline="") as f:
                    writer = csv.DictWriter(f, headers)
                    writer.writeheader()
                    writer.writerows(rows)
                self.assertEqual(check_075.check(path)[0], expected)

    def test_column_checks(self):
        for n, suffix, privilege in [(76, "*inspect.sql", "INSERT,UPDATE"),
                                     (77, "-session.sql", "INSERT,UPDATE,REFERENCES"),
                                     (78, "-tenant-tests.sql", "REFERENCES"),
                                     (78, "*inspect.sql", "REFERENCES"),
                                     (80, "*inspect.sql", "SELECT")]:
            self.assertRegex(read("labs/sql", n, suffix),
                             r"has_any_column_privilege\([^\n]*'" + privilege + r"'\)")
        lab = read("labs", 80)
        for verb, direction in [("GRANT", "TO"), ("REVOKE", "FROM")]:
            self.assertIn(f"{verb} SELECT (id) ON app.other_creator {direction} ch076_analyst_login", lab)

    def test_delivery(self):
        source, receiver = samples(80, "csv")
        for budget, expected in [(30, ["during-001"]), (32, [])]:
            result = audit_delivery_080.compare(io.StringIO(source), io.StringIO(receiver), budget)
            self.assertEqual(result["late"], expected)

    def test_templates(self):
        for n in range(71, 81):
            rows = list(csv.DictReader(io.StringIO(read("labs/acceptance", n, "*.csv"))))
            self.assertTrue(rows)
            self.assertEqual(len(rows), len({r["gate_id"] for r in rows}))
            for row in rows:
                self.assertNotIn(None, row)
                self.assertNotIn(None, row.values())
                self.assertIn(row["result"], {"PENDING", "NOT VERIFIED"})

    def test_shell_syntax(self):
        for n in range(71, 81):
            for folder in ("labs", "chapters"):
                for _, block in re.findall(r"(?m)^(~~~|```)bash\n(.*?)^\1$", read(folder, n), re.S):
                    subprocess.run(["bash", "-n"], input=block, text=True, check=True)
