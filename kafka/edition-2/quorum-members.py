"""Chapter 031. Offline voter arithmetic for a fixed, synthetic snapshot."""
import argparse

VOTERS = (101, 102, 103)
OBSERVERS = (104, 201, 202)
LEADER = 102


def evaluate(voters, observers, leader, unavailable):
    groups = [tuple(ids) for ids in (voters, observers, unavailable)]
    if any(type(n) is not int or n < 0 for ids in groups for n in ids) or type(leader) is not int:
        raise ValueError("expected nonnegative integer node IDs")
    if any(len(ids) != len(set(ids)) for ids in groups):
        raise ValueError("duplicate node ID in a list")
    members, readers, down = map(set, groups)
    if not members or members & readers:
        raise ValueError("need voters and disjoint observer IDs")
    if leader not in members:
        raise ValueError("snapshot must identify a voting leader")
    if not down <= members | readers:
        raise ValueError("unknown node ID")
    remaining = members - down
    required = len(members) // 2 + 1
    if len(remaining) < required:
        status = "NO MAJORITY"
    elif leader in down:
        status = "ELECTION REQUIRED"
    else:
        status = "MAJORITY BY COUNT"
    return sorted(remaining), required, status


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--down", type=int, nargs="+", default=[],
                        help="IDs unavailable after the original snapshot")
    args = parser.parse_args()
    try:
        ids, needed, result = evaluate(VOTERS, OBSERVERS, LEADER, args.down)
    except ValueError as error:
        parser.error(str(error))
    print(f"remaining voters={ids} | need={needed} | {result}")
