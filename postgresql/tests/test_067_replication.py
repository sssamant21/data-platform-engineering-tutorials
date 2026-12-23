"""Static contracts only. No connection to a database."""
from pathlib import Path
import subprocess
import re
import unittest

labs = Path(__file__).resolve().parents[1] / "labs"
writer, reader = [(labs / "sql" / f"067-{name}.sql").read_text()
                  for name in ("marker", "verify")]


class ReplicationChecks(unittest.TestCase):
    def test_shell(self):
        blocks = re.findall(r"(?:~~~|\x60{3})bash\n(.*?)\n(?:~~~|\x60{3})",
                            next(labs.glob("067*.md")).read_text(), re.S)
        self.assertEqual(len(blocks), 3)
        for block in blocks:
            subprocess.run(["bash", "-n"], input=block, text=True, check=True)

    def test_identity(self):
        for sql in (writer, reader):
            for token in ("system_identifier =", "inet_server_addr() =",
                          "server_version_num", "ON_ERROR_STOP on", "RAISE EXCEPTION"):
                self.assertIn(token, sql)
        self.assertIn("NOT pg_is_in_recovery()", writer)
        self.assertIn("AND pg_is_in_recovery()", reader)

    def test_order(self):
        steps = ["\\if :ready", "gen_random_uuid()", "COMMIT;", "pg_current_wal_flush_lsn()"]
        positions = [writer.index(step) for step in steps]
        self.assertEqual(positions, sorted(positions))

    def test_replay(self):
        for phase in ("receive", "replay"):
            self.assertIn(f"pg_last_wal_{phase}_lsn() >= :'target'::pg_lsn", reader)
        self.assertLess(reader.index("\\if :ready"), reader.index("id = :'marker'::uuid"))

    def test_direct_stream(self):
        self.assertIn("application_name = 'standby067'", writer)
        for token in ("received_tli", "sender_host =", "status = 'streaming'"):
            self.assertIn(token, reader)

    def test_no_promotion_or_reader_dml(self):
        self.assertNotRegex(reader, r"(?i)\b(insert|update|delete|truncate|drop)\b")
        self.assertNotIn("pg_promote", reader + writer)
