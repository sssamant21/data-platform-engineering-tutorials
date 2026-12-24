"""Regression: PostgreSQL 18 psql -c SQL errors return 1, not script-mode 3."""
from pathlib import Path
import runpy
import subprocess
import unittest
from unittest.mock import patch

P = runpy.run_path(str(Path(__file__).resolve().parents[1]/"scripts"/"021-lab-operation-probe.py"))
G = P["one_sample"].__globals__
ROOT = Path("/tmp/postgresql-dbre-lab.Test123")
TOKEN = "c021-"+"a"*24
ERR = "ERROR:  55P03: canceling statement due to lock timeout\n"


class PsqlExitTest(unittest.TestCase):
    def test_exact_single_command_failure(self):
        with patch.object(G["subprocess"],"run",return_value=subprocess.CompletedProcess([],1,"1\n",ERR)):
            self.assertEqual(P["one_sample"](ROOT,"1234",TOKEN,"fast","lock-timeout")[3],0)

    def test_wrong_code_missing_guard_or_reason_refused(self):
        for code,stdout,stderr in [(3,"1\n",ERR),(1,"",ERR),(1,"1\n","ERROR:  57014: canceling statement due to statement timeout\n")]:
            with self.subTest(code=code,stdout=stdout):
                with patch.object(G["subprocess"],"run",return_value=subprocess.CompletedProcess([],code,stdout,stderr)):
                    with self.assertRaises(ValueError):
                        P["one_sample"](ROOT,"1234",TOKEN,"fast","lock-timeout")


if __name__ == "__main__":
    unittest.main()
