"""Offline regression checks for the PostgreSQL 081–090 review."""
import csv
from datetime import datetime
import io
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import drift_083
import upgrade_check_082 as upgrade


def source(folder, pattern):
    file, = (ROOT / folder).glob(pattern)
    return file.read_text(encoding="utf-8")


class Review(unittest.TestCase):
    def test_restore_checks_both_rows(self):
        sql = source("labs/sql", "081-verify.sql")
        for term in ("count(*) FROM app081.documents)=2", "id=1 AND body='postgres'",
                     "id=2 AND body='xyz'", "i.indisvalid AND i.indisready"):
            self.assertIn(term, sql)

    def test_upgrade_plan(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            ob, nb, old, new = [root / name for name in ("ob", "nb", "old", "new")]
            for binaries, data, major in [(ob, old, "17"), (nb, new, "18")]:
                binaries.mkdir()
                (binaries / "postgres").touch()
                (data / "global").mkdir(parents=True)
                (data / "global/pg_control").touch()
                (data / "PG_VERSION").write_text(major)
            (nb / "pg_upgrade").touch()
            argv = upgrade.plan(ob, nb, old, new)
            self.assertEqual(argv[:3], [str(nb.resolve() / "pg_upgrade"), "--check", "--copy"])
            (old / "postmaster.pid").touch()
            self.assertRaises(ValueError, upgrade.plan, ob, nb, old, new)

    @patch.object(upgrade.subprocess, "run")
    def test_binary_versions(self, run):
        def banner(name, version):
            return subprocess.CompletedProcess([], 0, f"{name} (PostgreSQL) {version}.3 (lab)\n")
        valid = [banner("postgres", 17), banner("postgres", 18), banner("pg_upgrade", 18)]
        run.side_effect = valid
        upgrade.check_versions(ROOT, ROOT)
        for index, tool in enumerate(("postgres", "postgres", "pg_upgrade")):
            changed = valid.copy()
            changed[index] = banner(tool, 16)
            run.side_effect = changed
            self.assertRaises(ValueError, upgrade.check_versions, ROOT, ROOT)

    def test_drift(self):
        base = source("labs/acceptance", "083*baseline.csv")
        lines = [",".join(drift_083.OBS)]
        for row in csv.DictReader(io.StringIO(base)):
            value = {"work_mem": "4096,kB", "shared_buffers": "16384,8kB",
                     "statement_timeout": "2000,ms"}[row["name"]]
            lines.append(",".join([*(row[k] for k in drift_083.KEY), value, "configuration file", "f"]))
        def issues(data):
            return sorted(reason for _, reason in drift_083.compare(io.StringIO(base), io.StringIO(data)))
        normal = "\n".join(lines)
        self.assertEqual(issues(normal), [])
        self.assertEqual(issues(normal.replace("4096,kB,configuration file", "7168,kB,session")),
                         ["SOURCE", "VALUE"])
        self.assertEqual(issues("\n".join(lines[:-1])), ["MISSING"])
        self.assertEqual(issues(normal[:-1] + "t"), ["PENDING_RESTART"])

    def test_runner_order(self):
        sql = source("labs/sql", "084-maintenance-run.sql")
        positions = [sql.index(term) for term in ("job_backend_start", "pg_try_advisory_lock",
                     "has_table_privilege", "AS v_before", "VACUUM (ANALYZE)", "CH084_VERIFIED")]
        self.assertEqual(positions, sorted(positions))

    def test_change_fixture(self):
        lab = source("labs", "085*.md")
        self.assertIn("generate_series(1,1000) AS g ORDER BY g", lab)
        states = ["new" if i % 2 == 0 else "done" for i in range(1, 1001)]
        self.assertEqual((states[0], states.count("new")), ("done", 500))

    def test_retention(self):
        survivors = [i for i in range(1, 20001) if i % 10]
        self.assertEqual((len(survivors), sum(i % 4 == 0 for i in survivors)), (18000, 4000))
        rows = list(csv.DictReader(io.StringIO(source("labs/retention", "088*.csv"))))
        self.assertEqual([r["partition_name"] for r in rows if r["newest_event_date"] <
                          r["cutoff_exclusive"]], ["jan"])
        self.assertTrue(all(r["status"] == "NOT APPROVED" for r in rows))

    def test_regional_clock(self):
        matrix = csv.DictReader(io.StringIO(source("labs/dr", "090*.csv")))
        for row in matrix:
            self.assertTrue(row["rto_expectation"].startswith("Disruption"))
        times = [datetime.strptime(t, "%H:%M:%S") for t in
                 re.findall(r"^\| (\d\d:\d\d:\d\d) \|", source("labs", "090*.md"), re.M)]
        self.assertEqual([(times[b]-times[a]).total_seconds() for a,b in
                          [(0,2), (5,6), (2,7)]], [20, 30, 510])

    def test_scorecards(self):
        for n in range(81, 91):
            rows = list(csv.DictReader(io.StringIO(source("labs/acceptance", f"{n:03}*scorecard.csv"))))
            self.assertTrue(rows)
            self.assertEqual(len(rows), len({r["gate_id"] for r in rows}))
            for row in rows:
                self.assertNotIn(None, row)
                self.assertNotIn(None, row.values())
                self.assertIn(row.get("result", row.get("status")), {"PENDING", "NOT VERIFIED"})

    def test_bash(self):
        for n in range(81, 91):
            for folder in ("labs", "chapters"):
                for _, block in re.findall(r"(?m)^(~~~|\x60{3})bash\n(.*?)^\1$",
                                           source(folder, f"{n:03}*.md"), re.S):
                    subprocess.run(["bash", "-n"], input=block, text=True, check=True)
