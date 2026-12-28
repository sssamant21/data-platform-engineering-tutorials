"""Check a single Kafka 4.1 kafka-topics.sh --describe capture."""
import json
import re
import sys
from pathlib import Path


def check(report, brief):
    seen = set()
    for row in report.splitlines():
        if not row.strip():
            continue
        fields = dict(re.findall(r"(\w+):\s*([^\s]+)", row))
        if fields.get("Topic") != brief["topic"]:
            raise ValueError("unexpected topic or output format")
        if "PartitionCount" in fields:
            continue
        part = int(fields["Partition"])
        replicas = [int(x) for x in fields["Replicas"].split(",")]
        isr = [int(x) for x in fields["Isr"].split(",")]
        if (part in seen or len(replicas) != brief["replication_factor"]
                or len(set(replicas)) != len(replicas) or min(replicas) < 0
                or sorted(isr) != sorted(replicas)
                or int(fields["Leader"]) not in replicas):
            raise ValueError(f"inspect partition {part}")
        seen.add(part)
    if seen != set(range(brief["partitions"])):
        raise ValueError(f"unexpected partition set {sorted(seen)}")
    return len(seen)


if __name__ == "__main__":
    brief = json.loads(Path(__file__).with_name("order-brief.json").read_text())
    try:
        count = check(sys.stdin.read(), brief)
    except (ValueError, KeyError) as error:
        sys.exit(f"HOLD: {error}")
    print(f"{count} partitions with leaders and full ISR in this sample")
