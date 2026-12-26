"""Offline JSON Schema compatibility examples. No registry or Kafka connection."""
import argparse
import json
from pathlib import Path

from jsonschema import Draft202012Validator


def load_schema(name):
    return json.loads(Path(__file__).with_name(name).read_text(encoding="utf-8"))


def readers(required=False):
    old = load_schema("order-accepted.schema.json")
    new = load_schema("order-accepted-v2.schema.json")
    if required:
        new["required"].append("coupon")
    for schema in (old, new):
        Draft202012Validator.check_schema(schema)
    return Draft202012Validator(old), Draft202012Validator(new)


V1 = {"event_id": "evt-42-1", "order_id": "ord-42", "amount_cents": 2599, "currency": "USD"}
V2 = {"event_id": "evt-43-1", "order_id": "ord-43", "amount_cents": 1999,
      "currency": "USD", "coupon": "SAVE5"}


def report(required=False):
    old, new = readers(required)
    if not old.is_valid(V1) or not new.is_valid(V2):
        raise ValueError("A writer fixture violates its own contract")
    for reader, validator in (("v1", old), ("v2", new)):
        for writer, record in (("v1", V1), ("v2", V2)):
            errors = list(validator.iter_errors(record))
            result = "PASS" if not errors else "REJECT " + errors[0].validator
            print(f"reader={reader} writer={writer} | {result}")
    history = [V1, V2, dict(V1, event_id="evt-44-1", order_id="ord-44")]  # new producer stopped after offset 101
    for name, validator in (("v1", old), ("v2", new)):
        rejected = [i for i, event in enumerate(history, 100) if not validator.is_valid(event)]
        print(f"replay reader={name} | rejected offsets={rejected}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--required", action="store_true", help="Require coupon in memory")
    report(parser.parse_args().required)
