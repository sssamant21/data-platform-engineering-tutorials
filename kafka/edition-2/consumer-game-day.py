"""Offline game day. Synthetic seconds and event IDs. No Kafka connections."""
import argparse
from collections import Counter

CASES = ("normal", "wrong-target", "blind", "blind-recovery", "reassigned", "surge", "slow", "duplicate")


def decision(second, backlog, scoped, visible, assigned, healthy):
    if any(type(x) is not int or x < 0 for x in (second, backlog)):
        raise ValueError("Check time and backlog")
    flags = (scoped, visible, assigned, healthy)
    if any(type(x) is not bool for x in flags):
        raise ValueError("Supply explicit evidence flags")
    if not all(flags) or backlog >= 75:
        return "ABORT"
    if second >= 30:
        return "RESUME"
    return "WAIT"


def run(case):
    if case not in CASES:
        raise ValueError("Unknown scenario")
    if case == "wrong-target":
        return "CANCEL | target mismatch"
    sent, applied = [], []
    capacity = 3 if case == "slow" else 5
    paused = True
    streak = 0
    history = []
    peak = 0
    for second in range(1, 61):
        rate = 5 if case == "surge" else 2
        sent.extend(range(len(sent), len(sent) + rate))
        peak = max(peak, len(sent) - len(applied))
        visible = not ((case == "blind" and second == 10)
                       or (case == "blind-recovery" and second == 40))
        action = decision(second, len(sent) - len(applied), True, visible,
                          not (case == "reassigned" and second == 15), True)
        if action == "ABORT":
            return f"ABORT t={second} | restore and verify separately"
        if paused:
            if action == "RESUME":
                paused = False
        else:
            applied.extend(sent[len(applied):len(applied) + capacity])
        if second % 5 == 0:
            gap = len(sent) - len(applied)
            history.append((second, gap))
            streak = streak + 1 if not paused and gap == 0 else 0
    if case == "duplicate":
        applied[-1] = applied[-2]
    missing = sum((Counter(sent) - Counter(applied)).values())
    extra = sum((Counter(applied) - Counter(sent)).values())
    verdict = "REVIEW" if streak >= 3 and not missing and not extra else "HOLD"
    return (f"{verdict} | sampled_peak={max(g for _, g in history)} before_processing_peak={peak} "
            f"final={history[-1][1]} streak={streak} missing={missing} extra={extra}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=CASES)
    chosen = parser.parse_args().case
    for name in ([chosen] if chosen else CASES):
        print(name, "|", run(name))
