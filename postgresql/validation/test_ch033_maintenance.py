"""Synthetic checks for Chapter 033. No database connection."""
from pathlib import Path
import json
import runpy
import unittest

M = runpy.run_path(str(Path(__file__).resolve().parents[1]/"scripts/033-index-maintenance.py"))
SQL = [(M["SQL"]/f"033-{phase}.sql").read_text() for phase in ("setup","investigate","cleanup")]


def sample():
    result = {"source":'["ops_lab","lab_admin",25,40,41,100,"run"]',
              "truth":"[100000,20000,100,2]", "result":json.dumps([42+1000*i for i in range(99,79,-1)]),
              "cleanup":"t"}
    for phase,names in M["SETS"].items():
        rows = []
        for name in sorted(names):
            pk, bad = name == M["PK"], name == M["BAD"]
            oid = 100+list(M["KEYS"]).index(name)
            if name == M["CREATED"] and phase != "concurrent":
                oid = 110
            rows.append(dict(idx=oid,name=name,simple=True,live=True,valid=not bad,ready=not bad,
                             keys=M["KEYS"][name],is_unique=pk or bad,is_pk=pk,constrained=pk,
                             bytes=8192,definition="definition "+name))
        times = ["2026-01-01 00:00:00+00","2026-01-01 00:00:01+00"]
        if phase == "failure":
            times.insert(1,"23505")
        result[phase] = "\n".join(([] if phase=="initial" else times)+[json.dumps(rows)])
    result["baseline"] = result["final_plan"] = json.dumps([{"Plan":{"Node Type":"Limit",
        "Actual Rows":20,"Actual Loops":1,"Shared Hit Blocks":4},"Execution Time":1.2}])
    return result


def verify(data):
    return M["verify"]("1\n"+"\n".join(k+"\n"+data[k] for k in M["ORDER"] if k in data),"run")


class TestMaintenance(unittest.TestCase):
    def test_fixture(self):
        ids = [i for i in range(1,100001) if (i-1)%1000+1==42]
        self.assertEqual(len(ids),100)
        self.assertEqual(ids[::-1][:20],json.loads(sample()["result"]))
        self.assertEqual(sum(((i-1)//1000)%5==0 for i in range(1,100001)),20000)

    def test_success(self):
        self.assertIn("recovered",verify(sample()))

    def test_error_codes(self):
        for code in ("00000","55P03","57014","42501"):
            s = sample()
            s["failure"] = s["failure"].replace("23505",code)
            with self.subTest(code=code),self.assertRaises(ValueError):
                verify(s)

    def test_unsafe_artifact(self):
        for k,v in [("valid",True),("live",False),("constrained",True),("keys","2"),("is_unique",False)]:
            s = sample()
            lines = s["failure"].splitlines()
            rows = json.loads(lines.pop())
            next(x for x in rows if x["name"]==M["BAD"])[k]=v
            s["failure"]="\n".join(lines+[json.dumps(rows)])
            with self.subTest(field=k),self.assertRaises(ValueError):
                verify(s)

    def test_reindex_identity(self):
        for phase in ("rebuilt","recovered"):
            s = sample()
            s[phase] = s[phase].replace('"idx": 110','"idx": 102')
            with self.assertRaises(ValueError):
                verify(s)

    def test_definition(self):
        s = sample()
        s["rebuilt"]=s["rebuilt"].replace("definition orders_created_idx","different")
        with self.assertRaises(ValueError):
            verify(s)

    def test_incomplete(self):
        for k in M["ORDER"]:
            s=sample()
            del s[k]
            with self.subTest(k=k),self.assertRaises(ValueError):
                verify(s)

    def test_invalid_result(self):
        for key,value in [("cleanup","f"),("result","[]"),("truth","[]"),
                          ("baseline",sample()["baseline"].replace('"Actual Rows": 20','"Actual Rows": 19'))]:
            s=sample()
            s[key]=value
            with self.assertRaises(ValueError):
                verify(s)

    def test_error_window(self):
        s=SQL[1]
        section=s.split(r"\set ON_ERROR_STOP off")[1].split(r"\set ON_ERROR_STOP on")[0]
        self.assertEqual(section.count(";"),1)
        self.assertIn("CREATE UNIQUE INDEX CONCURRENTLY",section)
        self.assertIn(r"\set failure_code :SQLSTATE",section)
        self.assertLess(s.index("='23505'"),s.index("DROP INDEX CONCURRENTLY"))
        self.assertNotIn("BEGIN;",s)

    def test_cleanup(self):
        self.assertNotIn("CASCADE","".join(SQL))
        self.assertNotIn("DROP",SQL[0])
        self.assertIn("idx=:bad_oid",SQL[1])
        self.assertLess(SQL[2].index("NOWAIT"),SQL[2].index("cleanup_ok"))
        self.assertLess(SQL[2].index("cleanup_ok"),SQL[2].index("DROP TABLE"))
        self.assertIn("DROP SCHEMA ch033 RESTRICT",SQL[2])


if __name__=="__main__":
    unittest.main()
