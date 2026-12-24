"""Offline validation only; no live server, SQL execution or benchmark."""
import copy
import json
import math
from pathlib import Path
import runpy
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
M = runpy.run_path(str(SCRIPTS / "031-index-types-lab.py"))
TAG = "c031-" + "a"*24


def catalog(phase):
    def rel(oid,kind,method,options=None,index=None,columns=None):
        return dict(oid=oid,kind=kind,method=method,options=options,index=index,
                    columns=columns,owner="lab_admin",tag=TAG,persistence="p",
                    rls=False,force_rls=False,acl=None,triggers=0,rules=0,inheritance=0)
    rels = {"events":rel(100,"r","heap",columns=[
        [i,n,t,True,False,"","",None] for i,(n,t) in enumerate(M["COLUMNS"],1)])}
    for i,n in enumerate(sorted(M["EXPECTED"][phase]),101):
        method,_,key,op = M["DEFS"][n]
        pk = n=="events_pkey"
        rels[n] = rel(i,"i",method,["pages_per_range=16"] if n in M["BRIN"] else None,
            dict(table_oid=100,primary=pk,unique=pk,valid=True,ready=True,live=True,
                 keys=key,nkeys=1,natts=1,expressions=False,predicate=False,
                 classes=[[op,"pg_catalog"]]))
    return dict(oid=99,owner="lab_admin",tag=TAG,acl=None,extended_count=0,relations=rels)


def inventory(cat):
    result = {}
    for name,rel in cat["relations"].items():
        if name=="events":
            continue
        idx=rel["index"]
        result[name] = dict(oid=rel["oid"],method=rel["method"],options=rel["options"],
            classes=[idx["classes"][0][0]],main_bytes=8192,
            **{k:idx[k] for k in ("primary","unique","valid","ready","live")})
    return dict(indexes=result,correlation={"ordered_at":1,"scattered_at":0.01},
                heap_main_bytes=100000,all_index_bytes=9000*len(result))


def plan(shape="eq", index=None):
    node = {"Node Type":"Index Scan" if index else "Seq Scan","Actual Rows":M["ROWS"][shape],
            "Actual Loops":1,"Plan Rows":6,"Shared Hit Blocks":7,"Shared Read Blocks":0}
    if index:
        node["Index Name"]=index
    return [{"Plan":node,"Execution Time":0.5,"Planning Time":0.1}]


class TestIndexTypes(unittest.TestCase):
    def test_independent_fixture(self):
        self.assertEqual(math.gcd(7919,50000),1)
        self.assertLess(7919*50000,2**31)
        rows=list(range(1,50001))
        result={"eq":sum(i%10000==42 for i in rows),
                "range":sum(42<=i%10000<92 for i in rows),
                "tags":sum(i%1000==0 for i in rows),
                "span":sum(i<=4242<i+10 for i in rows),
                "points":sum(10<=i%100<=12 and 10<=i//100<=12 for i in rows),
                "ordered":sum(3600<=i<3700 for i in rows),
                "scattered":sum(3600<=i*7919%50000<3700 for i in rows)}
        self.assertEqual(result,M["ROWS"])
        M["validate_truth"]({"total":50000,"fixture":50000,**result})
        with self.assertRaises(ValueError):
            M["validate_truth"]({"total":50000,"fixture":49999,**result})

    def test_catalog_all_phases(self):
        for phase in M["EXPECTED"]:
            with self.subTest(phase=phase):
                M["validate_catalog"](catalog(phase),TAG,phase)

    def test_catalog_rejects_wrong_index(self):
        for k,v in (("valid",False),("ready",False),("live",False),("keys","3"),
                    ("classes",[["int4_ops","unexpected"]]),("predicate",True),
                    ("table_oid",999),("nkeys",2),("unique",True)):
            with self.subTest(key=k):
                c=catalog("hash")
                c["relations"]["event_key_hash"]["index"][k]=v
                with self.assertRaises(ValueError):
                    M["validate_catalog"](c,TAG,"hash")

    def test_catalog_rejects_extra_objects(self):
        c=catalog("brin")
        c["relations"]["unexpected"]=copy.deepcopy(c["relations"]["events"])
        with self.assertRaises(ValueError):
            M["validate_catalog"](c,TAG,"brin")

    def test_catalog_rejects_table_drift(self):
        c=catalog("setup")
        c["relations"]["events"]["columns"][0][2]=20
        with self.assertRaises(ValueError):
            M["validate_catalog"](c,TAG,"setup")

    def test_catalog_rejects_brin_option_drift(self):
        c=catalog("brin")
        c["relations"]["ordered_brin"]["options"]=["pages_per_range=128"]
        with self.assertRaises(ValueError):
            M["validate_catalog"](c,TAG,"brin")

    def test_valid_inventory(self):
        for phase in M["EXPECTED"]:
            c=catalog(phase)
            M["validate_inventory"](inventory(c),c,phase)

    def test_inventory_failures(self):
        c=catalog("brin")
        for k,v in (("oid",0),("main_bytes",0),("method","btree"),("valid",False),
                    ("classes",["timestamp_bloom_ops"]),("options",None)):
            row=inventory(c)
            row["indexes"]["ordered_brin"][k]=v
            with self.subTest(key=k),self.assertRaises(ValueError):
                M["validate_inventory"](row,c,"brin")
        for k,v in (("all_index_bytes",1),("heap_main_bytes",0),("correlation",{"ordered_at":2,"scattered_at":0})):
            row=inventory(c)
            row[k]=v
            with self.subTest(key=k),self.assertRaises(ValueError):
                M["validate_inventory"](row,c,"brin")

    def test_default_plan_no_forced_choice(self):
        for index in (None,"event_key_hash"):
            result=M["plan_result"](json.dumps(plan(index=index)),"eq","hash")
            self.assertEqual(result["mode"],"default_paths")
            self.assertEqual(result["expected_rows"],5)

    def test_optional_diagnostic_separate(self):
        result=M["plan_result"](json.dumps(plan("scattered","scattered_brin")),"scattered","diagnostic")
        self.assertEqual(result["mode"],"discourage_seqscan")

    def test_reject_wrong_plan(self):
        for k,v in (("Actual Rows",6),("Actual Loops",2),("Actual Startup Time",1),
                    ("Index Name","untracked_index"),("Rows Removed by Index Recheck",-1),
                    ("Lossy Heap Blocks",0.5)):
            p=plan()
            p[0]["Plan"][k]=v
            with self.subTest(key=k),self.assertRaises(ValueError):
                M["plan_result"](json.dumps(p),"eq","baseline")
        p=plan()
        del p[0]["Execution Time"]
        with self.assertRaises(ValueError):
            M["plan_result"](json.dumps(p),"eq","baseline")

    def test_recheck_average_not_count(self):
        p=plan("points","location_spgist")
        p[0]["Plan"]["Rows Removed by Index Recheck"]=1.5
        result=M["plan_result"](json.dumps(p),"points","specialized")
        self.assertEqual(result["index_and_recheck_details"][0]["Rows Removed by Index Recheck"],1.5)

    def test_transition_lock_gate_then_ddl(self):
        sql=M["transition"]("hash",TAG,"SELECT 1;")
        self.assertLess(sql.index("NOWAIT"),sql.index("SELECT 1;"))
        self.assertLess(sql.index("SELECT 1;"),sql.index("DROP INDEX"))
        self.assertLess(sql.index("DROP INDEX"),sql.index("CREATE INDEX"))
        self.assertIn("USING hash (event_key pg_catalog.int4_ops)",sql)
        self.assertNotIn("DROP INDEX c031_indexes.events_pkey",sql)

    def test_specialized_and_brin_definitions(self):
        sql=M["transition"]("specialized",TAG,"SELECT 1;")
        for name in M["SPECIAL"]:
            method,col,_,op=M["DEFS"][name]
            self.assertIn(f"USING {method} ({col} pg_catalog.{op})",sql)
        sql=M["transition"]("brin",TAG,"SELECT 1;")
        self.assertEqual(sql.count("WITH (pages_per_range=16)"),2)
        self.assertNotIn("DROP INDEX",sql)

    def test_cleanup_scoped(self):
        sql=M["transition"]("cleanup",TAG,"SELECT 1;")
        self.assertEqual(sql.count("DROP INDEX c031_indexes."),5)
        self.assertIn("DROP TABLE c031_indexes.events;",sql)
        self.assertIn("DROP SCHEMA c031_indexes;",sql)
        self.assertNotIn("CASCADE",sql)
        self.assertNotIn("IF EXISTS",sql)

    def test_plan_script_scope(self):
        sql=(SCRIPTS/"031-index-types-plan.sql").read_text()
        self.assertEqual(sql.count("enable_seqscan=off"),1)
        self.assertIn(":'diagnostic'='on' AND :'shape'='scattered'",sql)
        self.assertEqual(sql.count("EXPLAIN (ANALYZE,BUFFERS,TIMING OFF,SETTINGS TRUE,SUMMARY TRUE,FORMAT JSON)"),7)
        self.assertIn("BEGIN READ ONLY;",sql)
        self.assertNotIn("ALTER SYSTEM",sql)


if __name__=="__main__":
    unittest.main()
