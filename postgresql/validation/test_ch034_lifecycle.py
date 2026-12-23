"""Synthetic evidence and fixture checks for the index lifecycle exercise."""
import json
from pathlib import Path
import re
import runpy
import unittest

M = runpy.run_path(str(Path(__file__).resolve().parents[1]/"scripts/034-index-lifecycle.py"))
SQL = [(M["SQL"]/("034-"+k+".sql")).read_text() for k in ("setup","investigate","cleanup")]


def sample(stage):
    i = M["STAGES"].index(stage)
    indexes = []
    for oid,(name,keys) in enumerate(M["KEYS"].items(),100):
        pk = name == M["PK"]
        if name == M["STATUS"]:
            if stage=="absent":
                continue
            if stage=="restored":
                oid=300
        indexes.append(dict(oid=oid,name=name,keys=keys,definition=name,bytes=8192,
            valid=True,ready=True,live=True,ordinary=True,is_pk=pk,is_unique=pk,constrained=pk,
            replica_identity=False,clustered=False,idx_scan=i,idx_tup_read=i*10,idx_tup_fetch=i*5))
    return dict(at=100+i,start=20,db=11,table_oid=99,tag="test",reset=None,track="on",
                updates=10*i,hot=5*i,deletes=i,dead_est=0,live_est=1,heap=50000,total=100000,
                indexes=indexes,truth=M["truth"](stage))


def evidence():
    out=["1"]
    for stage in M["STAGES"]:
        for suffix,n in (("_ordered",20),("_status",M["truth"](stage)[1])):
            out.extend([stage+suffix,json.dumps([{"Execution Time":1,"Plan":{"Node Type":"Seq Scan",
                "Actual Rows":n,"Actual Loops":1,"Shared Hit Blocks":10}}])])
        out.extend([stage,json.dumps(sample(stage))])
    return "\n".join(out+["cleanup","t"])


class Lifecycle(unittest.TestCase):
    def test_fixture(self):
        data={i:[(i-1)%2000+1,"open" if (i-1)//2000%5==0 else "closed",96] for i in range(1,100001)}
        for stage in M["STAGES"]:
            if stage=="payload":
                for i in range(30001,40001):
                    data[i][2]+=1
            if stage=="churn":
                for i in range(1,20001):
                    data[i][1]="reopened"
                for i in range(20001,30001):
                    del data[i]
            rows=data.values()
            self.assertEqual([len(rows),sum(r[1]=="open" for r in rows),sum(r[1]=="reopened" for r in rows),
                              sum(r[0]==42 for r in rows),sum(r[2]==97 for r in rows)],M["truth"](stage))

    def test_complete(self):
        result=M["verify"](evidence(),"test")
        self.assertEqual(len(result),6)
        self.assertIsNone(result["restored"]["deltas"]["observed_index_deltas"][M["STATUS"]])

    def test_missing_and_false(self):
        for a,b in [("cleanup\nt","cleanup\nf"),("baseline_ordered\n",""),('"Actual Rows": 20,','"Actual Rows": 19,')]:
            with self.assertRaises(ValueError):
                M["verify"](evidence().replace(a,b),"test")

    def test_identity(self):
        for k,v in [("tag","other"),("start",25),("db",12),("track","off"),("table_oid",55)]:
            s=sample("payload")
            s[k]=v
            with self.assertRaises(ValueError):
                M["validate"](s,"payload","test",sample("baseline"))

    def test_candidate(self):
        for k,v in [("oid",103),("definition","other"),("keys","1"),("valid",False),("ready",False),
                    ("constrained",True),("replica_identity",True),("clustered",True),("is_unique",True)]:
            s=sample("restored")
            s["indexes"][-1][k]=v
            with self.subTest(key=k),self.assertRaises(ValueError):
                M["validate"](s,"restored","test",sample("baseline"))

    def test_counter_regression(self):
        a,b=sample("payload"),sample("churn")
        b["indexes"][0]["idx_scan"]=0
        b["updates"]=0
        d=M["deltas"](a,b)
        self.assertIsNone(d["observed_index_deltas"][M["PK"]])
        self.assertIsNone(d["hot_fraction"])

    def test_reset_clock(self):
        for key,val in [("at",99),("reset","2026-01-01")]:
            b=sample("payload")
            b[key]=val
            self.assertIn("unavailable",M["deltas"](sample("baseline"),b))

    def test_hot(self):
        a,b=sample("baseline"),sample("payload")
        self.assertEqual(M["deltas"](a,b)["hot_fraction"],0.5)
        b["hot"]=b["updates"]=0
        self.assertIsNone(M["deltas"](a,b)["hot_fraction"])

    def test_plan_pairs(self):
        self.assertEqual(re.findall(r"\\echo (\w+)","\n".join(SQL)),M["ORDER"])
        queries=re.findall(r"^EXPLAIN .*",SQL[1],re.M)
        self.assertEqual(len(queries),12)
        self.assertEqual(len(set(queries)),2)
        self.assertEqual(queries,queries[:2]*6)

    def test_scoped_maintenance(self):
        self.assertNotRegex("".join(SQL),r"CASCADE|pg_stat_reset|ALTER SYSTEM")
        self.assertNotIn("DROP",SQL[0])
        self.assertNotIn("BEGIN;",SQL[1])
        self.assertLess(SQL[1].index("oid=:original"),SQL[1].index("DROP INDEX CONCURRENTLY"))
        self.assertIn("oid<>:original",SQL[2])
        self.assertLess(SQL[2].index("NOWAIT"),SQL[2].index("DROP TABLE"))


if __name__=="__main__":
    unittest.main()
