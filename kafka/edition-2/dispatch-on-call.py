"""Chapter 072. Offline incident exercise. All times and evidence are synthetic."""
import argparse

BRIEFS = (
    (
        ("13:58", "monitor", "0/100 shipment updates late. Group gaps 0 and 0."),
        ("14:00", "monitor", "First breach: 7/100 shipment updates late."),
        ("14:01", "pager", "Second breach: 19/100 late. On-call alerted."),
        ("14:02", "platform", "No offline or under-replicated partitions. Stable controller leader."),
        ("14:02", "producer", "Publish acknowledgements normal. Dispatch UI shows stale status."),
    ),
    (
        ("14:03", "client", "All new workers resolve broker endpoints. TLS and SASL succeed."),
        ("14:03", "client", "GroupAuthorizationException for dispatch-eu. Principal User:dispatch."),
        ("14:04", "operator", "dispatch-eu has zero active members. Topic shipments."),
        ("14:04", "offsets", "Committed/end: p0 1000/1180, p1 2000/2120."),
        ("14:04", "release", "Policy sync finished 13:59. Routine worker replacement began 13:59."),
    ),
    (
        ("14:05", "audit", "READ denied on GROUP dispatch-eu for User:dispatch. Topic permissions unchanged."),
        ("14:05", "policy", "Sync removed the only matching literal group READ grant. No approved removal."),
        ("14:06", "release", "Worker image digest, group, principal and client configuration unchanged."),
        ("14:06", "reproduction", "Isolated join test, same client: old policy PASS, synced policy DENY."),
        ("14:06", "reproduction", "Synced policy plus only the removed grant: PASS. No records fetched."),
        ("14:06", "operator", "Both commits retained and in range. Access owner approves narrow restoration by the authorized policy operator."),
    ),
    (
        ("14:07", "access", "Approved policy source corrected. Sync restores only the original group grant."),
        ("14:08", "operator", "Two members assigned. Committed/end: p0 1160/1210, p1 2110/2140."),
        ("14:08", "monitor", "3/100 late. No new group denials."),
        ("14:09", "monitor", "1/100 late. Gaps 8 and 6. No new group denials."),
        ("14:10", "monitor", "0/100 late. Gaps 4 and 2. No new group denials."),
        ("14:10", "ledger", "600 expected transitions, 600 rows. One repeated ID and one missing ID."),
    ),
    (
        ("14:11", "monitor", "0/100 late. Gaps 0 and 0. No new group denials."),
        ("14:12", "monitor", "0/100 late. Gaps 2 and 1. No new group denials."),
        ("14:12", "ledger", "Report join duplicated one row and excluded another. Independent audit confirms 600 correct transitions exactly once."),
        ("14:12", "service", "All affected shipments covered. Customer reads verified. No manual replay."),
        ("14:12", "operator", "Both members stable. No offline or under-replicated partitions. Restored grant persists after sync."),
    ),
)


def briefing(round_number):
    if type(round_number) is not int or not 1 <= round_number <= len(BRIEFS):
        raise ValueError("Choose round 1 through 5")
    return "\n".join(f"{time} UTC | {source} | {note}"
                     for group in BRIEFS[:round_number]
                     for time, source, note in group)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--round", type=int, choices=range(1, 6), default=1)
    parser.add_argument("--update-only", action="store_true", help="Stop round 4 at 14:07")
    args = parser.parse_args()
    if args.update_only and args.round != 4:
        parser.error("--update-only requires --round 4")
    lines = briefing(args.round).splitlines()
    print("\n".join(line for line in lines if not args.update_only or line[:5] <= "14:07"))
