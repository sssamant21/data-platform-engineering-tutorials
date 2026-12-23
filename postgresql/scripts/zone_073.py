"""Structural limits for three DB nodes and three etcd voters. No live access."""
import argparse
import csv
import sys


def model(voters="ABC", required=1):
    if not isinstance(voters, str) or len(voters) != 3 or set(voters) - set("ABC"):
        raise ValueError("Specify three voter placements using A, B or C")
    if type(required) is not int or required not in (1, 2):
        raise ValueError("Expected one or two remote acknowledgments")
    rows = []
    for lost in "ABC":
        remaining = 3 - voters.count(lost)
        survivors = [z for z in "ABC" if z != lost]
        # One DB per zone. Enumerate both hypothetical successors if A fails.
        for writer in (survivors if lost == "A" else ["A"]):
            peers = [z for z in survivors if z != writer]
            rows.append(dict(lost_zone=lost, live_voters=remaining,
                             majority_possible=remaining >= 2,
                             hypothetical_writer=writer, follower=peers[0],
                             replacement_needed=lost == "A",
                             remote_count_possible=len(peers) >= required))
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--voters", default="ABC")
    parser.add_argument("--required", choices=(1, 2), type=int, default=1)
    args = parser.parse_args()
    rows = model(args.voters, args.required)
    output = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]))
    output.writeheader()
    output.writerows(rows)
