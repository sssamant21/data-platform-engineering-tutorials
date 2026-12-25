"""Offline renewal planning exercise. No tokens, credentials or network calls."""
import argparse


def budget(ttl, refresh, outage, retry, fetch, margin):
    """Return signed seconds remaining before the exercise deadline."""
    values = (ttl, refresh, outage, retry, fetch, margin)
    if any(type(v) is not int or v < 0 for v in values):
        raise ValueError("Use nonnegative whole seconds")
    if ttl == 0 or refresh >= ttl or margin >= ttl:
        raise ValueError("Lifetime must exceed both refresh time and margin")
    deadline = ttl - margin
    ready = refresh + outage + retry + fetch
    return deadline, ready, deadline - ready


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name, default, description in [
        ("ttl", 900, "token lifetime"),
        ("refresh", 600, "seconds after issuance when renewal starts"),
        ("outage", 180, "remaining outage at renewal start"),
        ("retry", 30, "delay from recovery to next request"),
        ("fetch", 10, "time to obtain and load the new token"),
        ("margin", 60, "reserved time before expiry"),
    ]:
        parser.add_argument("--" + name, type=int, default=default,
                            help=description + " in seconds (default %(default)s)")
    args = parser.parse_args()
    try:
        deadline, ready, slack = budget(**vars(args))
    except ValueError as exc:
        parser.error(str(exc))
    print(f"Deadline: {deadline} s | ready: {ready} s | slack: {slack} s")
    print("Within exercise budget" if slack > 0 else "HOLD: no positive slack")


if __name__ == "__main__":
    main()
