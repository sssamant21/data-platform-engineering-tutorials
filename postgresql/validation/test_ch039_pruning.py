"""Offline arithmetic, query pairing and synthetic EXPLAIN verification."""
from collections import Counter
from datetime import datetime,timedelta,timezone
import json
from pathlib import Path
import re
import runpy
import unittest

M=runpy.run_path(str(Path(__file__).resolve().parents[1]/"scripts/039-pruning-lab.py"))
JAN,FEB,MAR=M["ROUTING"]
SQL=[(M["SQL"]/f"039-{p}.sql").read_text() for p in ("setup","investigate","cleanup")]


def inventory():
    return {name:dict(index=name+"_idx",valid=True,ready=True,live=True,keys="3 2",options="0 3",
             bytes=8192,definition="USING btree (tenant_id, event_time DESC)",
             bound=f"FROM ('2026-{n:02d}-01 00:00:00+00') TO ('2026-{n+1:02d}-01 00:00:00+00')")
            for n,name in enumerate((JAN,FEB,MAR),1)}


def plan(label):
    leaves=[JAN,FEB,MAR] if label=="tenant" else [JAN if label=="generic_january" else FEB]
    return [{"Planning Time":0.4,"Execution Time":2,"Plan":{"Node Type":"Append",
        "Actual Rows":M["ROWS"][label],"Actual Loops":1,"Shared Hit Blocks":4,"Shared Read Blocks":0,
        "Plans":[{"Node Type":"Seq Scan","Relation Name":name,"Actual Loops":1,
                  "Actual Rows":M["ROUTING"][name][1] if label=="tenant" else M["ROWS"][label]}
                 for name in leaves]}}]


def evidence():
    data={"routing":M["ROUTING"],"inventory":inventory(),**M["COUNTS"]}
    data.update({key:plan(key) for key in M["ROWS"]})
    return "1\n"+"".join(k+"\n"+json.dumps(data[k],indent=2)+"\n" for k in M["ORDER"][:-1])+"cleanup\nt"


class Pruning(unittest.TestCase):
    def test_wrong_leaf_counts_with_correct_total(self):
        data = plan("tenant")
        leaves = data[0]["Plan"]["Plans"]
        leaves[0]["Actual Rows"] -= 1
        leaves[1]["Actual Rows"] += 1
        with self.assertRaises(ValueError):
            M["plan"]("tenant", json.dumps(data))

    def test_counts(self):
        start=datetime(2026,1,1,tzinfo=timezone.utc)
        counts=Counter()
        tenants=Counter()
        for n in range(120000):
            month=(start+timedelta(minutes=n)).month
            counts[month]+=1
            if (n+1)%100==42:
                tenants[month]+=1
        self.assertEqual([[counts[m],tenants[m]] for m in (1,2,3)],list(M["ROUTING"].values()))
        self.assertEqual(sum(tenants.values()),1200)

    def test_complete(self):
        result=M["verify"](evidence())
        self.assertEqual(result["generic_january"]["executed"],[JAN])

    def test_missing(self):
        for key in M["ORDER"]:
            with self.assertRaises(ValueError):
                M["verify"](evidence().replace("\n"+key+"\n","\n"))

    def test_rollback_and_modes(self):
        for a,b in [("cleanup\nt","cleanup\nf"),("generic_counts\n[\n  1,","generic_counts\n[\n  2,")]:
            with self.assertRaises(ValueError):
                M["verify"](evidence().replace(a,b))

    def test_leaf_drift(self):
        for k,v in [("valid",False),("keys","2 3"),("options","0 0"),("bound","wrong"),("bytes",0)]:
            data=inventory()
            data[FEB][k]=v
            with self.assertRaises(ValueError):
                M["inventory"](data)

    def test_wrong_scan(self):
        data=plan("generic")
        data[0]["Plan"]["Plans"][0]["Relation Name"]=MAR
        with self.assertRaises(ValueError):
            M["plan"]("generic",json.dumps(data))

    def test_zero_loops(self):
        data=plan("generic")
        data[0]["Plan"]["Subplans Removed"]=1
        data[0]["Plan"]["Plans"].append({"Node Type":"Seq Scan","Relation Name":MAR,
                                        "Actual Loops":0,"Actual Rows":0})
        result=M["plan"]("generic",json.dumps(data))
        self.assertEqual(result["executed"],[FEB])
        self.assertEqual(result["paths"][0]["subplans_removed"],1)

    def test_invalid_evidence(self):
        for key,value in [("Subplans Removed",-1),("Actual Rows",1),("Actual Loops",2)]:
            data=plan("february")
            data[0]["Plan"][key]=value
            with self.assertRaises(ValueError):
                M["plan"]("february",json.dumps(data))

    def test_matching_queries(self):
        queries=re.findall(r"EXPLAIN .*\n(.+)",SQL[1])
        self.assertEqual(len(queries),9)
        self.assertEqual(len(set(queries[:3])),1)
        self.assertEqual(queries[6],queries[7])
        self.assertNotEqual(queries[7],queries[8])
        self.assertEqual(SQL[1].count("PREPARE monthly"),1)
        self.assertEqual(re.findall(r"\\echo (\w+)","\n".join(SQL)),M["ORDER"])

    def test_scope(self):
        self.assertNotRegex("".join(SQL),r"CASCADE|ALTER SYSTEM|COMMIT;|DROP SCHEMA")
        self.assertIn("BEGIN;",SQL[0])
        self.assertIn("ROLLBACK;",SQL[2])
        self.assertLess(SQL[1].index("ANALYZE ch039"),SQL[1].index("CREATE INDEX"))
        self.assertNotIn("events_tenant_time_idx",SQL[0])


if __name__=="__main__":
    unittest.main()
