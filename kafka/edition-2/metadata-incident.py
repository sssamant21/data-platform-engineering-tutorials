"""Chapter 036. Classify supplied evidence, never query or modify Kafka."""
import argparse
from dataclasses import dataclass


@dataclass(frozen=True)
class Evidence:
    # None means the observation is unavailable.
    majority: bool | None
    new_commit: bool | None
    partition_leader: bool | None
    target_matches: bool | None


def assess(e):
    if any(x is not None and type(x) is not bool for x in
           (e.majority, e.new_commit, e.partition_leader, e.target_matches)):
        raise ValueError("expected True, False or None for each observation")
    if e.majority is False and e.new_commit is True:
        return "RECHECK SAMPLE", "RECHECK SAMPLE", "RECHECK SAMPLE"
    if e.majority is False:
        control = "NO MAJORITY"
    elif e.new_commit is True:
        control = "COMMIT OBSERVED"
    else:
        control = "PROGRESS UNKNOWN"
    partition = {True: "LEADER PRESENT", False: "LEADER ABSENT", None: "LEADER UNKNOWN"}
    target = {True: "MATCH", False: "MISMATCH", None: "UNVERIFIED"}
    return control, partition[e.partition_leader], target[e.target_matches]


# Each case describes one cluster and observation window.
CASES = {
    "A": Evidence(False, False, True, None),
    "B": Evidence(True, True, False, True),
    "C": Evidence(True, True, True, True),
    "D": Evidence(None, None, None, None),
    "mixed": Evidence(False, False, False, None),
    "conflict": Evidence(False, True, True, None),
}

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=CASES, nargs="?")
    choice = parser.parse_args().case
    for name in ([choice] if choice else ["A", "B", "C", "D"]):
        print(name, *assess(CASES[name]), sep=" | ")
