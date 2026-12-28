"""Chapter 033. Offline, symmetric connectivity groups, fixed voter set."""
import argparse

VOTERS = {101, 102, 103}
PREVIOUS = 102
SCENARIOS = {
    "together": ((101, 102, 103),),
    "isolated": ((102,), (101, 103)),
    "split": ((101,), (102,), (103,)),
    "one": ((101,),),
}


def assess(voters, previous, groups):
    members = set(voters)
    if type(previous) is not int or any(type(n) is not int or n < 0 for n in members):
        raise ValueError("invalid voter identity")
    if len(members) != len(voters) or previous not in members:
        raise ValueError("invalid voter list or previous leader")
    seen = set()
    majority = None
    for group in groups:
        if any(type(n) is not int for n in group):
            raise ValueError("expected integer voter IDs")
        ids = set(group)
        if not ids or len(ids) != len(group) or ids & seen or not ids <= members:
            raise ValueError("expected nonempty disjoint groups of voters")
        seen.update(ids)
        if len(ids) * 2 > len(members):
            majority = sorted(ids)
    if majority is None:
        return [], "NO MAJORITY"
    if previous in majority:
        return majority, "PRIOR LEADER IN MAJORITY"
    return majority, "NEW LEADER NEEDED"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", choices=SCENARIOS)
    parser.add_argument("--broker-down", action="store_true",
                        help="existing partition leader 201 is unavailable")
    args = parser.parse_args()
    group, status = assess(VOTERS, PREVIOUS, SCENARIOS[args.scenario])
    print(f"majority group={group} | {status}")
    if args.broker_down:
        print("P0 needs a replacement leader")
    else:
        print("P0 may continue with its healthy existing leader and ISR")
