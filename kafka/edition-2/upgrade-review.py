"""Offline decision aid for the fixed Chapter 064 Strimzi scenario."""
OLD, NEW = "4.1.2", "4.2.0"
BASE, TARGET = "4.1-IV1", "4.2-IV1"
NODES = ("c1", "c2", "c3", "b10", "b11", "b12")


def review(nodes, pin, observed, healthy, clients, recovery):
    if set(nodes) != set(NODES) or any(v not in (OLD, NEW) for v in nodes.values()):
        raise ValueError("Incomplete or unexpected node inventory")
    if any(type(v) is not bool for v in (healthy, clients, recovery)):
        raise ValueError("Use explicit evidence flags")
    if observed == TARGET:
        if pin != TARGET or OLD in nodes.values() or not all((healthy, clients, recovery)):
            return "ESCALATE: target metadata active, review recovery"
        return "VERIFY: target metadata active, old binary rollback excluded"
    if observed != BASE or pin != BASE:
        return "HOLD: confirm metadata intent and actual level"
    if not healthy:
        return "HOLD: restore cluster health"
    if OLD in nodes.values():
        return "HOLD: binary rollout incomplete"
    if not clients:
        return "HOLD: client evidence incomplete"
    if not recovery:
        return "HOLD: recovery plan incomplete"
    return "REVIEW: finalization decision required"


def main():
    target = dict.fromkeys(NODES, NEW)
    mixed = dict(target, b12=OLD)
    for name, nodes, pin, actual, clients in [
        ("A", mixed, BASE, BASE, True),
        ("B", target, None, BASE, True),
        ("C", target, BASE, BASE, False),
        ("D", target, BASE, BASE, True),
        ("E", target, TARGET, TARGET, True),
    ]:
        print(name, review(nodes, pin, actual, True, clients, True))


if __name__ == "__main__":
    main()
