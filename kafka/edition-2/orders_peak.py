"""Synthetic order visibility drill. Integer times are ms from peak start."""
import argparse
import json
from pathlib import Path

BRIEF = json.loads(Path(__file__).with_name("order-brief.json").read_text())


def simulate(incident=False):
    commits, visible = {}, {}
    previous = -5
    for event in range(BRIEF["peak_eps"] * BRIEF["peak_seconds"]):
        start = event * 1000 // BRIEF["peak_eps"]
        commits[event] = start
        ready = start + 250
        if incident and event % BRIEF["partitions"] == 0:
            if 300_000 <= start < 340_000:
                ready = 340_250
            ready = max(ready, previous + 5)
            previous = ready
        visible[event] = ready
    return commits, visible


def measure(commits, visible, end_ms, brief=BRIEF):
    """One source time and at most one first visibility time per event ID."""
    if type(end_ms) is not int or end_ms < brief["peak_seconds"] * 1000:
        raise ValueError("observation must cover the peak")
    if not commits or not visible.keys() <= commits.keys():
        raise ValueError("empty source or unknown event")
    counts = [0] * brief["peak_seconds"]
    delays = []
    for event, start in commits.items():
        if type(start) is not int or not 0 <= start < len(counts) * 1000:
            raise ValueError("source outside peak")
        counts[start // 1000] += 1
        if event in visible:
            finish = visible[event]
            if type(finish) is not int or not start <= finish <= end_ms:
                raise ValueError("invalid visibility time")
            delays.append(finish - start)
    complete = len(delays) == len(commits)
    p95 = sorted(delays)[(95 * len(delays) + 99) // 100 - 1] if complete else None
    # The first unresolved ID in commit order is the oldest outstanding order.
    ids = sorted(commits, key=commits.get)
    cursor = worst = 0
    first_breach = None
    limit = brief["max_freshness_seconds"] * 1000
    for tick in range(0, end_ms + 1, 1000):
        while cursor < len(ids) and visible.get(ids[cursor], end_ms + 1) <= tick:
            cursor += 1
        age = max(0, tick - commits[ids[cursor]]) if cursor < len(ids) else 0
        worst = max(worst, age)
        if age > limit and first_breach is None:
            first_breach = tick
    profile = all(n == brief["peak_eps"] for n in counts)
    passed = profile and complete and p95 <= brief["peak_p95_ms"] and worst <= limit
    return dict(orders=len(ids), pending=len(ids) - len(delays), exact_profile=profile,
                p95_ms=p95, max_sampled_age_ms=worst, first_breach_ms=first_breach,
                decision="PASS" if passed else "HOLD")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("scenario", choices=["normal", "stall"])
    args = parser.parse_args()
    source, dashboard = simulate(args.scenario == "stall")
    end = max(BRIEF["peak_seconds"] * 1000, max(dashboard.values()))
    result = measure(source, dashboard, (end + 999) // 1000 * 1000)
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["decision"] == "PASS" else 1)
