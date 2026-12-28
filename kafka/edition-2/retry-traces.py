"""Chapter 026. Fixed one-partition teaching traces, not a Kafka client."""
import argparse


def policy(mode, acks, retries, inflight):
    """Check only the four Java producer settings used in this lesson."""
    if mode not in ("default", "on", "off") or acks not in ("all", "-1", "1", "0"):
        raise ValueError("unsupported mode or acknowledgement")
    if (type(retries) is not int or type(inflight) is not int
            or not 0 <= retries <= 2147483647 or not 1 <= inflight <= 2147483647):
        raise ValueError("expected Java int retries >= 0 and in-flight limit >= 1")
    # Java 4.1.2 checks this before applying automatic disablement.
    if mode != "off" and inflight > 5:
        raise ValueError("in-flight limit conflicts with idempotence (maximum 5)")
    compatible = acks in ("all", "-1") and retries > 0
    if mode == "on" and not compatible:
        raise ValueError("explicit idempotence conflicts with these settings")
    return compatible and mode != "off"


def lost_reply(enabled, resubmit):
    """One admitted batch, one immediate retry, optionally a second send call."""
    attempts = [(0, "pay-42"), (0, "pay-42")]
    if resubmit:
        attempts.append((1, "pay-42"))
    log = []
    previous = None
    for submission, event in attempts:
        if not enabled or submission != previous:
            log.append(event)
        previous = submission
    return log


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=["default", "on", "off"], default="default")
    parser.add_argument("--acks", choices=["all", "-1", "1", "0"], default="all")
    parser.add_argument("--retries", type=int, default=3)
    parser.add_argument("--inflight", type=int, default=2)
    parser.add_argument("--resubmit", action="store_true")
    args = parser.parse_args()
    try:
        enabled = policy(args.mode, args.acks, args.retries, args.inflight)
    except ValueError as error:
        parser.error(str(error))
    print("Idempotence:", "on" if enabled else "off")
    if args.acks == "0" or not args.retries:
        print("Skipped: the trace requires a broker reply and a retry.")
        return
    print("Lost reply trace:", ", ".join(lost_reply(enabled, args.resubmit)))
    risk = not enabled and args.inflight > 1
    print("Separate ordering trace:", "B,A possible" if risk else "A,B if both succeed")


if __name__ == "__main__":
    main()
