#!/usr/bin/env python3
"""Bounded loopback-only Alertmanager capture and local delivery evidence check."""
import argparse
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import re
import runpy

H = runpy.run_path(str(Path(__file__).with_name("012-hba-lab.py")))
NAMES = {"PgExporterScrapeFailed", "PgDatabaseProbeFailed", "PgCollectionError",
         "PgMetricMissing", "PgTargetMissing"}
SCOPE = dict(severity="warning", owner="dbre", environment="lab", cluster="chapter004",
             job="postgres-lab", instance="127.0.0.1:9187")
RECEIVER = "local-lab-capture"
MAX_REQUEST = 262144
MAX_CAPTURE = 4 * 1024 * 1024
MAX_RECORDS = 2000


def object_pairs(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError("Duplicate JSON key")
        out[key] = value
    return out


def reject_constant(_):
    raise ValueError("Invalid JSON constant")


def load_json(raw):
    return json.loads(raw, object_pairs_hook=object_pairs, parse_constant=reject_constant)


def timestamp(value):
    if not isinstance(value, str) or not re.fullmatch(
            r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,9})?(?:Z|[+-]\d{2}:\d{2})", value):
        raise ValueError("Invalid timestamp")
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


def summarize(payload):
    if not isinstance(payload, dict) or payload.get("status") not in ("firing", "resolved"):
        raise ValueError("Invalid webhook status")
    if (payload.get("version") != "4" or payload.get("receiver") != RECEIVER
            or type(payload.get("truncatedAlerts")) is not int or payload["truncatedAlerts"] != 0):
        raise ValueError("Unexpected receiver, version or truncated notification")
    alerts = payload.get("alerts")
    if not isinstance(alerts, list) or not 1 <= len(alerts) <= 20:
        raise ValueError("Bounded nonempty alert list required")
    result = []
    seen = set()
    for alert in alerts:
        if not isinstance(alert, dict) or alert.get("status") not in ("firing", "resolved"):
            raise ValueError("Invalid alert")
        labels = alert.get("labels")
        if not isinstance(labels, dict) or any(labels.get(k) != v for k, v in SCOPE.items()):
            raise ValueError("Wrong lab scope")
        name = labels.get("alertname")
        if not isinstance(name, str) or name not in NAMES:
            raise ValueError("Unknown lab alert")
        fingerprint = alert.get("fingerprint")
        if not isinstance(fingerprint, str) or not re.fullmatch(r"[0-9a-f]{16}", fingerprint):
            raise ValueError("Invalid fingerprint")
        start, end = timestamp(alert.get("startsAt")), timestamp(alert.get("endsAt"))
        if start.year < 2000 or (alert["status"] == "resolved" and end < start):
            raise ValueError("Invalid alert lifecycle time")
        key = (fingerprint, start)
        if key in seen:
            raise ValueError("Duplicate alert in notification")
        seen.add(key)
        result.append({"status": alert["status"], "labels": dict(SCOPE, alertname=name),
                       "fingerprint": fingerprint, "starts_at": start.isoformat(),
                       "ends_at": end.isoformat()})
    status = "firing" if any(a["status"] == "firing" for a in result) else "resolved"
    if payload["status"] != status:
        raise ValueError("Inconsistent group status")
    return {"received_at": datetime.now(timezone.utc).isoformat(), "status": status, "alerts": result}


def guard():
    root = Path(os.environ.get("PG_LAB_ROOT", ""))
    H["guard"](root)
    directory = root / "c025-evidence"
    H["owned"](directory, directory=True, mode=0o700)
    H["read_owned"](directory / "primary-epoch")
    return directory / "notifications.jsonl"


def handler(output):
    count = 0
    written = 0

    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            # Bound header/body inactivity as well as the response write.
            self.request.settimeout(3)
            super().setup()

        def do_POST(self):
            nonlocal count, written
            if self.path != "/events":
                self.send_error(404)
                return
            lengths = self.headers.get_all("Content-Length", [])
            if self.headers.get("Transfer-Encoding") or len(lengths) != 1 or not re.fullmatch(r"[0-9]{1,7}", lengths[0]):
                self.send_error(400)
                return
            if self.headers.get_content_type() != "application/json":
                self.send_error(415)
                return
            size = int(lengths[0])
            if not 0 < size <= MAX_REQUEST:
                self.send_error(413)
                return
            try:
                raw = self.rfile.read(size)
                if len(raw) != size:
                    raise ValueError("Partial request body")
                record = summarize(load_json(raw.decode("utf-8")))
                line = (json.dumps(record, allow_nan=False) + "\n").encode()
            except (ValueError, TypeError, OSError, OverflowError, RecursionError):
                self.send_error(400)
                return
            if count >= MAX_RECORDS or written + len(line) > MAX_CAPTURE:
                self.send_error(507)
                return
            try:
                output.write(line)
                output.flush()
                os.fsync(output.fileno())
            except OSError:
                self.send_error(507)
                return
            count += 1
            written += len(line)
            self.send_response(200)
            self.end_headers()

        def log_message(self, *args):
            pass  # No paths, bodies or diagnostic text written to logs.

    return Handler


def delivery_pairs(raw):
    if not raw or len(raw) > MAX_CAPTURE or not raw.endswith(b"\n"):
        raise ValueError("Missing, partial or oversized capture")
    rows = raw.splitlines()
    if len(rows) > MAX_RECORDS:
        raise ValueError("Capture exceeds record limit")
    pending, completed = {}, {}
    previous = None
    for line in rows:
        row = load_json(line)
        now = timestamp(row["received_at"])
        if previous is not None and now < previous:
            raise ValueError("Receiver clock moved backwards; investigate ordering")
        previous = now
        # Revalidate the exact stored allowlisted record contract.
        checked = summarize({"version": "4", "receiver": RECEIVER, "truncatedAlerts": 0,
                             "status": row["status"],
                             "alerts": [{"status": a["status"], "labels": a["labels"],
                                         "fingerprint": a["fingerprint"], "startsAt": a["starts_at"],
                                         "endsAt": a["ends_at"]} for a in row["alerts"]]})
        for alert in checked["alerts"]:
            name = alert["labels"]["alertname"]
            key = (name, alert["fingerprint"], alert["starts_at"])
            if alert["status"] == "firing":
                pending.setdefault(key, now)
            elif key in pending and now >= pending[key] and key not in completed:
                completed[key] = (pending[key], now)
    needed = {"PgExporterScrapeFailed", "PgDatabaseProbeFailed"}
    if not needed <= {k[0] for k in completed}:
        raise ValueError("Both injected alert lifecycles must have matched firing and resolved deliveries")
    return [{"alertname": k[0], "fingerprint": k[1], "starts_at": k[2],
             "firing_received": v[0].isoformat(), "resolved_received": v[1].isoformat()}
            for k, v in completed.items() if k[0] in needed]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="Verify recorded pairs after receiver exits")
    args = parser.parse_args()
    os.umask(0o077)
    try:
        path = guard()
        if args.verify:
            pairs = delivery_pairs(H["read_owned"](path, limit=MAX_CAPTURE))
            print(json.dumps(pairs, indent=2))
            return
        # Bind before allocating output; never append to or replace earlier evidence.
        with HTTPServer(("127.0.0.1", 19093), BaseHTTPRequestHandler) as server:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, "wb") as output:
                server.RequestHandlerClass = handler(output)
                print("Loopback lab capture running; Ctrl+C stops it.", flush=True)
                try:
                    server.serve_forever()
                except KeyboardInterrupt:
                    pass
    except (ValueError, OSError, KeyError, TypeError, OverflowError, RecursionError):
        parser.exit(2, "Capture refused/failed; preserve private evidence.\n")


if __name__ == "__main__":
    main()
