"""Offline sink policy exercise. No Kafka client, external writes or real sleeps."""
import argparse
import json
from dataclasses import dataclass

ROWS = (b'{"id":"a"}', b'{"id":"b"}', b'{"id":"c"}', b'{"id":"d"}')


@dataclass(frozen=True)
class Result:
    status: str
    next_offset: int
    applied: tuple
    dlq: tuple
    retries: int


def decode(raw):
    def unique(pairs):
        if len(dict(pairs)) != len(pairs):
            raise ValueError("Duplicate member")
        return dict(pairs)

    if type(raw) is not bytes:
        raise ValueError("Expected UTF-8 bytes")
    event = json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
    if (type(event) is not dict or set(event) != {"id"}
            or type(event["id"]) is not str or not event["id"].strip()):
        raise ValueError("Expected a single nonblank ID")
    return event


def simulate(rows=ROWS, fail_at=11, failures=0, dlq_ok=True, ordered=False):
    if any(type(v) is not bool for v in (dlq_ok, ordered)):
        raise ValueError("Use explicit policy flags")
    if type(failures) is not int or failures < 0 or type(fail_at) is not int:
        raise ValueError("Use integer failure settings")
    if not 10 <= fail_at < 10 + len(rows):
        raise ValueError("Failure offset outside input")
    applied, dlq = [], []
    retries = 0
    for offset, raw in enumerate(rows, start=10):
        try:
            event = decode(raw)
        except ValueError:
            if ordered or not dlq_ok:
                return Result("HOLD", offset, tuple(applied), tuple(dlq), retries)
            dlq.append(offset)  # simulated confirmation, retaining only the offset
            continue
        if offset == fail_at:
            # Three attempts total. A failed attempt has no side effect in this model.
            retries = min(failures, 2)
            if failures >= 3:
                return Result("HOLD", offset, tuple(applied), tuple(dlq), retries)
        applied.append(event["id"])
    return Result("REVIEW", 10 + len(rows), tuple(applied), tuple(dlq), retries)


BAD = (ROWS[0], b'{"id":', *ROWS[2:])
CASES = {
    "malformed": dict(rows=BAD),
    "transient": dict(failures=2),
    "outage": dict(failures=3),
    "dlq-down": dict(rows=BAD, dlq_ok=False),
    "ordered": dict(rows=BAD, ordered=True),
}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=CASES)
    selected = parser.parse_args().case
    for name in ([selected] if selected else CASES):
        r = simulate(**CASES[name])
        print(f"{name} {r.status} next={r.next_offset} applied={''.join(r.applied) or '-'} "
              f"dlq={list(r.dlq)} retries={r.retries}")
