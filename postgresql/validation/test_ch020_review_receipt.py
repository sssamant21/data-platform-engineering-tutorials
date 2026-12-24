"""Offline receipt/SQL contract checks; never starts PostgreSQL."""
import copy
import json
from pathlib import Path
import runpy
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
M = runpy.run_path(str(ROOT/"scripts"/"020-incident-lab.py"))
G = M["review_query"].__globals__
TOKEN = "c020-" + "a"*24
SQL = (ROOT/"scripts"/"020-reviewed-session-signal.sql").read_text()
TARGET = {"pid": 2, "app":TOKEN+"-b", "state":"active", "start":"1.0",
          "query":"2.0", "xact":"2.0", "change":"2.0", "wait_type":"Lock",
          "wait_event":"transactionid", "observed_epoch":"123.456",
          "actor_graph":[{"pid":i, "application_name":TOKEN+"-"+a,
                          "backend_start":"original"} for i,a in enumerate("abc",1)],
          "action":"cancel", "mode":"preview", "signal_result":None}


class ReceiptContract(unittest.TestCase):
    def test_valid_receipt(self):
        M["validate_target"](TARGET,TOKEN,"cancel","b")

    def test_missing_epoch_rejected(self):
        for bad in (None, "", "NaN", "infinity", "1;"):
            with self.subTest(bad=bad):
                t = dict(TARGET, observed_epoch=bad)
                with self.assertRaises(ValueError):
                    M["validate_target"](t,TOKEN,"cancel","b")

    def test_invalid_graph_rejected(self):
        for bad in (None, [], TARGET["actor_graph"][:2], TARGET["actor_graph"]*2,
                    [TARGET["actor_graph"][0]]*3):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    M["validate_target"](dict(TARGET, actor_graph=bad),TOKEN,"cancel","b")

    def mocked_query(self, graph):
        response = dict(TARGET, mode="signal", signal_result=True, actor_graph=graph)
        return Mock(returncode=0, stdout="1\n"+json.dumps(response)+"\n", stderr="")

    def test_signal_args_bind_full_graph_and_epoch(self):
        with patch.dict(G,{"session_args":lambda *a:(["psql"],{"PGOPTIONS":""})}), \
             patch("subprocess.run",return_value=self.mocked_query(TARGET["actor_graph"])) as run:
            result = M["review_query"](Path("/tmp/test"),"1",TOKEN,"signal","cancel","b",TARGET)
            self.assertTrue(result["signal_result"])
            args = run.call_args.args[0]
            encoded = next(a.split("=",1)[1] for a in args if a.startswith("reviewed_graph="))
            self.assertEqual(json.loads(encoded),TARGET["actor_graph"])
            self.assertIn("reviewed_epoch=123.456",args)
            run.assert_called_once()

    def test_changed_nontarget_graph_response_refused(self):
        graph=copy.deepcopy(TARGET["actor_graph"])
        graph[0]["backend_start"]="replacement"
        with patch.dict(G,{"session_args":lambda *a:(["psql"],{"PGOPTIONS":""})}), \
             patch("subprocess.run",return_value=self.mocked_query(graph)) as run:
            with self.assertRaises(ValueError):
                M["review_query"](Path("/tmp/test"),"1",TOKEN,"signal","cancel","b",TARGET)
            run.assert_called_once()

    def test_zero_match_no_retry(self):
        with patch.dict(G,{"session_args":lambda *a:(["psql"],{"PGOPTIONS":""})}), \
             patch("subprocess.run",return_value=Mock(returncode=0,stdout="1\n",stderr="")) as run:
            self.assertIsNone(M["review_query"](Path("/tmp/test"),"1",TOKEN,"signal","cancel","b",TARGET))
            run.assert_called_once()

    def test_sql_receipt_phase_and_deadline_contract(self):
        for clause in ("ORDER BY s.pid LIMIT 4", "gr.actor_count=3 AND gr.all_valid",
                       "gr.actor_graph=:'reviewed_graph'::jsonb",
                       "FROM matched", "BETWEEN :'reviewed_epoch'::numeric AND :'reviewed_epoch'::numeric + 30"):
            self.assertIn(clause,SQL)
        self.assertIn("CASE WHEN mode='signal' THEN",SQL)
        self.assertIn("jsonb_agg(to_jsonb(g) ORDER BY g.pid)",SQL)
        self.assertIn("observed_epoch",SQL)
        self.assertNotIn("pg_cancel_backend", (ROOT/"labs"/"020-safe-cancellation-termination-and-concurrency-incident-lab.md").read_text())


if __name__=="__main__":
    unittest.main()
