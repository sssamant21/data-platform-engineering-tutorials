"""Disposable Kafka administration lab, run in a trusted checkout on isolated Linux."""

from pathlib import Path
import hashlib
import os
import re
import runpy
import socket
import subprocess
import sys
import tarfile
import tempfile
import time

from confluent_kafka import KafkaException
from confluent_kafka.admin import AdminClient

HERE = Path(__file__).resolve().parent
COURSE = HERE.parents[1] / "edition-2"
OLD, NEW = "4.1.2", "4.2.0"
DIGEST = "16ce46e590ba915f01b720ea514445e49c88bf129cf4ceab88878b122d54ef24f0dedb88d0eb178957f58057a6c6a9adbea8b8059307585daea13129b85ba1d8"


def check(ok, message):
    if not ok:
        raise RuntimeError(message)


def wait(fn, seconds=90):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        if fn():
            return
        time.sleep(0.5)
    raise TimeoutError(fn)


class Lab:
    def __init__(self, root, homes):
        self.root, self.homes = root, homes
        root.mkdir()
        self.nodes = {}
        self.sockets = {i: socket.socket() for i in [101, 102, 103, 10, 11, 12]}
        for s in self.sockets.values():
            s.bind(("127.0.0.1", 0))
        self.addr = {
            i: f"127.0.0.1:{s.getsockname()[1]}" for i, s in self.sockets.items()
        }
        self.seed = self.addr[11]
        self.cfg = {
            "bootstrap.servers": ",".join(self.addr[i] for i in (11, 10, 12)),
            "log_level": 0,
        }
        self.java = [
            "java",
            "-XX:ActiveProcessorCount=2",
            "-XX:+UseSerialGC",
            "-Xms48m",
            "-Xmx192m",
            "-cp",
        ]
        self.tool = self.java + [str(homes[OLD] / "libs/*"), "kafka.tools.StorageTool"]
        self.cid = (
            subprocess.check_output(
                self.tool + ["random-uuid"], cwd=root, text=True, timeout=30
            )
            .strip()
            .splitlines()[-1]
        )
        self.props = root / "client file.properties"
        self.props.write_text("security.protocol=PLAINTEXT\n")
        self.env = {
            "PATH": os.environ["PATH"],
            "TMPDIR": str(root),
            "BOOTSTRAP": self.seed,
            "CLIENT_CONFIG": str(self.props),
            "LAB_BOOTSTRAP": self.seed,
            "REVIEWER_CONFIG": str(self.props),
            "BROKER_ID": "11",
            "OFFSET_REVIEW": str(COURSE / "offset-review.py"),
            "KAFKA_HEAP_OPTS": "-Xms32m -Xmx192m",
            "KAFKA_OPTS": "-XX:ActiveProcessorCount=2",
        }

    def start(self, i, version=OLD):
        check(i not in self.nodes, "already running")
        conf = self.root / f"{i}.properties"
        if not conf.exists():
            check(version == OLD, "unexpected format")
            votes = ",".join(f"{j}@{self.addr[j]}" for j in (101, 102, 103))
            conf.write_text(f"""node.id={i}
process.roles={'broker' if i<100 else 'controller'}
controller.quorum.voters={votes}
controller.listener.names=CONTROLLER
inter.broker.listener.name=PLAINTEXT
listener.security.protocol.map=CONTROLLER:PLAINTEXT,PLAINTEXT:PLAINTEXT
listeners={'PLAINTEXT' if i<100 else 'CONTROLLER'}://{self.addr[i]}
log.dirs={self.root}/data-{i}
auto.create.topics.enable=false
offsets.topic.num.partitions=3
offsets.topic.replication.factor=3
transaction.state.log.num.partitions=3
transaction.state.log.replication.factor=3
transaction.state.log.min.isr=2
group.initial.rebalance.delay.ms=0
log.cleaner.dedupe.buffer.size=16777216
""" + ("num.io.threads=8\n" if i in (10, 11) else ""))
            subprocess.run(
                self.tool
                + [
                    "format",
                    "-t",
                    self.cid,
                    "-c",
                    conf,
                    "--release-version",
                    "4.1-IV1",
                ],
                check=True,
                cwd=self.root,
                timeout=45,
                stdout=subprocess.DEVNULL,
            )
        self.sockets[i].close()
        with (self.root / f"{i}-{version}.log").open("a") as f:
            self.nodes[i] = subprocess.Popen(
                self.java + [str(self.homes[version] / "libs/*"), "kafka.Kafka", conf],
                stdout=f,
                stderr=f,
                cwd=self.root,
            )

    def stop(self, i):
        p = self.nodes[i]
        check(p.poll() is None, "process exited early")
        p.terminate()
        check(p.wait(45) in (0, 143, -15), "shutdown")
        del self.nodes[i]

    def ready(self):
        for i, p in self.nodes.items():
            check(p.poll() is None, f"node {i} stopped")
        try:
            m = self.admin.list_topics(timeout=3)
            return m.cluster_id == self.cid and set(m.brokers) == {10, 11, 12}
        except KafkaException:
            return False

    def cli(self, args, version=OLD):
        r = subprocess.run(
            args,
            cwd=self.homes[version],
            env=self.env,
            text=True,
            capture_output=True,
            timeout=180,
        )
        check(r.returncode == 0, (r.stderr[-500:], r.stdout[-600:]))
        return r.stdout

    def lesson(self, n, version=OLD):
        body = next(COURSE.glob(f"{n:03}-*md")).read_text()
        commands = [
            s
            for s in re.findall(r"```bash\n(.*?)```", body, re.S)
            if "bin/kafka-" in s or "OFFSET_REVIEW" in s
        ]
        check(commands, n)
        return self.cli(["bash", "-c", "\n".join(commands)], version)

    def boot(self):
        for i in self.addr:
            self.start(i)
        self.admin = AdminClient(self.cfg)
        wait(self.ready)
        print("Registered three brokers in", self.root.name)

    def close(self):
        for p in self.nodes.values():
            p.kill()
        for p in self.nodes.values():
            p.wait(20)
        for s in self.sockets.values():
            s.close()


def main(root, archives, phases):
    homes = {}
    baseline = runpy.run_path(str(HERE.parent / "foundations/run.py"))["SHA512"]
    if phases == ("backup", "restore"):
        check(len(archives) == 1, "--restore-only requires just the 4.1.2 archive")
        print("4.1.2 administration and logical restore only. No rolling upgrade.")
    else:
        check(len(archives) == 2, "expected 4.1.2 and 4.2.0 archives")
    for archive, version, digest in zip(archives, [OLD, NEW], [baseline, DIGEST]):
        with archive.open("rb") as f:
            check(
                hashlib.file_digest(f, "sha512").hexdigest() == digest,
                "checksum mismatch",
            )
        with tarfile.open(archive) as tar:
            tar.extractall(root, filter="data")
        homes[version] = root / f"kafka_2.13-{version}"
    source_ids = None
    for name in phases:
        lab = Lab(root / name, homes)
        try:
            lab.boot()
            phase = runpy.run_path(str(HERE / "checks.py"))[name]
            if name == "restore":
                phase(lab, COURSE, check, wait, source_ids)
            else:
                source_ids = phase(lab, COURSE, check, wait)
        finally:
            lab.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        paths = sys.argv[1:]
        phases = ("source", "restore")
        if paths[:1] == ["--canary"]:
            paths = paths[1:]
            phases = ("canary",)
        elif paths[:1] == ["--restore-only"]:
            paths = paths[1:]
            phases = ("backup", "restore")
        main(Path(directory), [Path(p).resolve() for p in paths], phases)
