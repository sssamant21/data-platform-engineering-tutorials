"""Chapter 074. Synthetic recovery evidence in whole seconds relative to outage."""
PARTITIONS = {"p0", "p1", "p2"}
RPO, RTO = 120, 1200


def assess(points, consistent, restored):
    """points are inclusive source coverage times at or before outage time 0."""
    if set(points) - PARTITIONS or type(consistent) is not bool:
        raise ValueError("Check partition inventory and consistency evidence")
    if any(type(t) is not int or t > 0 for t in points.values()):
        raise ValueError("Coverage times must be nonpositive integer seconds")
    if restored is not None and (type(restored) is not int or restored < 0):
        raise ValueError("Use nonnegative elapsed seconds or None")
    exposure = -min(points.values()) if set(points) == PARTITIONS and consistent else None
    return exposure, restored


def grade(seconds, limit):
    if seconds is None:
        return "UNKNOWN"
    return f"{seconds}s " + ("PASS" if seconds <= limit else "MISS")


CASES = {
    "A": ({"p0": -30, "p1": -90, "p2": -60}, True, 1380),
    "B": ({"p0": -15, "p1": -180, "p2": -30}, True, 900),
    "C": ({"p0": -30, "p2": -60}, False, 1080),
    "D": ({"p0": -30, "p1": -120, "p2": -60}, True, 1200),
}


if __name__ == "__main__":
    for name, inputs in CASES.items():
        exposure, elapsed = assess(*inputs)
        print(f"{name} | RPO {grade(exposure, RPO)} | RTO {grade(elapsed, RTO)}")
