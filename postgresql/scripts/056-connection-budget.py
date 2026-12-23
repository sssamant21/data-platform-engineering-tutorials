"""Conservative planning bound for a single PostgreSQL destination."""
import argparse
import json


def budget(maximum, super_reserved, reserved, headroom, direct, pools):
    def number(value, minimum=0):
        if type(value) is not int or value < minimum:
            raise ValueError(f"Expected integer >= {minimum}")
        return value

    slots = number(maximum, 1) - number(super_reserved) - number(reserved)
    if slots <= 0:
        raise ValueError("Reserved slots must leave ordinary capacity")
    usable = slots - number(headroom) - number(direct)
    if not pools:
        raise ValueError("Provide at least one pool group")
    normal = burst = 0
    for instances, count, size, reserve in pools:
        copies = number(instances, 1) * number(count, 1)
        normal += copies * number(size, 1)
        burst += copies * number(reserve)
    margin = usable - normal - burst
    return dict(ordinary_slots=slots, pooled_budget=usable, normal_bound=normal,
                reserve_extra=burst, pooled_bound=normal + burst, margin=margin,
                within_bound=margin >= 0)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("maximum", "super-reserved", "reserved", "headroom", "direct"):
        p.add_argument("--" + name, required=True, type=int)
    p.add_argument("--pool", action="append", required=True, type=int, nargs=4,
                   metavar=("INSTANCES", "POOLS_EACH", "SIZE", "RESERVE"))
    a = p.parse_args()
    try:
        result = budget(a.maximum, a.super_reserved, a.reserved, a.headroom, a.direct, a.pool)
    except ValueError as exc:
        p.error(str(exc))
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["within_bound"] else 1)
