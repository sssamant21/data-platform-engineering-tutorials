"""Synthetic lab. No Kafka client, external writes or real clocks."""
from argparse import ArgumentParser
from dataclasses import dataclass

BASE, TRIAL = 5, 20
N = 1000


@dataclass(frozen=True)
class Window:
    control: int
    canary: int
    requests: int
    errors: int = 0
    completed: int = N
    control_completed: int = N
    control_errors: int = 0


def p95(tail):
    # Synthetic ordered callback times in ms. Rank 950 falls in the middle band.
    samples = [8] * 940 + [tail] * 50 + [tail + 5] * 10
    return sorted(samples)[(95 * len(samples) + 99) // 100 - 1]


def check(w, budget):
    if any(type(x) is not int for x in vars(w).values()):
        return "invalid"
    if w.control_completed != N or w.completed != N:
        return "incomplete"
    if not 0 < w.requests <= N or min(w.control, w.canary) < 8:
        return "incomplete"
    if w.errors != 0 or w.control_errors != 0:
        return "errors"
    if p95(w.control) > 25:
        return "control"
    if p95(w.canary) > 25:
        return "latency"
    if p95(w.canary) - p95(w.control) > 10:
        return "gap"
    if w.requests > budget:
        return "requests"
    return "pass"


def observe(label, setting, w, budget):
    reason = check(w, budget)
    print(f"{label} linger={setting} result={reason}")
    return reason


def run(case):
    baseline = Window(14, 15, 200)
    setting = BASE
    if observe("baseline", setting, baseline, N) != "pass":
        return "HOLD"
    setting = TRIAL
    trial = Window(15, 22 if case == "benefit" else 29, 160)
    if case == "missing":
        trial = Window(15, 22, 160, completed=999)
    if case == "send-error":
        trial = Window(15, 22, 160, errors=1)
    if case == "control-missing":
        trial = Window(15, 22, 160, control_completed=999)
    decision = observe("trial", setting, trial, baseline.requests * 9 // 10)
    if decision == "pass":
        print("Candidate for review only. End the temporary trial.")
    setting = BASE
    for i, window in enumerate([Window(14, 16, 201),
                                Window(15, 28 if case == "relapse" else 15, 199)], 1):
        if observe(f"restore-{i}", setting, window, N) != "pass":
            return "ESCALATE"
    if decision in ("incomplete", "errors", "invalid"):
        return "SETTING RESTORED / HOLD: reconcile trial outcomes"
    return "TRIAL PASSED / RESTORED" if decision == "pass" else "TRIAL STOPPED / RESTORED"


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--case", default="slow", choices=["slow", "benefit", "missing", "control-missing", "send-error", "relapse"])
    print(run(parser.parse_args().case))
