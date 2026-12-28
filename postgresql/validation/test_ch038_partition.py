"""Synthetic routing, plan and transaction checks without PostgreSQL."""
from collections import Counter
from datetime import datetime,timedelta,timezone
import json
from pathlib import Path
import re
import runpy
import unittest

M=runpy.run_path(str(Path(__file__).resolve().parents[1]/"scripts/038-partition-lab.py"))
JAN,FEB,MAR=M["COUNTS"]
SQL=[(M["SQL"]/f"038-{k}.sql").read_text() for k in ("setup","investigate","cleanup")]


def fixture(detached=False):
    counts=dict(M["COUNTS"])
    if detached:
        del counts[FEB]
    leaves={}
    indexes=[]
    for j,name in enumerate(["events",JAN,FEB,MAR]):
        if j:
            bound=f"FROM ('2026-{j:02d}-01 00:00:00+00') TO ('2026-{j+1:02d}-01 00:00:00+00')"
            leaves[name]=dict(oid=100+j,heap=8192,partition=name in counts,
                              bound=bound if name in counts else None)
        for pk in (True,False):
            indexes.append(dict(oid=200+2*j+pk,primary=pk,unique=pk,table_name=name,
                parent=200+pk if name in counts else None,keys="1 2" if pk else "3 2",
                definition="index",valid=True,ready=True,live=True))
    return dict(parent_oid=100,key="RANGE (event_time)",leaves=leaves,indexes=indexes,
                attached=sorted(counts),routing=counts,parent_count=sum(counts.values()),
                february=4032,verified_rows=9000)


def plan(names):
    return json.dumps([{"Planning Time":0.2,"Execution Time":1.0,"Plan":{
        "Node Type":"Append","Actual Loops":1,"Actual Rows":sum(M["COUNTS"][n] for n in names),
        "Shared Hit Blocks":50,"Plans":[{"Node Type":"Seq Scan","Relation Name":n,
        "Actual Rows":M["COUNTS"][n],"Actual Loops":1} for n in names]}}],indent=2)


def raw():
    return "\n".join(["1","initial",json.dumps(fixture()),"february",plan([FEB]),
         "all_months",plan([JAN,FEB,MAR]),"detached",json.dumps(fixture(True)),
         "gap_rejected","0","restored",json.dumps(fixture()),"cleanup","t"])


class Partition(unittest.TestCase):
    def test_wrong_leaf_counts_with_correct_total(self):
        data = json.loads(plan(list(M["COUNTS"])))
        leaves = data[0]["Plan"]["Plans"]
        leaves[0]["Actual Rows"] -= 1
        leaves[1]["Actual Rows"] += 1
        with self.assertRaises(ValueError):
            M["plan"](json.dumps(data), M["COUNTS"])

    def test_routing(self):
        start=datetime(2026,1,1,tzinfo=timezone.utc)
        dates=[start+timedelta(minutes=10*n) for n in range(9000)]
        self.assertEqual(Counter(d.strftime("events_%Y_%m") for d in dates),M["COUNTS"])
        self.assertEqual(dates[4464].day,1)
        self.assertEqual(dates[8496].day,1)
        self.assertEqual(dates[-1].isoformat(),"2026-03-04T11:50:00+00:00")

    def test_verified(self):
        self.assertEqual(M["verify"](raw())["detached"]["parent_count"],4968)

    def test_missing(self):
        for name in M["ORDER"]:
            with self.assertRaises(ValueError):
                M["verify"](raw().replace("\n"+name+"\n","\n"))

    def test_cleanup_gap(self):
        for a,b in [("cleanup\nt","cleanup\nf"),("gap_rejected\n0","gap_rejected\n1")]:
            with self.assertRaises(ValueError):
                M["verify"](raw().replace(a,b))

    def test_bound(self):
        for k,v in [("bound","wrong"),("oid",999),("partition",False)]:
            row=fixture()
            row["leaves"][FEB][k]=v
            with self.assertRaises(ValueError):
                M["sample"](row,False,fixture())

    def test_detached_rows(self):
        for k,v in [("parent_count",9000),("february",0),("verified_rows",8999)]:
            row=fixture(True)
            row[k]=v
            with self.assertRaises(ValueError):
                M["sample"](row,True,fixture())

    def test_index_drift(self):
        for k,v in [("parent",None),("live",False),("valid",False),("keys","3 1")]:
            row=fixture()
            row["indexes"][-1][k]=v
            with self.assertRaises(ValueError):
                M["sample"](row,False,fixture())

    def test_unexpected_scan(self):
        p=json.loads(plan([FEB]))
        p[0]["Plan"]["Plans"].append({"Node Type":"Seq Scan","Relation Name":JAN,
                                      "Actual Loops":1,"Actual Rows":0})
        with self.assertRaises(ValueError):
            M["plan"](json.dumps(p),{FEB:4032})
        p[0]["Plan"]["Plans"][-1]["Actual Loops"]=0
        M["plan"](json.dumps(p),{FEB:4032})

    def test_wrong_cardinality(self):
        with self.assertRaises(ValueError):
            M["plan"](plan([FEB]),{FEB:1})

    def test_sql_scope(self):
        self.assertNotRegex("".join(SQL),r"CASCADE|COMMIT;|DROP SCHEMA|CONCURRENTLY|IF NOT EXISTS")
        self.assertIn("BEGIN;",SQL[0])
        self.assertIn("ROLLBACK;",SQL[2])
        self.assertEqual(re.findall(r"\\echo (\w+)","\n".join(SQL)),M["ORDER"])
        self.assertEqual(SQL[1].count(r"\ir 038-sample.sql"),3)
        self.assertIn("EXCEPTION WHEN check_violation",SQL[1])


if __name__=="__main__":
    unittest.main()
