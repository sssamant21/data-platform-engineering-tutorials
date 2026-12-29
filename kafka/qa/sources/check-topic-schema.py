"""Check structural constraints in the pinned Strimzi KafkaTopic CRD, offline."""

import hashlib
import json
from pathlib import Path
import re
import runpy
import sys

import yaml
from jsonschema import Draft7Validator

COURSE = Path(__file__).resolve().parents[2] / "edition-2"


def main(crd):
    raw = crd.read_bytes()
    blob = hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest()
    if blob != "f239899977215306017af3fbf6f73ce4c52db813":
        raise ValueError("Expected the chapter's Strimzi 1.4.0 KafkaTopic CRD")
    versions = yaml.safe_load(raw)["spec"]["versions"]
    version, = [v for v in versions if v["name"] == "v1" and v["served"]]
    validator = Draft7Validator(version["schema"]["openAPIV3Schema"])
    lesson = next(COURSE.glob("094-*.md")).read_text(encoding="utf-8")
    block, = re.findall(r"^```yaml\n(.*?)^```$", lesson, re.M | re.S)
    live = yaml.safe_load(block)
    candidate = json.loads((COURSE / "orders-candidate.json").read_text())
    policy = runpy.run_path(str(COURSE / "topic-policy.py"))
    for resource in (live, candidate, policy["APPROVED"]):
        validator.validate(resource)
    status = live["status"]
    if status["observedGeneration"] >= live["metadata"]["generation"]:
        raise AssertionError("Expected a stale observation")
    if policy["check"](json.dumps(candidate))[0] != 1:
        raise AssertionError("The one-hour candidate must fail policy")
    for invalid in (0, "12"):
        if validator.is_valid(live | {"spec": live["spec"] | {"partitions": invalid}}):
            raise AssertionError("Expected invalid partition count")
    print("094/095 three structural checks, two negative cases, stale status and retention rejection verified")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
