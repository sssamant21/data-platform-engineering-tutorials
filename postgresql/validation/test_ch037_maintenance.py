"""Offline exercise checks. No PostgreSQL connection."""
import json
from pathlib import Path
import re
import runpy
import unittest

M=runpy.run_path(str(Path(__file__).resolve().parents[1]/"scripts/037-maintenance.py"))
TAG="ch037-"+"a"*24
SQL={k:(M["SQL"]/f"037-{k}.sql").read_text() for k in ("setup","investigate","catalog","cleanup")}


def identity():
    return dict(tag=TAG,table_tag=TAG,owner="lab_admin",table_owner="lab_admin",db=12,
                schema=50,table=51,relations=3,triggers=0,inherits=0,
                columns=[[n,t,True,False] for n,t in M["COLUMNS"]],
                indexes={"orders_pkey":[52,True,True,True,True,True,"1","USING btree (id)"],
                         "orders_customer_time_idx":[53,True,True,True,False,False,"2 4",
                                                     "USING btree (customer_id, created_at DESC)"]})


def evidence():
    lines=["1"]
    for stage in M["STAGES"]:
        truth=[100000,50,0,20000] if stage=="baseline" else [90000,45,20000,14000]
        sample=dict(identity=identity(),truth=truth,heap=50000,indexes=20000,total=75000,
                    live=0,dead=0,hot=0,updates=0,mods=0,slots=1,slots_with_xmin=0,
                    table_xid=10,db_xid=45,table_mxid=2,db_mxid=9)
        lines.extend([stage,json.dumps(sample)])
        for suffix,n in [("_recent",10),("_status",truth[2])]:
            lines.extend([stage+suffix,json.dumps([{"Execution Time":1,"Plan":{"Node Type":"Seq Scan",
                 "Plan Rows":1,"Actual Rows":n,"Actual Loops":1,"Shared Hit Blocks":5}}],indent=2)])
    return "\n".join(lines)


class TestMaintenance(unittest.TestCase):
    def test_independent_counts(self):
        rows={i:(i%2000,"open" if ((i-1)//2000)%5==0 else "closed") for i in range(1,100001)}
        def counts():
            return [len(rows),sum(c==42 for c,s in rows.values()),
                    sum(s=="updated" for c,s in rows.values()),sum(s=="open" for c,s in rows.values())]
        self.assertEqual(counts(),[100000,50,0,20000])
        for i in range(1,20001):
            rows[i]=(i%2000,"updated")
        for i in range(20001,30001):
            del rows[i]
        self.assertEqual(counts(),[90000,45,20000,14000])

    def test_complete(self):
        self.assertEqual(list(M["verify"](evidence(),TAG)),list(M["STAGES"]))

    def test_identity(self):
        for key,value in [("table_tag","changed"),("owner","other"),("relations",4),("triggers",1),
                          ("inherits",1),("columns",[])]:
            data=identity()
            data[key]=value
            with self.assertRaises(ValueError):
                M["validate_identity"](data,TAG)

    def test_index(self):
        for index,value in [(0,52),(1,False),(2,False),(3,False),(4,True),(6,"4 2")]:
            data=identity()
            data["indexes"]["orders_customer_time_idx"][index]=value
            with self.assertRaises(ValueError):
                M["validate_identity"](data,TAG)

    def test_drift(self):
        with self.assertRaises(ValueError):
            M["verify"](evidence().replace('"table": 51','"table": 77',1),TAG)

    def test_missing(self):
        for marker in M["ORDER"]:
            with self.assertRaises(ValueError):
                M["verify"](evidence().replace("\n"+marker+"\n","\n"),TAG)

    def test_bad_measurements(self):
        for a,b in [('"Actual Rows": 10','"Actual Rows": 9'),('"total": 75000','"total": 5'),
                    ('"slots": 1','"slots": -1'),('90000, 45','90000, 50')]:
            with self.assertRaises(ValueError):
                M["verify"](evidence().replace(a,b),TAG)

    def test_comparable_plans(self):
        sql=SQL["investigate"]
        self.assertEqual(re.findall(r"\\echo (\w+)",sql),M["ORDER"])
        queries=re.findall(r"EXPLAIN .*?\n(SELECT .*?;)",sql)
        self.assertEqual(len(queries),8)
        self.assertEqual(queries,queries[:2]*4)
        self.assertLess(sql.index("ANALYZE ch037.orders;"),sql.index(r"\echo analyzed"))
        self.assertLess(sql.index(r"\echo analyzed_status"),sql.index("VACUUM ("))

    def test_ddl_scope(self):
        self.assertNotRegex("".join(SQL.values()),r"CASCADE|IF NOT EXISTS|REINDEX|VACUUM FULL|CLUSTER |ALTER SYSTEM")
        self.assertNotIn("DROP",SQL["setup"]+SQL["investigate"])
        self.assertIn("COMMIT;",SQL["investigate"].split("VACUUM (")[0])

    def test_cleanup_order(self):
        sql=SQL["cleanup"]
        checks=["NOWAIT","identity_ok","data_ok","DROP TABLE ch037.orders RESTRICT",
                "DROP SCHEMA ch037 RESTRICT","COMMIT;","to_regnamespace"]
        self.assertEqual(sorted(checks,key=sql.index),checks)


if __name__=="__main__":
    unittest.main()
