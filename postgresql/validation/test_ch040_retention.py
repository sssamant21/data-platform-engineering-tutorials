"""Synthetic routing, plan and transaction checks without PostgreSQL."""
from collections import Counter
from datetime import datetime,timedelta,timezone
import json
import hashlib
from pathlib import Path
import re
import runpy
import unittest

M=runpy.run_path(str(Path(__file__).resolve().parents[1]/"scripts/040-retention-lab.py"))
JAN,FEB,MAR,APR=M["COUNTS"]
SQL=[(M["SQL"]/f"040-{k}.sql").read_text() for k in ("setup","investigate","cleanup")]


def fixture(detached=False):
    counts=dict(M["COUNTS"])
    if detached:
        del counts[JAN]
    leaves={}
    indexes=[]
    for j,name in enumerate(["events",JAN,FEB,MAR,APR]):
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
                january=4465,verified_rows=12002)


def plan(names):
    return json.dumps([{"Planning Time":0.2,"Execution Time":1.0,"Plan":{
        "Node Type":"Append","Actual Loops":1,"Actual Rows":sum(M["COUNTS"][n] for n in names),
        "Shared Hit Blocks":50,"Plans":[{"Node Type":"Seq Scan","Relation Name":n,
        "Actual Rows":M["COUNTS"][n],"Actual Loops":1} for n in names]}}],indent=2)


def raw():
    return "\n".join(["1","initial",json.dumps(fixture()),"february",plan([FEB]),
         "all_months",plan([JAN,FEB,MAR,APR]),"detached",json.dumps(fixture(True)),
         "restored",json.dumps(fixture()),"january_after",plan([JAN]),"cleanup","t"])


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
        dates=[start+timedelta(minutes=10*n) for n in range(12000)]
        dates.extend([start+timedelta(days=91),start+timedelta(days=14)])
        self.assertEqual(Counter(d.strftime("events_%Y_%m") for d in dates),M["COUNTS"])
        self.assertEqual(dates[4464].day,1)
        self.assertEqual(dates[8496].day,1)
        self.assertEqual(dates[11999].isoformat(),"2026-03-25T07:50:00+00:00")

    def test_verified(self):
        self.assertEqual(M["verify"](raw())["detached"]["parent_count"],7537)

    def test_missing(self):
        for name in M["ORDER"]:
            with self.assertRaises(ValueError):
                M["verify"](raw().replace("\n"+name+"\n","\n"))

    def test_cleanup(self):
        for a,b in [("cleanup\nt","cleanup\nf"),("january_after\n","wrong\n")]:
            with self.assertRaises(ValueError):
                M["verify"](raw().replace(a,b))

    def test_bound(self):
        for k,v in [("bound","wrong"),("oid",999),("partition",False)]:
            row=fixture()
            row["leaves"][FEB][k]=v
            with self.assertRaises(ValueError):
                M["sample"](row,False,fixture())

    def test_detached_rows(self):
        for k,v in [("parent_count",9000),("january",0),("verified_rows",8999)]:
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
        self.assertEqual(SQL[1].count(r"\ir 040-sample.sql"),3)
        self.assertLess(SQL[1].index("DETACH PARTITION"),SQL[1].index("january.csv"))
        self.assertLess(SQL[1].index("january.csv"),SQL[1].index("ATTACH PARTITION"))

    @staticmethod
    def archive():
        start=datetime(2026,1,1)
        lines=["event_id,event_time,tenant_id,payload"]
        for i in range(1,4465):
            stamp=start+timedelta(minutes=(i-1)*10)
            digest=hashlib.md5(str(i).encode(),usedforsecurity=False).hexdigest()
            lines.append(f"{i},{stamp}+00,{i%100},{digest}")
        lines.append("12002,2026-01-15 00:00:00+00,1,late-arrival")
        return ("\n".join(lines)+"\n").encode()

    def test_roundtrip(self):
        a=self.archive()
        result=M["restore_evidence"]('1\n["postgres",4465,0]\nt',a,a)
        self.assertEqual(result["rows"],4465)
        self.assertEqual(result["sha256"],hashlib.sha256(a).hexdigest())

    def test_corruption(self):
        a=self.archive()
        for bad in [a.replace(b"late-arrival",b"late-arrivaL"),a+b"extra\n",a[:-15],
                    a.replace(b"tenant_id",b"tenant"),a.replace(b"00:10:00",b"00:11:00",1)]:
            with self.assertRaises(ValueError):
                M["archive_manifest"](bad)

    def test_failed_restore(self):
        a=self.archive()
        for record in [["ops_lab",4465,0],["postgres",4465,2],["postgres",4464,0]]:
            with self.assertRaises(ValueError):
                M["restore_evidence"]("1\n"+json.dumps(record)+"\nt",a,a)
        with self.assertRaises(ValueError):
            M["restore_evidence"]('1\n["postgres",4465,0]\nt',a,a[:-1])

    def test_restore_scope(self):
        s=(M["SQL"]/"040-restore.sql").read_text()
        self.assertIn("CREATE TEMP TABLE",s)
        self.assertIn("HEADER MATCH",s)
        self.assertEqual(s.count("EXCEPT ALL"),2)
        self.assertNotRegex(s,r"COMMIT;|DROP |ch040.events")
        self.assertIn("ROLLBACK;",s)


if __name__=="__main__":
    unittest.main()
