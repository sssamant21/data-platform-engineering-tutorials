"""Run only with trusted Edition 2 lesson files. No cluster access."""
import contextlib
import hashlib
import io
import itertools
from pathlib import Path
import re
import runpy
import subprocess
import shutil
import sys
import tempfile

if not __debug__:
    raise SystemExit("Assertions required")
root = Path(__file__).resolve().parents[2] / "edition-2"
lessons = {}
for n in range(11, 21):
    path, = root.glob(f"{n:03}-*.md")
    lessons[n] = path.read_text(encoding="utf-8")


def blocks(n, lang):
    return re.findall(r"^```" + lang + r"\n(.*?)^```$", lessons[n], re.M | re.S)


scope = {}
output = io.StringIO()
with contextlib.redirect_stdout(output):
    program, = blocks(11, "python")
    exec(program, scope)
assert [output.getvalue()] == blocks(11, "text")
for size, readers in itertools.product(range(1, 51), range(1, 31)):
    groups = scope["assign"](size, readers)
    lengths = list(map(len, groups))
    assert len(groups) == readers and sum(groups, []) == list(range(size))
    assert lengths == sorted(lengths, reverse=True) and max(lengths)-min(lengths) <= 1
print("011 output and 1500 range assignments passed")

snapshot = lessons[12]
parts = re.findall(r"^\| (\d) \| (\d) \| ([\d, ]+) \| ([\d, ]+) \|$", snapshot, re.M)
assert len(parts) == 3
assert int(re.search(r"\*\*([\d,]+)\*\*", snapshot)[1].replace(",", "")) % 3 == 1
assert parts[1][1] == "3" and "| 3 | b3.example:9093 |" in snapshot
assert [len(set(isr.split(", ")) - {"2"}) for _, _, _, isr in parts] == [2, 1, 2]
progress = re.findall(r"^\| \d \| (\d+) \| D\d \| (\d+) \| W\d \| (\d+) \|$", snapshot, re.M)
assert len(progress) == 3
assert [sum(int(r[0])-int(r[i]) for r in progress) for i in (1,2)] == [34,5]
print("012 partition 1, leader 3, surviving ISR 2/1/2, lag 34/5, hold restart")

helpers = ["workspace", "release-check", "operator", "kraft", "events", "inventory"]
for name in helpers:
    subprocess.run(["bash", "-n", root / (name + ".sh")], check=True)
inline = [s for n in range(11,21) for s in blocks(n,"bash")]
assert inline
for cmd in inline:
    subprocess.run(["bash", "-n"], text=True, input=cmd, check=True)
assert hashlib.sha256((root/"kraft-lab.yaml").read_bytes()).hexdigest() in (root/"kraft.sh").read_text()
for name, action in [("operator","install"), ("kraft","create"), ("events","run")]:
    rejected = subprocess.run([shutil.which("bash"), name + ".sh", action, "wrong-target"], cwd=root,
                              env={"PATH":"/nonexistent", "HOME":"/nonexistent"},
                              capture_output=True, timeout=5)
    assert rejected.returncode == (1 if name == "kraft" else 2)
print("011–020 syntax:",len(inline),"inline blocks, six helpers, manifest digest and three refusal checks passed")


def worksheet(name, *args):
    return subprocess.check_output([sys.executable, "-I", root / (name + ".py"), *args], text=True)


sizing = runpy.run_path(str(root / "partition-sizing.py"))
assert [worksheet("partition-sizing")] == blocks(19,"text")
for workers in ("5", "6"):
    text = worksheet("partition-sizing","--hot","1200","--workers",workers)
    assert ("HOLD:" in text) == (workers=="5")
for rate, capacity in itertools.product(range(1,101),repeat=2):
    count = sizing["required"](rate,capacity)
    assert (count-1)*capacity < rate <= count*capacity
print("019 three sizing trials and 10000 ceiling checks passed")

assert [worksheet("isr-worksheet")] == blocks(20,"text")
states = runpy.run_path(str(root / "isr-worksheet.py"))
assert [[s.survivors(ids) for ids in states["ZONES"].values()] for s in states["PARTITIONS"]] == [
    [2,2,2], [1,2,3], [1,2,1]]
for mask, minimum, acks, active in itertools.product(range(1,8),range(1,5),("all","1","0"),(True,False)):
    isr = frozenset(i+1 for i in range(3) if mask & (1 << i))
    state = states["Snapshot"]((1,2,3), isr, min(isr) if active else None, minimum)
    expected = {"0":"NO BROKER REPLY REQUESTED", "1":"LOCAL ACK POSSIBLE",
                "all":"BELOW MINIMUM" if len(isr)<min(3,minimum) else f"WAIT FOR {len(isr)} ISR MEMBERS"}
    assert state.predict(acks) == (expected[acks] if active else "NO LEADER")
print("020 nine zone counts and 168 snapshot checks passed")

# Exercise only the exit handler with fake kubectl and rm. Never contact a cluster.
handler = (root / "events.sh").read_text().split("cleanup() {",1)[1].split("trap cleanup EXIT",1)[0]
for created, original, deletion, expected in [
        ("no",7,0,7), ("yes",0,0,0), ("yes",7,0,7), ("yes",0,1,1), ("yes",7,1,1)]:
    harness = """
set -euo pipefail
created=$1; tmp=placeholder; pod=fixture; deletion=$3
rm() { :; }
k() {
  [[ "$*" == 'delete pod fixture --wait=true --timeout=90s' ]] || exit 88
  echo "delete called"
  return "$deletion"
}
cleanup() {""" + handler + """
trap cleanup EXIT
exit "$2"
"""
    result = subprocess.run(["bash","-c",harness,"cleanup-test",created,str(original),str(deletion)],
                            capture_output=True, text=True, timeout=5,
                            env={"PATH":"/usr/bin:/bin"})
    assert result.returncode == expected, result
    assert ("delete called" in result.stdout) == (created == "yes")
    assert ("Client Pod removed" in result.stdout) == (created == "yes" and not deletion)
print("017 five exit-handler cases passed, including cleanup refusal and preserved delivery failure")

# Exercise the exact lesson functions with a fake kubectl and real jq.
functions = "\n".join(re.findall(
    r"^(?:capture_run|compare_runs)\(\) \(\n.*?^\)$", lessons[18], re.M | re.S))
assert functions.count("() (") == 2
fixture = r"""
set -euo pipefail
evidence=$1
fault=$2
lab=(mock)
mock() {
  case "$2" in
    pod)
      [[ $fault != api ]] || return 1
      if [[ $fault == stale ]]; then echo pod/leftover; fi ;;
    kafkas.kafka.strimzi.io)
      printf '{"status":{"clusterId":"id-%s"}}' "$run" ;;
    kafkatopics.kafka.strimzi.io)
      [[ $3 == ch017-1-2 ]] || return 1
      if [[ $fault == missing ]]; then echo '{"status":{}}'
      else printf '{"status":{"topicId":"id-%s"}}' "$run"; fi ;;
    pvc)
      if [[ $fault == unbound ]]; then echo '{"items":[]}'
      else printf '{"items":[{"status":{"phase":"Bound"},"metadata":{"uid":"id-%s"}}]}' "$run"; fi ;;
    *) return 1 ;;
  esac
}
capture_run A
capture_run B && compare_runs
for kind in cluster topic claim; do
  if [[ $fault == "$kind" ]]; then cp "$evidence/A-$kind.txt" "$evidence/B-$kind.txt"; fi
done
compare_runs
"""
with tempfile.TemporaryDirectory() as directory:
    for run in "AB":
        (Path(directory) / f"{run}-events.txt").write_text(
            "Topic: ch017-1-2\nPASS: ch017-1-2 delivered three keyed records across two partitions\n"
            "Client Pod removed: ch017-1-2-cli\n", encoding="utf-8")
    for fault in ("ok", "api", "stale", "missing", "unbound", "cluster", "topic", "claim"):
        result = subprocess.run(["bash", "-c", functions + "\n" + fixture, "test", directory, fault],
                                capture_output=True, text=True, timeout=10)
        assert (result.returncode == 0) == (fault == "ok"), (fault, result.stderr)
        if fault in ("cluster", "topic", "claim"):
            assert "HOLD:" in result.stderr
print("018 eight mocked identity and cleanup cases passed")

# Run the lesson's own pre-send checks with a simulated Strimzi response and CLI.
events = (root / "events.sh").read_text()
gate = events[events.index("topic_id=$("):events.index('k create -f "$tmp/client.yaml"')]
guard = events[events.index("verify_description()"):events.index("cli kafka-topics --describe")]
description = "Topic: demo\tTopicId: test-id\tPartitionCount: 3\tReplicationFactor: 1\tConfigs: min.insync.replicas=1\n"
rows = [f"\tTopic: demo\tPartition: {i}\tLeader: 10\tReplicas: 10\tIsr: 10\tElr: \tLastKnownElr: \n"
        for i in range(3)]
valid = description + "".join(rows)
status = ('{"metadata":{"generation":2},"spec":{"partitions":3,"replicas":1},'
          '"status":{"topicId":"test-id","topicName":"demo","observedGeneration":2,'
          '"conditions":[{"type":"Ready","status":"True"}]}}')
shell = """
set -euo pipefail
topic=demo
resource=fixture
reply=$1
k() { echo "$reply"; }
""" + gate + guard + "\nverify_description\n"
invalid = [valid.replace(a, b, 1) for a, b in (
    ("test-id", "different"), ("demo", "other"), ("PartitionCount: 3", "PartitionCount: 4"),
    ("ReplicationFactor: 1", "ReplicationFactor: 2"), ("replicas=1", "replicas=10"),
    ("Partition: 1", "Partition: 0"), ("Leader: 10", "Leader: -1"),
    ("Replicas: 10", "Replicas: 11"), ("Isr: 10", "Isr: "))] + [description + "".join(rows[:2])]
cases = [(status, valid, True), (status, description + "".join(reversed(rows)), True)]
cases.extend((status, output, False) for output in invalid)
cases.extend((status.replace(a, b), valid, False) for a, b in (
    ('"observedGeneration":2', '"observedGeneration":1'), ("test-id", ""), ("True", "False")))
for reply, output, ok in cases:
    result = subprocess.run(["bash", "-c", shell, "fixture", reply], input=output,
                            text=True, capture_output=True, timeout=5)
    assert result.returncode == (0 if ok else 1) or (not ok and result.returncode == 4), result
print(f"017 {len(cases)} operator and broker description checks passed")
