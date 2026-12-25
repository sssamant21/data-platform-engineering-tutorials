import io
from pathlib import Path
import runpy
import unittest

check = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/060-reconcile.py"))["reconcile"]
HEADER = "run_id,request_id,payload"
ACK = "r,a,x,t1,ack"
ROW = "r,a,x"


def compare(log=ACK, db=ROW, attempts=1, requests=1):
    return check(io.StringIO(HEADER + ",attempt_id,outcome\n" + log),
                 io.StringIO(HEADER + "\n" + db), "r", attempts, requests)


class Reconcile(unittest.TestCase):
    def reject(self, *a, **kw):
        self.assertRaises(ValueError, compare, *a, **kw)

    def test_mix(self):
        r = compare(ACK+"\nr,b,y,t2,unknown\nr,c,z,t3,rejected",ROW+"\nr,b,y",3,3)
        self.assertEqual(r, dict(attempts=3,logical_requests=3,acknowledged=1,
                                 ambiguous_present=1,rejected_only=1,stored=2))

    def test_repeat(self):
        self.assertEqual(compare(ACK+"\nr,a,x,t2,ack", ROW, 2)["stored"], 1)

    def test_unknown_retry(self):
        self.assertEqual(compare("r,a,x,t2,unknown\n"+ACK, ROW, 2)["acknowledged"], 1)

    def test_lost_acknowledged(self): self.reject(db="")
    def test_wrong_payload(self): self.reject(db="r,a,y")
    def test_duplicate_row(self): self.reject(db=ROW+"\n"+ROW)
    def test_extra_row(self): self.reject(db=ROW+"\nr,b,y")
    def test_wrong_run(self): self.reject(db="s,a,x")
    def test_wrong_journal(self): self.reject(log="s,a,x,t1,ack")
    def test_duplicate_attempt(self): self.reject(ACK+"\n"+ACK, ROW, 2)
    def test_key_conflict(self): self.reject(ACK+"\nr,a,y,t2,ack", ROW, 2)
    def test_bad_status(self): self.reject("r,a,x,t1,timeout")
    def test_bad_fields(self): self.reject(db=ROW+",extra")
    def test_empty(self): self.reject("", "", 0, 0)
    def test_attempt_gap(self): self.reject(attempts=2)
    def test_request_gap(self): self.reject(ACK+"\nr,a,x,t2,ack", ROW, 2, 2)
    def test_no_positive(self): self.reject("r,a,x,t1,rejected","")
    def test_rejected_present(self): self.reject(ACK+"\nr,b,y,t2,rejected",ROW+"\nr,b,y",2,2)
    def test_unresolved(self): self.reject(ACK+"\nr,b,y,t2,unknown",ROW,2,2)
    def test_failed_retry(self):
        self.reject(ACK+"\nr,b,y,t2,unknown\nr,b,y,t3,rejected",ROW,3,2)


class SubmissionCheck(unittest.TestCase):
    def verify(self, sent):
        return check(io.StringIO(HEADER + ",attempt_id,outcome\n" + ACK + "\nr,a,x,t2,ack"),
                     io.StringIO(HEADER + "\n" + ROW), "r", 2, 1, io.StringIO(sent))

    def test_out_of_order(self):
        self.assertEqual(self.verify("r,a,x,t2\nr,a,x,t1")["stored"], 1)

    def test_replaced_id_same_count(self):
        self.assertRaises(ValueError, self.verify, "r,a,x,t1\nr,a,x,t3")

    def test_duplicate_submission(self):
        self.assertRaises(ValueError, self.verify, "r,a,x,t1\nr,a,x,t1")

    def test_missing_submission(self):
        self.assertRaises(ValueError, self.verify, "r,a,x,t1")

    def test_changed_key_or_payload(self):
        for row in ("r,b,x,t2", "r,a,y,t2"):
            self.assertRaises(ValueError, self.verify, "r,a,x,t1\n" + row)

    def test_malformed_or_wrong_run(self):
        for row in ("s,a,x,t2", "r,a,x,t2,ack", "r,a,,t2"):
            self.assertRaises(ValueError, self.verify, "r,a,x,t1\n" + row)
