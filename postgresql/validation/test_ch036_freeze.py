"""Offline arithmetic, synthetic evidence and SQL scope checks."""
import json
from pathlib import Path
import re
import runpy
import unittest

M=runpy.run_path(str(Path(__file__).resolve().parents[1]/"scripts/036-freeze-lab.py"))
SQL=[(M["SQL"]/f"036-{name}.sql").read_text() for name in ("setup","investigate","cleanup")]


def raw(stage=None, **changes):
    lines=["1","settings",json.dumps(dict(track_counts="on",autovacuum="on",
                                         autovacuum_vacuum_threshold="50",autovacuum_vacuum_scale_factor="0.2",
                                         autovacuum_max_workers="5",autovacuum_worker_slots="4",
                                         autovacuum_vacuum_max_threshold="100000000" ))]
    for i,name in enumerate(M["STAGES"]):
        row=dict(tag="lab",guard=True,pid=41,db=21,table_oid=35,start=10,at=12+i,
                 options=list(M["BASE"] if i in (0,4) else M["TUNED"]),estimate=100000,
                 truth=[100000,25000,0,5000] if i<2 else [95000,20000,15000,0],
                 heap=10000,indexes=8192,live=0,dead=0,updates=0,hot=0,deletes=0,
                 manual_count=0,auto_count=0,autovacuum=None,reset=None,
                 workers=1,prepared=0,slot_xmin=0,slot_catalog_xmin=0,feedback=0,db_xid=20,db_mxid=1,table_xid=10,table_mxid=1)
        if name==stage:
            row.update(changes)
        lines.extend([name,json.dumps(row)])
    return "\n".join(lines+["cleanup","t"])


class Freeze(unittest.TestCase):
    def test_truth(self):
        data={i:"open" if i%4==0 else "closed" for i in range(1,100001)}
        self.assertEqual(list(data.values()).count("open"),25000)
        for i in range(1,15001):
            data[i]="updated"
        for i in range(15001,20001):
            del data[i]
        self.assertEqual([len(data),list(data.values()).count("open"),list(data.values()).count("updated")],
                         [95000,20000,15000])

    def test_cap(self):
        for cap,want in [(-1,2100),(100000000,2100),(2000,2000),(0,0)]:
            self.assertEqual(M["threshold"](100000,cap),want)

    def test_unknown_estimate(self):
        for value in (-1,float("nan"),None):
            with self.assertRaises(ValueError):
                M["threshold"](value,-1)

    def test_lag_and_no_shrink(self):
        result=M["verify"](raw(),"lab")
        self.assertEqual(result["thresholds_at_baseline_estimate"],
                         {"server_without_overrides":20050,"original_table":10050,"tuned_table":2100})
        self.assertEqual(result["worker_ceiling"],4)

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
        self.assertIn("SET (autovacuum_vacuum_scale_factor=0.1)",SQL[1])
        self.assertIn("RESET (autovacuum_vacuum_threshold)",SQL[1])

    def test_inherited_threshold(self):
        result=M["verify"](raw().replace('"50"','"250"').replace('"0.2"','"0.05"'),"lab")
        self.assertEqual(result["thresholds_at_baseline_estimate"],
                         {"server_without_overrides":5250,"original_table":10250,"tuned_table":2100})

    def test_missing_override(self):
        with self.assertRaises(ValueError):
            M["verify"](raw("restored",options=["fillfactor=80"]),"lab")

    def test_read_only_triage(self):
        self.assertNotRegex("".join(SQL),r"pg_(cancel|terminate)_backend|pg_drop_replication_slot|VACUUM FREEZE")
        self.assertIn("pg_prepared_xacts",SQL[1])
        self.assertIn("pg_stat_replication",SQL[1])

    def test_restricted_drops(self):
        self.assertNotRegex("".join(SQL),r"CASCADE|ALTER SYSTEM|autovacuum_enabled|VACUUM FULL")
        self.assertNotIn("DROP",SQL[0])
        self.assertLess(SQL[2].index("NOWAIT"),SQL[2].index("cleanup_ok"))
        self.assertLess(SQL[2].index("cleanup_ok"),SQL[2].index("DROP TABLE"))
        self.assertIn("DROP SCHEMA ch036 RESTRICT",SQL[2])


if __name__=="__main__":
    unittest.main()
