"""Chapter 108. Simulate a closed fallback interval in memory only."""
from dataclasses import dataclass, replace
from itertools import permutations


@dataclass(frozen=True)
class Event:
    event_id: str
    order: str
    state: str


# The first six effects were verified before cutover. This ledger covers only
# the three subsequent accepts. It is independent of the replay input.
A4 = Event("A4", "A", "delivered")
B4 = Event("B4", "B", "delivered")
B5 = Event("B5", "B", "returned")
LEDGER = (A4, B4, B5)


@dataclass(frozen=True)
class Drill:
    writers_fenced: bool = True
    boundary_verified: bool = True
    source_ready: bool = True
    captured: tuple = (B4, A4, B5)
    applied: tuple = (A4, B4)


def ordered(events, order):
    return tuple(e for e in events if e.order == order)


def simulate(d):
    if d.writers_fenced is not True:
        return "HOLD writers"
    if d.boundary_verified is not True:
        return "HOLD boundary"
    if d.source_ready is not True:
        return "HOLD source"
    if d.captured is None or d.applied is None:
        return "HOLD evidence"
    expected = {e.event_id: e for e in LEDGER}
    keys = {e.order for e in LEDGER}
    for stream in (d.captured, d.applied):
        if any(expected.get(e.event_id) != e for e in stream):
            return "HOLD identity or content"
        if len({e.event_id for e in stream}) != len(stream):
            return "HOLD duplicate"
    if len(d.captured) != len(LEDGER):
        return "HOLD missing"
    for key in keys:
        history = ordered(LEDGER, key)
        if ordered(d.captured, key) != history:
            return "HOLD sequence"
        prior = ordered(d.applied, key)
        if prior != history[:len(prior)]:
            return "HOLD sink prefix"

    # Restore all target-only events to the simulated source history.
    # Suppress already-applied sink effects using stable IDs.
    restored = list(d.captured)
    sink = list(d.applied)
    seen = {e.event_id for e in sink}
    for event in restored:
        if event.event_id not in seen:
            sink.append(event)
            seen.add(event.event_id)
    if any(ordered(sink, k) != ordered(LEDGER, k) for k in keys):
        return "HOLD reconciliation"
    return f"REVIEW restored={len(restored)} new_effects={len(sink)-len(d.applied)}"


if __name__ == "__main__":
    base = Drill()
    cases = [
        (base, "REVIEW restored=3 new_effects=1"),
        (replace(base, writers_fenced=False), "HOLD writers"),
        (replace(base, boundary_verified=None), "HOLD boundary"),
        (replace(base, source_ready=False), "HOLD source"),
        (replace(base, applied=None), "HOLD evidence"),
        (replace(base, captured=(A4, B4)), "HOLD missing"),
        (replace(base, captured=(A4, B4, B4)), "HOLD duplicate"),
        (replace(base, captured=(A4, B4, replace(B5, state="lost"))),
         "HOLD identity or content"),
        (replace(base, captured=(B5, A4, B4)), "HOLD sequence"),
        (replace(base, applied=(B5,)), "HOLD sink prefix"),
        (replace(base, applied=()), "REVIEW restored=3 new_effects=3"),
        (replace(base, applied=LEDGER), "REVIEW restored=3 new_effects=0"),
    ]
    for name, (case, expected) in zip("ABCDEFGHIJKL", cases, strict=True):
        actual = simulate(case)
        if actual != expected:
            raise AssertionError((name, actual, expected))
        print(name, actual)

    count = 0
    for capture in permutations(LEDGER):
        for mask in range(8):
            prior = tuple(e for i, e in enumerate(LEDGER) if mask & (1 << i))
            result = simulate(replace(base, captured=capture, applied=prior))
            valid = capture.index(B4) < capture.index(B5) and (B5 not in prior or B4 in prior)
            if valid and result != f"REVIEW restored=3 new_effects={3-len(prior)}":
                raise AssertionError((capture, prior, result))
            if not valid and not result.startswith("HOLD"):
                raise AssertionError((capture, prior, result))
            count += 1
    print(f"PASS {len(cases)} scenarios and {count} replay combinations")
