"""Offline Chapter 085 JSON Schema and business-rule checks. Requires jsonschema 4."""
import json
from pathlib import Path
from jsonschema import Draft202012Validator

SCHEMA = json.loads(Path(__file__).with_name("order-accepted.schema.json").read_text(encoding="utf-8"))
Draft202012Validator.check_schema(SCHEMA)
validator = Draft202012Validator(SCHEMA)
ORDER = {"event_id": "evt-42-1", "order_id": "ord-42", "amount_cents": 2599, "currency": "USD"}


def classify(key, value):
    if not validator.is_valid(value):
        return "REJECT schema"
    if type(value["amount_cents"]) is not int:
        return "REJECT amount representation"
    if any(not value[field].strip() for field in ("event_id", "order_id")):
        return "REJECT blank ID"
    if value["order_id"] != key:
        return "REJECT key mismatch"
    return "ACCEPT"


if __name__ == "__main__":
    for label, key, value in [
        ("original", "ord-42", ORDER),
        ("zero", "ord-42", dict(ORDER, amount_cents=0)),
        ("missing", "ord-42", {k: v for k, v in ORDER.items() if k != "amount_cents"}),
        ("integral-float", "ord-42", dict(ORDER, amount_cents=2599.0)),
        ("fraction", "ord-42", dict(ORDER, amount_cents=25.99)),
        ("extra", "ord-42", dict(ORDER, coupon="A")),
        ("blank", "ord-42", dict(ORDER, event_id="  ")),
        ("wrong-key", "ord-99", ORDER),
        ("wrong-unit", "ord-42", dict(ORDER, amount_cents=259900)),
    ]:
        print(label, "|", classify(key, value))
