"""Offline fixture arithmetic, SQL contracts and synthetic evidence tests."""
from collections import Counter
from datetime import datetime, timedelta
import json
from pathlib import Path
import re
import runpy
import unittest

ROOT = Path(__file__).resolve().parents[1]
M = runpy.run_path(str(ROOT / "scripts/032-index-design.py"))
SQL = [(M["SQL"] / f"032-{s}.sql").read_text() for s in ("setup","investigate","cleanup")]


def evidence():
    lines = ["1"]
    for name in M["ORDER"]:
        lines.append(name)
        if name == "truth":
            lines.append("[100000,100,553,0,50,8192]")
        elif name == "cleanup":
            lines.append("t")
        elif name in M["INVENTORY"]:
            data = {}
            for n in M["INVENTORY"][name]:
                k = 1 if n in ("ch032_orders_pkey","folded_email") else 2
                data[n] = [8192,True,True,True,k,k+(n=="cover_time"),"CREATE INDEX ... USING btree (...)"]
            lines.append(json.dumps(data))
        else:
            lines.append(mockplan(50 if name.startswith("lower_") else 0 if name=="raw_email" else 20))
    return "\n".join(lines)


def mockplan(rows, **fields):
    return json.dumps([{"Execution Time":1,"Plan":{"Node Type":"Seq Scan","Actual Rows":rows,
        "Actual Loops":1,"Local Hit Blocks":3,"Local Read Blocks":1,**fields}}])


class IndexDesign(unittest.TestCase):
    def test_distribution(self):
        pairs = Counter((i%100+1, i//100%20==0) for i in range(100000))
        self.assertEqual([(pairs[t,True],pairs[t,False]) for t in range(1,101)],[(50,950)]*100)

    def test_time_and_email(self):
        start = datetime(2026,1,1)
        times = [start+timedelta(minutes=i) for i in range(1,100001)]
        self.assertEqual(sum(d>=datetime(2026,2,1) for d in times[6::100]),553)
        self.assertEqual(sum(d>=datetime(2026,3,11,10,21) for d in times),20)
        emails = [f"User{i%2000}@example.test" for i in range(1,100001)]
        self.assertEqual(emails.count("user1@example.test"),0)
        self.assertEqual(sum(e.lower()=="user1@example.test" for e in emails),50)

    def test_scoped_ddl(self):
        s = "\n".join(SQL)
        self.assertIn("CREATE TEMP TABLE ch032_orders",s)
        self.assertNotRegex(s,r"CASCADE|DROP SCHEMA|ALTER SYSTEM|enable_seqscan\s*=\s*off")
        self.assertEqual(re.findall(r"DROP .*?;",s),["DROP INDEX pg_temp.tenant_time;","DROP TABLE pg_temp.ch032_orders;"])

    def test_phase_order(self):
        self.assertEqual(re.findall(r"\\echo (\w+)","\n".join(SQL)),M["ORDER"])
        self.assertEqual(SQL[1].count("EXPLAIN ("),15)
        self.assertNotIn("BEGIN;",SQL[1])

    def test_matched_sql(self):
        queries = dict(re.findall(r"\\echo (\w+)\nEXPLAIN .*?JSON\) (.+)",SQL[1]))
        for a,b in [("baseline","composite"),("open_before","literal_open"),("custom","generic"),
                    ("lower_before","lower_after"),("narrow","cover"),("cover","vacuumed")]:
            self.assertEqual(queries[a],queries[b])
        self.assertIn("force_generic_plan",SQL[1])
        self.assertIn("force_custom_plan",SQL[1])

    def test_complete_evidence(self):
        self.assertTrue(M["verify"](evidence())["cleanup"])

    def test_reject_incomplete_or_invalid(self):
        for a,b in [("553","552"),("generic\n",""),("8192, true","8192, false"),("cleanup\nt","cleanup\nf")]:
            with self.subTest(a=a),self.assertRaises(ValueError):
                M["verify"](evidence().replace(a,b))

    def test_generic_partial(self):
        raw = mockplan(20,**{"Node Type":"Index Scan","Index Name":"open_time"})
        M["plan"]("custom",raw)
        with self.assertRaises(ValueError):
            M["plan"]("generic",raw)

    def test_heap_fetches(self):
        for count in [0,20]:
            raw = mockplan(20,**{"Node Type":"Index Only Scan","Index Name":"cover_time","Heap Fetches":count})
            self.assertEqual(M["plan"]("vacuumed",raw)["access"][0]["heap_fetches"],count)

    def test_bad_plan(self):
        for raw in [mockplan(19),mockplan(20,**{"Actual Loops":2}),mockplan(20,**{"Index Name":"unknown"})]:
            with self.assertRaises(ValueError):
                M["plan"]("baseline",raw)


if __name__ == "__main__":
    unittest.main()
