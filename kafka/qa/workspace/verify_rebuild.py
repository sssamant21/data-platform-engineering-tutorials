"""Check a private runner's rebuild artifact without extracting it or exposing identities."""
import hashlib
from pathlib import Path
import re
import sys
import zipfile


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def verify(archive):
    with zipfile.ZipFile(archive) as z:
        def lines(key):
            require(z.namelist().count(key) == 1 and z.getinfo(key).file_size < 100000,
                    "missing, ambiguous or oversized " + key)
            return z.read(key).decode().splitlines()

        def one(name):
            values = lines(name)
            require(len(values) == 1 and values[0].strip() not in ("", "null"), name)
            return values[0]

        require(lines("status") == ["PASS A cleanup", "PASS B cleanup",
                "PASS independent identities and matching records"], "incomplete rebuild")
        for key in ("node", "system", "kafka", "topic", "claim"):
            a, b = one("A-" + key), one("B-" + key)
            require(a != b, "identity reused: " + key)
            print(key, "distinct")
        images = lines("A-images")
        require(images == lines("B-images") and len(images) == 3, "release differences")
        release = (Path(__file__).resolve().parents[2] / "edition-2/release-check.sh").read_text()
        for image in images[:2]:
            repo, digest = image.split("@")
            require(re.fullmatch(r"sha256:[0-9a-f]{64}", digest) and
                    any(line.startswith("check_image " + repo + " ") and line.endswith(digest)
                        for line in release.splitlines()), "unexpected release")
        require(images[2] == "PASS: v1.36.1 linux/amd64 and both image indexes match", "platform")
        print(*images, sep="\n")
        topics = set()
        for run in "AB":
            data = lines(run + "-events")
            topic, = [s.removeprefix("Topic: ") for s in data if re.fullmatch("Topic: ch017-[0-9]+-[0-9]+", s)]
            require(re.fullmatch("ch017-[0-9]+-[0-9]+", topic), "unexpected topic")
            topics.add(topic)
            description, = [s for s in data if s.startswith(f"Topic: {topic}\t")]
            require("TopicId: " + one(run + "-topic") + "\t" in description and
                    "PartitionCount: 3\tReplicationFactor: 1\t" in description, "metadata mismatch")
            runtime = sorted(lines(run + "-images-runtime"))
            require(runtime == sorted([name + "\ttrue\t" + images[i] for name,i in
                [("kafka",1), ("strimzi-cluster-operator",0), ("topic-operator",0)]]), "unexpected pods or images")
            require(f"Client Pod removed: {topic}-cli" in data and
                    data[-1]=="Client absence verified", "client cleanup")
            require(f"PASS: {topic} delivered three keyed records across two partitions" in data, "event gate")
            records = [s for s in data if s.startswith("Partition:")]
            require(sorted(records) == lines(run + "-records") == [
                "Partition:1|Offset:0|o42|e1-created", "Partition:1|Offset:1|o42|e2-paid",
                "Partition:2|Offset:0|o43|e3-created"], "record mismatch")
            require([r for r in records if r.startswith("Partition:1|")] == sorted(records)[:2],
                    "partition order")
            print(run, topic, "original order")
            print(*records, sep="\n")
        require(len(topics)==2, "topic name reused")
        print("Both cleanup gates passed")


if __name__ == "__main__":
    path = Path(sys.argv[1])
    print("Artifact SHA-256", hashlib.sha256(path.read_bytes()).hexdigest())
    verify(path)
