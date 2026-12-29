"""Test the two read-only traces with fixture responses and the actual jq filters."""
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2] / "edition-2"
LABELS = {"strimzi.io/cluster": "sre-kafka", "strimzi.io/pool-name": "dual"}


def resource(kind, name):
    return dict(kind=kind, metadata=dict(name=name, uid=name+"-uid", namespace="kafka-lab",
                labels=LABELS, generation=1), spec={}, status=dict(observedGeneration=1))


def fixture():
    kafka = resource("Kafka", "sre-kafka")
    pool = resource("KafkaNodePool", "dual")
    pool["spec"]["resources"] = dict(requests=dict(cpu="500m"))
    podset = resource("StrimziPodSet", "set")
    pod = resource("Pod", "broker")
    pod["metadata"]["ownerReferences"] = [dict(kind="StrimziPodSet", name="set", uid="set-uid")]
    pod["status"]["conditions"] = [dict(type="Ready", status="True")]
    pod["spec"] = dict(nodeName="w1", volumes=[dict(name="data", persistentVolumeClaim=dict(claimName="disk"))],
                       containers=[dict(name="kafka", resources=pool["spec"]["resources"],
                                        volumeMounts=[dict(name="data", mountPath="/data")])])
    podset["spec"]["pods"] = [pod]
    pvc = resource("PersistentVolumeClaim", "disk")
    pvc["spec"] = dict(volumeName="pv", storageClassName="standard")
    pvc["status"] = dict(phase="Bound", capacity=dict(storage="5Gi"))
    pv = resource("PersistentVolume", "pv")
    pv["spec"] = dict(storageClassName="standard", persistentVolumeReclaimPolicy="Delete",
                      claimRef=dict(name="disk", namespace="kafka-lab", uid="disk-uid"))
    pv["status"]["phase"] = "Bound"
    return kafka, pool, podset, pod, pvc, pv


def run():
    placement = (ROOT.parent / "qa/quorum/placement.sh").read_text()
    predicate = placement.split("jq -e --arg cpu \"$2\" '", 1)[1].split("'", 1)[0]
    with TemporaryDirectory() as folder:
        for case in ("valid", "missing", "wrong-name", "stale", "split", "duplicate", "no-generation",
                     "bound", "wrong-class", "no-class", "no-capacity", "wrong-claim", "terminating"):
            kafka, pool, podset, pod, pvc, pv = fixture()
            owners = pod["metadata"]["ownerReferences"]
            if case == "missing":
                owners.clear()
            if case == "wrong-name":
                owners[0]["name"] = "other"
            if case in ("stale", "split"):
                owners[0]["uid"] = "old"
            if case == "split":
                owners.append(dict(kind="Other", name="set", uid="set-uid"))
            if case == "duplicate":
                owners.append(owners[0].copy())
            if case == "no-generation":
                del pool["metadata"]["generation"], pool["status"]["observedGeneration"]
            if case == "wrong-class":
                pv["spec"]["storageClassName"] = "other"
            if case == "no-class":
                del pvc["spec"]["storageClassName"], pv["spec"]["storageClassName"]
            if case == "no-capacity":
                del pvc["status"]["capacity"]
            if case == "wrong-claim":
                pv["spec"]["claimRef"]["uid"] = "old"
            if case == "terminating":
                pv["metadata"]["deletionTimestamp"] = "2026-01-01T00:00:00Z"
            storage = case in ("bound", "wrong-class", "no-class", "no-capacity", "wrong-claim", "terminating")
            script = "trace-storage.sh" if storage else "trace-reconciliation.sh"
            source = (ROOT / script).read_text()
            # Replace the workspace check and API function. Never execute kubectl.
            body = source.split("\n}\n", 1)[1]
            assert "kubectl" not in body and "workspace.sh" not in body
            replies = {"kafkas.kafka.strimzi.io/sre-kafka": kafka, "kafkanodepools.kafka.strimzi.io/dual": pool,
                       "strimzipodsets.core.strimzi.io": dict(items=[podset]), "pods": dict(items=[pod]),
                       "pvc/disk": pvc, "pv/pv": pv}
            stub = 'set -euo pipefail\nk() { case "$1" in\n'
            for i, (key, value) in enumerate(replies.items()):
                Path(folder, str(i)).write_text(json.dumps(value))
                stub += f'{key}) cat {i} ;;\n'
            stub += '*) exit 89 ;; esac; }\n'
            result = subprocess.run(["bash", "-c", stub + body], cwd=folder, capture_output=True,
                                    text=True, timeout=10)
            assert (result.returncode == 0) == (case in ("valid", "bound", "no-generation")), (case, result)
            if case in ("valid", "no-generation"):
                data = "\n".join(result.stdout.splitlines()[1:-1])
                test = subprocess.run(["jq", "-e", "--arg", "cpu", "500m", predicate],
                                      input=data, text=True, capture_output=True, timeout=5)
                assert test.returncode == (0 if case == "valid" else 1), test
    print("037/039 passed 13 simulated ownership, generation and binding cases")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    run()
