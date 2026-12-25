"""Exercise only the synthetic loopback diagnostics, without a server."""
from pathlib import Path
import runpy
from subprocess import CompletedProcess
import unittest

class ConnectionDiagnostic(unittest.TestCase):
    classify = staticmethod(runpy.run_path(str(Path(__file__).resolve().parents[1] /
                            'scripts/012-hba-lab.py'))['classify'])
    prefix = 'psql: error: connection to server at "127.0.0.1", port 55432 failed: '
    wrong = 'FATAL:  password authentication failed for user "lab_app"'
    path = Path('/lab/evidence-012/wrong.pgpass')
    detail = f'\npassword retrieved from file "{path}"'

    def result(self, text, path=path):
        return self.classify(CompletedProcess([], 2, '', self.prefix + text), path)

    def test_wrong_with_or_without_source(self):
        for detail in ('', self.detail):
            self.assertEqual(self.result(self.wrong + detail), 'wrong')

    def test_wrong_source_or_unrequested_detail(self):
        for path in (None, Path('/different')):
            self.assertEqual(self.result(self.wrong + self.detail, path), 'unexpected')

    def test_mixed_errors_refused(self):
        for text in (self.wrong + self.detail + '\nextra', 'other: ' + self.wrong,
                     'fe_sendauth: no password supplied' + self.detail):
            self.assertEqual(self.result(text), 'unexpected')
