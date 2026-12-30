"""Chapter 065. Local synthetic files only. No Kafka client or network."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

TOPIC = {
    "name": "orders-rehearsal", "partitions": 2, "replication_factor": 3,
    "overrides": {"cleanup.policy": "delete", "retention.ms": "86400000"},
}
# Lists preserve order within each partition. The source offset is evidence only.
EVENTS = {
    "0": [
        {"source_offset": 70, "id": "e1", "key": "A", "value": "created"},
        {"source_offset": 72, "id": "e2", "key": "A", "value": "paid"},
    ],
    "1": [
        {"source_offset": 15, "id": "e3", "key": "B", "value": "created"},
        {"source_offset": 16, "id": "e4", "key": "B", "value": "cancelled"},
    ],
}


def write(path, data):
    path.write_text(json.dumps(data, sort_keys=True), encoding="utf-8")


def read(path):
    def unique(pairs):
        result = {}
        for name, value in pairs:
            if name in result:
                raise ValueError("Ambiguous duplicate JSON member")
            result[name] = value
        return result

    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)


def checked_export(path, source_ids):
    """Check this fixed exercise against expectations independent of the export."""
    data = read(path)
    if (type(data) is not list or len(data) != 4
            or any(type(v) is not str or not v.strip() for v in data[:2])):
        raise ValueError("Missing export identity or contents")
    if tuple(data[:2]) != source_ids:
        raise ValueError("Cluster or topic ID differs from the captured source")
    if json.dumps(data[2:], sort_keys=True) != json.dumps([TOPIC, EVENTS], sort_keys=True):
        raise ValueError("Export differs from the trusted exercise definition")
    return data


def verify(path, expected):
    try:
        return json.dumps(read(path), sort_keys=True) == json.dumps(expected, sort_keys=True)
    except (OSError, ValueError):
        return False


def rehearse(root, fault):
    backup = root / "backup"
    target = root / "target"
    backup.mkdir()
    target.mkdir()
    write(backup / "topic.json", TOPIC)
    write(backup / "events.json", EVENTS)

    topic = read(backup / "topic.json")
    if fault == "config":
        topic["overrides"]["retention.ms"] = "3600000"
    write(target / "topic.json", topic)
    if not verify(target / "topic.json", TOPIC):
        print("CONFIG FAIL | DATA SKIPPED")
        return 1

    events = read(backup / "events.json")
    if fault == "missing":
        events["0"].pop()
    elif fault == "duplicate":
        events["1"][1] = events["1"][0].copy()
    elif fault == "order":
        events["0"].reverse()
    elif fault == "value":
        events["0"][1]["value"] = "cancelled"
    write(target / "events.json", events)
    if not verify(target / "events.json", EVENTS):
        print("CONFIG PASS | DATA FAIL")
        return 1
    print("CONFIG PASS | DATA PASS | 4 events across 2 partitions")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fault", choices=["config", "missing", "duplicate", "order", "value"])
    with TemporaryDirectory() as directory:
        raise SystemExit(rehearse(Path(directory), parser.parse_args().fault))
