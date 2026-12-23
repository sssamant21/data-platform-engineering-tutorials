"""Offline arithmetic, synthetic evidence and SQL scope checks."""
import json
from pathlib import Path
import re
import runpy
import unittest

M=runpy.run_path(str(Path(__file__).resolve().parents[1]/"scripts/035-vacuum-lab.py"))
SQL=[(M["SQL"]/f"035-{name}.sql").read_text() for name in ("setup","investigate","cleanup")]


def raw(stage=None, **changes):
    lines=["1","settings",json.dumps(dict(track_counts="on",autovacuum="on",
                                         autovacuum_vacuum_max_threshold="100000000"))]
    for i,name in enumerate(M["STAGES"]):
        row=dict(tag="lab",guard=True,pid=41,db=21,table_oid=35,start=10,at=12+i,
                 options=list(M["BASE"] if i in (0,4) else M["TUNED"]),estimate=100000,
                 truth=[100000,33333,0,10000] if i<2 else [90000,23333,20000,0],
                 heap=10000,indexes=8192,live=0,dead=0,updates=0,hot=0,deletes=0,
                 manual_count=0,auto_count=0,autovacuum=None,reset=None,
                 db_xid=20,db_mxid=1,table_xid=10,table_mxid=1)
        if name==stage:
            row.update(changes)
        lines.extend([name,json.dumps(row)])
    return "\n".join(lines+["cleanup","t"])


class Vacuum(unittest.TestCase):
    def test_truth(self):
        data={i:"open" if i%3==0 else "closed" for i in range(1,100001)}
        self.assertEqual(list(data.values()).count("open"),33333)
        for i in range(1,20001):
            data[i]="updated"
        for i in range(20001,30001):
            del data[i]
        self.assertEqual([len(data),list(data.values()).count("open"),list(data.values()).count("updated")],
                         [90000,23333,20000])

    def test_cap(self):
        for cap,want in [(-1,3000),(100000000,3000),(2000,2000),(0,0)]:
            self.assertEqual(M["threshold"](100000,cap),want)

    def test_unknown_estimate(self):
        for value in (-1,float("nan"),None):
            with self.assertRaises(ValueError):
                M["threshold"](value,-1)

    def test_lag_and_no_shrink(self):
        self.assertEqual(M["verify"](raw(),"lab")["illustrative_tuned_threshold"],3000)

    def test_auto_and_reset(self):
        result=M["verify"](raw("restored",auto_count=1,reset="changed"),"lab")
        self.assertTrue(result["autovacuum_evidence_changed"] and result["reset_changed"])

    def test_identity(self):
        for key,val in [("guard",False),("table_oid",36),("pid",42),("start",11),("tag","other")]:
            with self.assertRaises(ValueError):
                M["verify"](raw("vacuumed",**{key:val}),"lab")

    def test_incomplete_rollback(self):
        with self.assertRaises(ValueError):
            M["verify"](raw("restored",options=list(M["TUNED"])),"lab")

    def test_missing_evidence(self):
        for value in [raw()[:-1],raw().replace("cleanup\nt","cleanup\nf"),raw("churn",truth=[0]),
                      raw("baseline",heap=0),raw("vacuumed",dead=-1)]:
            with self.assertRaises(ValueError):
                M["verify"](value,"lab")

    def test_standalone_vacuum(self):
        self.assertEqual(re.findall(r"\\echo (\w+)","\n".join(SQL)),list(M["ORDER"]))
        self.assertLess(SQL[1].index("COMMIT;"),SQL[1].index("VACUUM ("))
        self.assertIn("INDEX_CLEANUP AUTO, TRUNCATE FALSE",SQL[1])
        self.assertIn("ALTER TABLE ch035.events RESET",SQL[1])

    def test_restricted_drops(self):
        self.assertNotRegex("".join(SQL),r"CASCADE|ALTER SYSTEM|autovacuum_enabled|VACUUM FULL")
        self.assertNotIn("DROP",SQL[0])
        self.assertLess(SQL[2].index("NOWAIT"),SQL[2].index("cleanup_ok"))
        self.assertLess(SQL[2].index("cleanup_ok"),SQL[2].index("DROP TABLE"))
        self.assertIn("DROP SCHEMA ch035 RESTRICT",SQL[2])


if __name__=="__main__":
    unittest.main()
