"""Offline regressions for Edition 1. No Kubernetes connection required."""
import json
import unittest
from unittest.mock import patch

import run_chapter_001 as architecture
import run_chapter_002 as ordering
import run_chapter_007 as quorum


class Architecture(unittest.TestCase):
    def test_wait_precedes_snapshot(self):
        ready = {"type": "Ready", "status": "True"}
        result = {}
        with patch.object(architecture, "kubectl", side_effect=[
            "", json.dumps({"status": {"conditions": [ready]}})
        ]) as cmd:
            architecture.wait_ready(result)
        self.assertEqual(cmd.call_args_list[0].args,
                         ("wait", "--for=condition=Ready", "kafka/qa-kafka", "--timeout=420s"))
        self.assertEqual(result["conditions"], [ready])

    def test_timeout_preserves_conditions(self):
        result = {}
        with patch.object(architecture, "kubectl", side_effect=[
            RuntimeError("timeout"), '{"status":{"conditions":[{"type":"NotReady"}]}}'
        ]), self.assertRaisesRegex(RuntimeError, "timeout"):
            architecture.wait_ready(result)
        self.assertEqual(result["conditions"][0]["type"], "NotReady")

    def test_diagnostic_failure_preserves_timeout(self):
        result = {}
        with patch.object(architecture, "kubectl", side_effect=[
            RuntimeError("timeout"), RuntimeError("unavailable")
        ]), self.assertRaisesRegex(RuntimeError, "timeout"):
            architecture.wait_ready(result)
        self.assertIn("unavailable", result["diagnostic_error"])

    def test_regressed_readiness(self):
        with patch.object(architecture, "kubectl", side_effect=["", "{}"]), self.assertRaises(RuntimeError):
            architecture.wait_ready({})


class Ordering(unittest.TestCase):
    lines = ["Partition:2:Offset:0:customer-2:created",
             "Partition:0:Offset:0:customer-1:created",
             "Partition:0:Offset:1:customer-1:paid"]

    def test_delimiters(self):
        for sep in [":", "\t", " "]:
            output = "\n".join(self.lines).replace(":Offset:", sep+"Offset:").replace(":customer", sep+"customer")
            records = ordering.verify_records(output, {"checks": {}})
            self.assertEqual([r["partition"] for r in records], [2, 0, 0])

    def test_bad_records(self):
        x, y, z = self.lines
        for rows in [[x, y], [x, y, y], [x, y, z, "bad"], [x, y, z.replace(":1:", ":0:")],
                     [x, y, z.replace("Partition:0", "Partition:1")],
                     [x.replace("Partition:2", "Partition:3"), y, z],
                     [x, y.replace("created", "paid"), z.replace("paid", "created")],
                     [x, y, z.replace("Offset:1", "Offset:x")]]:
            with self.subTest(rows=rows), self.assertRaises(RuntimeError):
                ordering.verify_records("\n".join(rows), {"checks": {}})


class Quorum(unittest.TestCase):
    prefix = "ClusterId: lab\nLeaderId: 1\nHighWatermark: 99\nCurrentVoters: "

    def test_ignore_ports_and_directory_ids(self):
        entries = [{"id": i, "directoryId": "a-123", "endpoints": [f"CONTROLPLANE-9090://pod-{i}:9090"]}
                   for i in range(3)]
        for values in [entries, [0, 1, 2]]:
            self.assertEqual(quorum.quorum_state(self.prefix + json.dumps(values)), ("lab", {0, 1, 2}, 99))

    def test_invalid_voters(self):
        for data in ["", "bad", "null", "{}", "[0,1]", "[0,1,2,3]", "[0,1,1]", "[0,1,true]",
                     "[0,1,{}]", "[0,1,-2]", "[0,2,3]", '[0,1,{"id":"2"}]']:
            with self.subTest(data=data), self.assertRaises(ValueError):
                quorum.quorum_state(self.prefix + data)

    def test_invalid_metadata(self):
        for key in ["ClusterId", "LeaderId", "HighWatermark", "CurrentVoters"]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                quorum.quorum_state(self.prefix.replace(key, "Missing") + "[0,1,2]")

    def test_terminating_pod(self):
        pod = {"metadata": {}, "status": {"phase": "Running", "containerStatuses": [{"ready": True}]}}
        self.assertTrue(quorum.ready(pod))
        pod["metadata"]["deletionTimestamp"] = "pending"
        self.assertFalse(quorum.ready(pod))


if __name__ == "__main__":
    unittest.main()
