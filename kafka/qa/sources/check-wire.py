"""Chapter 085 binary fixtures. No broker, registry or network access."""

import importlib.util
import json
import subprocess
import sys
import tempfile
from io import BytesIO
from pathlib import Path

from fastavro import parse_schema, schemaless_reader, schemaless_writer

COURSE = Path(__file__).resolve().parents[2] / "edition-2"


def check(ok, label):
    if not ok:
        raise AssertionError(label)


def compile_message(folder):
    subprocess.run([sys.executable, "-m", "grpc_tools.protoc", "-I", str(COURSE),
                    "--python_out=" + folder, str(COURSE / "order-accepted.proto")], check=True)
    spec = importlib.util.spec_from_file_location("order_accepted_pb2", Path(folder) / "order_accepted_pb2.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.OrderAccepted


def main():
    schema = parse_schema(json.loads((COURSE / "order-accepted.avsc").read_text(encoding="utf-8")))
    with tempfile.TemporaryDirectory() as folder:
        message = compile_message(folder)
        base = dict(event_id="evt-42-1", order_id="ord-42", currency="USD")
        for cents in (0, 2599, -1, -(2**63), 2**63 - 1):
            row = dict(base, amount_cents=cents)
            buffer = BytesIO()
            schemaless_writer(buffer, schema, row)
            buffer.seek(0)
            check(schemaless_reader(buffer, schema) == row, "Avro round trip")
            decoded = message.FromString(message(**row).SerializeToString())
            check(decoded.HasField("amount_cents"), "Protobuf presence")
            check(all(getattr(decoded, k) == v for k, v in row.items()), "Protobuf round trip")
        for cents in (-(2**63) - 1, 2**63):
            row = dict(base, amount_cents=cents)
            try:
                schemaless_writer(BytesIO(), schema, row)
            except ValueError as exc:
                check("out of range for long" in str(exc), "unexpected Avro error")
            else:
                raise AssertionError("Avro accepted out-of-range long")
            try:
                message(**row)
            except ValueError:
                pass
            else:
                raise AssertionError("Protobuf accepted out-of-range int64")
        absent = message.FromString(message(**base).SerializeToString())
        check(absent.amount_cents == 0 and not absent.HasField("amount_cents"), "absent amount")
        try:
            schemaless_writer(BytesIO(), schema, base)
        except ValueError as exc:
            check("amount_cents" in str(exc), "wrong missing field")
        else:
            raise AssertionError("missing amount was accepted")
    print("085 Avro and Protobuf each round-tripped 0, 2599, -1 and both int64 limits, rejected both adjacent out-of-range values")
    print("085 Avro missing amount rejected, Protobuf omitted amount distinct from explicit zero")


if __name__ == "__main__":
    main()
