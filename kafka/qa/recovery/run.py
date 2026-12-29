"""Isolated Linux fixtures. Never supply an external endpoint or existing storage."""

from pathlib import Path
import hashlib, json, runpy, socket, subprocess, sys, tarfile, tempfile, time
from urllib.request import build_opener, ProxyHandler, Request
from urllib.error import HTTPError, URLError
from confluent_kafka import KafkaException
from confluent_kafka.admin import AdminClient

HERE = Path(__file__).resolve().parent
COURSE = HERE.parents[1] / "edition-2"


def check(ok, detail):
    if not ok:
        raise RuntimeError(detail)


def wait(fn, seconds=80):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        result = fn()
        if result:
            return result
        time.sleep(0.5)
    raise TimeoutError(fn)


class Lab:
    def __init__(self, root, home):
        self.root, self.home = root, home
        self.process = {}
        self.addrs = {}
        self.jvm = [
            "java",
            "-XX:ActiveProcessorCount=2",
            "-XX:+UseSerialGC",
            "-Xms32m",
            "-Xmx192m",
            "-cp",
            str(home / "libs/*"),
        ]
        self.http = build_opener(ProxyHandler({}))
        self.sites = {}

    def addr(self, key):
        if key not in self.addrs:
            with socket.socket() as s:
                s.bind(("127.0.0.1", 0))
                addr = f"127.0.0.1:{s.getsockname()[1]}"
            check(addr not in self.addrs.values(), "port collision")
            self.addrs[key] = addr
        return self.addrs[key]

    def start(self, key):
        check(key not in self.process, key)
        worker = key.startswith("worker")
        main = (
            "org.apache.kafka.connect.cli.ConnectDistributed"
            if worker
            else "kafka.Kafka"
        )
        with (self.root / (key + ".log")).open("a") as f:
            self.process[key] = subprocess.Popen(
                self.jvm + [main, self.root / (key + ".properties")],
                cwd=self.root,
                stdout=f,
                stderr=f,
            )

    def stop(self, key):
        p = self.process[key]
        check(p.poll() is None, key)
        p.kill()
        p.wait(20)
        del self.process[key]

    def close(self):
        for p in self.process.values():
            p.kill()
        for p in self.process.values():
            p.wait(15)

    def cluster(self, name, nodes, controllers, racks=None):
        tool = self.jvm + ["kafka.tools.StorageTool"]
        cid = (
            subprocess.check_output(
                tool + ["random-uuid"], cwd=self.root, text=True, timeout=30
            )
            .strip()
            .splitlines()[-1]
        )
        voters = ",".join(f'{i}@{self.addr(name+"c"+str(i))}' for i in controllers)
        seed = ",".join(self.addr(name + str(i)) for i in nodes)
        rf = min(3, len(nodes))
        for i in dict.fromkeys(controllers + nodes):
            key = name + str(i)
            path = self.root / (key + ".properties")
            roles = []
            listeners = []
            if i in nodes:
                roles.append("broker")
                listeners.append("PLAINTEXT://" + self.addr(key))
            if i in controllers:
                roles.append("controller")
                listeners.append("CONTROLLER://" + self.addr(name + "c" + str(i)))
            path.write_text(f"""node.id={i}
process.roles={','.join(roles)}
controller.quorum.voters={voters}
controller.listener.names=CONTROLLER
inter.broker.listener.name=PLAINTEXT
listener.security.protocol.map=CONTROLLER:PLAINTEXT,PLAINTEXT:PLAINTEXT
listeners={','.join(listeners)}
log.dirs={self.root}/data-{key}
auto.create.topics.enable=false
offsets.topic.num.partitions=3
offsets.topic.replication.factor={rf}
transaction.state.log.replication.factor={rf}
transaction.state.log.min.isr=1
group.initial.rebalance.delay.ms=0
log.cleaner.dedupe.buffer.size=16777216
""" + (f"broker.rack={racks[i]}\n" if racks and i in nodes else ""))
            subprocess.run(
                tool + ["format", "-t", cid, "-c", path],
                cwd=self.root,
                check=True,
                timeout=40,
                stdout=subprocess.DEVNULL,
            )
            self.start(key)
        cfg = {"bootstrap.servers": seed, "log_level": 0}
        admin = AdminClient(cfg)

        def ready():
            for key, p in self.process.items():
                check(p.poll() is None, key)
            try:
                m = admin.list_topics(timeout=3)
                return m.cluster_id == cid and set(m.brokers) == set(nodes)
            except KafkaException:
                return False

        wait(ready)
        self.sites[name] = (cfg, admin, rf)
        print("Registered", name, len(nodes), "brokers", len(controllers), "voters")

    def rest(self, path="", data=None, method="GET", worker="worker1"):
        req = Request(
            "http://" + self.addrs[worker] + "/" + path,
            data=None if data is None else json.dumps(data).encode(),
            method=method,
            headers={"Content-Type": "application/json"},
        )
        try:
            with self.http.open(req, timeout=10) as r:
                body = r.read()
                return json.loads(body) if body else True
        except HTTPError as e:
            if e.code in (404, 409, 503):
                return False
            raise RuntimeError(e.code, e.read()[:600]) from e
        except URLError:
            return False

    def worker(self, key, flush=5000):
        import re

        (settings,) = re.findall(
            r"```properties\n(.*?)```", next(COURSE.glob("079-*md")).read_text(), re.S
        )
        (self.root / (key + ".properties")).write_text(
            settings
            + f"""bootstrap.servers={self.sites['west'][0]['bootstrap.servers']}
listeners=http://{self.addr(key)}
rest.advertised.host.name=127.0.0.1
rest.advertised.port={self.addr(key).split(':')[1]}
key.converter=org.apache.kafka.connect.converters.ByteArrayConverter
value.converter=org.apache.kafka.connect.converters.ByteArrayConverter
header.converter=org.apache.kafka.connect.converters.ByteArrayConverter
config.storage.replication.factor=3
offset.storage.replication.factor=3
status.storage.replication.factor=3
offset.storage.partitions=3
status.storage.partitions=3
scheduled.rebalance.max.delay.ms=1000
offset.flush.interval.ms={flush}
plugin.path={self.home}/libs/connect-file-4.1.2.jar
"""
        )
        self.start(key)
        wait(lambda: self.rest(worker=key))
        print(key, "REST ready")


def main(archive, phase):
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        with archive.open("rb") as f:
            check(
                hashlib.file_digest(f, "sha512").hexdigest()
                == runpy.run_path(str(HERE.parent / "foundations/run.py"))["SHA512"],
                "checksum",
            )
        with tarfile.open(archive) as tar:
            tar.extractall(root, filter="data")
        lab = Lab(root, root / "kafka_2.13-4.1.2")
        try:
            runpy.run_path(str(HERE / "cases.py"))[phase](lab, COURSE, check, wait)
        finally:
            lab.close()


if __name__ == "__main__":
    _, archive, phase = sys.argv
    check(phase in ("replication", "zones", "game"), "phase")
    main(Path(archive).resolve(), phase)
