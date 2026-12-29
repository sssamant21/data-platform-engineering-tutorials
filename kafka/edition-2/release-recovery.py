"""Chapter 096. Local Git history plus simulated recovery observations."""
import json
import os
import subprocess
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

HOURS_48 = 172800000
# Synthetic identifiers recorded before the release. Names may survive recreation.
TARGET = ("k8s-uid-original", "kafka-cluster-lab", "orders-topic-original")


def rehearse():
    # Ignore inherited Git repository pointers and user/system Git configuration.
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)

        def git(*args):
            return subprocess.check_output(
                ["git", "-c", "user.name=Recovery Lab", "-c",
                 "user.email=lab@example.invalid", *args],
                cwd=folder, env=env, text=True, stderr=subprocess.PIPE
            ).strip()

        git("init", "-q")
        path = folder / "orders.json"
        topic = json.loads(Path(__file__).with_name("orders-candidate.json")
                           .read_text(encoding="utf-8"))

        def release(value, message):
            topic["spec"]["config"]["retention.ms"] = value
            path.write_text(json.dumps(topic, indent=2) + "\n", encoding="utf-8")
            git("add", "orders.json")
            git("commit", "-qm", message)
            return git("rev-parse", "HEAD")

        baseline = release(HOURS_48, "Approved two-day retention")
        bad = release(3600000, "Accidental one-hour retention")
        note = folder / "on-call.txt"
        note.write_text("Keep this handoff\n", encoding="utf-8")
        git("add", "on-call.txt")
        git("commit", "-qm", "Independent handoff")
        previous = git("rev-parse", "HEAD")
        git("revert", "--no-edit", bad)
        git("diff", "--exit-code", baseline, "HEAD", "--", "orders.json")
        if (git("rev-parse", "HEAD^") != previous or git("status", "--porcelain")
                or git("diff", "--name-only", previous, "HEAD") != "orders.json"
                or note.read_text(encoding="utf-8") != "Keep this handoff\n"):
            raise RuntimeError("Unexpected revert or dirty worktree")
        return git("rev-parse", "HEAD")


def decision(revision, sample):
    if not isinstance(sample, dict) or not {"target", "revision", "sync", "live_ms", "generation",
            "observed", "ready", "effective_ms", "probes", "earliest", "ends", "sink"} <= sample.keys():
        return "HOLD incomplete evidence"
    if sample["target"] != TARGET:
        return "HOLD target identity"
    if (not isinstance(revision, str) or not revision.strip() or type(sample["live_ms"]) is not int
            or sample["revision"] != revision or sample["sync"] != "Synced"
            or sample["live_ms"] != HOURS_48):
        return "HOLD desired state"
    if (type(sample["generation"]) is not int or sample["generation"] < 1
            or type(sample["observed"]) is not int or sample["observed"] != sample["generation"]
            or sample["ready"] != "True"):
        return "HOLD operator"
    if type(sample["effective_ms"]) is not int or sample["effective_ms"] != HOURS_48:
        return "HOLD Kafka"
    probes = sample["probes"]
    if not isinstance(probes, list) or len(probes) != 3 or not all(p is True for p in probes):
        return "HOLD service"
    starts = sample["earliest"]
    ends = sample["ends"]
    for offsets in (starts, ends):
        if (not isinstance(offsets, dict) or set(offsets) != set(range(12))
                or any(type(k) is not int or type(v) is not int or not 0 <= v < 2**63
                       for k, v in offsets.items())):
            return "HOLD incomplete evidence"
    if any(starts[p] > ends[p] for p in starts):
        return "HOLD incomplete evidence"
    for partition, first in sorted(starts.items()):
        if first > 1000:
            return f"ESCALATE p{partition} [1000,{first})"
    if any(end <= 1000 for end in ends.values()):
        return "HOLD replay end"
    if not isinstance(sample["sink"], list) or not all(isinstance(x, str) for x in sample["sink"]):
        return "HOLD incomplete evidence"
    expected = [f"order-{i}" for i in range(1, 4)]
    if Counter(sample["sink"]) != Counter(expected):
        return "HOLD reconciliation"
    return "PASS sampled recovery"


if __name__ == "__main__":
    revision = rehearse()
    print("Git revert verified, handoff preserved")
    starts = dict.fromkeys(range(12), 900)
    base = dict(target=TARGET, revision=revision, sync="Synced", live_ms=HOURS_48,
                generation=11, observed=11, ready="True", effective_ms=HOURS_48,
                probes=[True, True, True], earliest=starts, ends=dict.fromkeys(range(12), 1500),
                sink=["order-1", "order-2", "order-3"])
    cases = [
        ({"revision": "old"}, "HOLD desired state"),
        ({"sync": "OutOfSync"}, "HOLD desired state"),
        ({"live_ms": 3600000}, "HOLD desired state"),
        ({"observed": 10}, "HOLD operator"),
        ({"ready": "False"}, "HOLD operator"),
        ({"effective_ms": 3600000}, "HOLD Kafka"),
        ({"probes": [True, False, True]}, "HOLD service"),
        ({"earliest": {0: 900}}, "HOLD incomplete evidence"),
        ({"earliest": starts | {4: 1250}}, "ESCALATE p4 [1000,1250)"),
        ({"sink": ["order-1", "order-1", "order-3"]}, "HOLD reconciliation"),
        ({"earliest": starts | {4: 1000}}, "PASS sampled recovery"),
        ({"ends": base["ends"] | {4: 1000}}, "HOLD replay end"),
        ({"target": (*TARGET[:2], "orders-topic-recreated")}, "HOLD target identity"),
    ]
    for label, (changes, expected) in zip("ABCDEFGHIJKLM", cases, strict=True):
        actual = decision(revision, base | changes)
        if actual != expected:
            raise AssertionError((label, expected, actual))
        print(label, actual)
