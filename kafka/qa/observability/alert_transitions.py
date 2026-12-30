"""Exercise the Chapter 059 alert transitions on loopback with Prometheus 3.5.0."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import socket
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread
import time
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener

RULES = Path(__file__).resolve().parents[2] / "edition-2/order-freshness.rules.yml"
PAGE = "LabOrdersFreshnessBudgetBurn"
WARNING = "LabOrdersReconciliationUnknown"


class Metrics(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        mode = self.server.mode
        n = int(time.monotonic() - self.server.started) + 1
        extra = '{partition="0"}' if mode == "extra" else ""
        late = 600 if mode == "over" else 100
        age = 180 if mode == "stale" else 1
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; version=0.0.4")
        self.end_headers()
        self.wfile.write((f"lab_orders_due_total {500*n}\n"
                          f"lab_orders_late_total{extra} {late*n}\n"
                          f"lab_last_reconcile_seconds {time.time()-age}\n").encode())


def exercise(root, server):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        addr = f"127.0.0.1:{sock.getsockname()[1]}"
    rules = RULES.read_text(encoding="utf-8")
    if rules.count("interval: 30s") != 1:
        raise ValueError("Check the rule interval before accelerating this fixture")
    (root / "rules.yml").write_text(rules.replace("interval: 30s", "interval: 1s"), encoding="utf-8")
    target = {"targets": [f"127.0.0.1:{server.server_port}"],
              "labels": {"pipeline": "orders", "cluster": "demo"}}
    job = {"job_name": "order-reconciler", "scrape_interval": "1s", "scrape_timeout": "1s",
           "static_configs": [target]}
    config = {"rule_files": ["rules.yml"], "scrape_configs": [job]}
    (root / "prom.yml").write_text(json.dumps(config), encoding="utf-8")
    opener = build_opener(ProxyHandler({}))
    cmd = ["prometheus", "--config.file=prom.yml", "--web.listen-address=" + addr]
    with subprocess.Popen(cmd, cwd=root) as proc:
        try:
            for mode in ("normal", "extra", "normal", "over", "normal", "stale", "normal"):
                server.mode = mode
                expected = PAGE if mode == "normal" else WARNING
                end = time.monotonic() + 35
                while time.monotonic() < end:
                    if proc.poll() is not None:
                        raise RuntimeError("Prometheus stopped")
                    time.sleep(.3)
                    try:
                        with opener.open(f"http://{addr}/api/v1/alerts", timeout=3) as response:
                            alerts = json.load(response)["data"]["alerts"]
                    except (URLError, TimeoutError):
                        continue
                    if [a["labels"]["alertname"] for a in alerts if a["state"] == "firing"] == [expected]:
                        print(mode, expected, flush=True)
                        break
                else:
                    raise RuntimeError(f"{mode} did not reach {expected} alone")
        finally:
            proc.terminate()


if __name__ == "__main__":
    with TemporaryDirectory() as tmp, ThreadingHTTPServer(("127.0.0.1", 0), Metrics) as endpoint:
        endpoint.mode = "normal"
        endpoint.started = time.monotonic()
        Thread(target=endpoint.serve_forever, daemon=True).start()
        try:
            exercise(Path(tmp), endpoint)
        finally:
            endpoint.shutdown()
