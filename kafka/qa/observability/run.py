"""Private Linux runtime fixture. Run from a trusted checkout on a disposable host."""
from contextlib import ExitStack
import hashlib
from pathlib import Path
import runpy
import socket
import subprocess
import sys
import tarfile
import tempfile
import time

from confluent_kafka.admin import AdminClient
from confluent_kafka import KafkaException

HERE = Path(__file__).resolve().parent
COURSE = HERE.parents[1] / "edition-2"
CONTROLLERS = [101, 102, 103]
BROKERS = list(range(10, 16))


def check(ok, msg):
    if not ok:
        raise RuntimeError(msg)


def wait(fn, seconds=90):
    end = time.monotonic()+seconds
    while time.monotonic() < end:
        if fn():
            return
        time.sleep(.5)
    raise TimeoutError(fn)


class Lab:
    def __init__(self, root, archive, agent, grafana):
        self.root, self.agent, self.grafana = root, agent, grafana
        self.stack = ExitStack()
        self.nodes = {}
        self.brokers, self.controllers = BROKERS, CONTROLLERS
        self.booked = set()
        self.addr = {i: self.port() for i in CONTROLLERS+BROKERS}
        self.jmx = {i: self.port() for i in self.addr}
        self.prom, self.graf, self.app = self.port(), self.port(), self.port()
        for path, alg, expected in [
                (archive, "sha512", runpy.run_path(str(HERE.parent / "foundations/run.py"))["SHA512"]),
                (agent, "sha256", "7d61f737fd661610ccc14aea79764faa1ea94a340cbc8f0029b3d2edea3d80c1")]:
            with path.open("rb") as f:
                check(hashlib.file_digest(f, alg).hexdigest()==expected, "checksum mismatch")
        with tarfile.open(archive) as tar:
            tar.extractall(root, filter="data")
        self.home = root / "kafka_2.13-4.1.2"
        self.java = ["java", "-XX:ActiveProcessorCount=2", "-Xms48m", "-Xmx256m", "-XX:+UseSerialGC",
                     "-cp", str(self.home / "libs/*")]
        self.tool = self.java + ["kafka.tools.StorageTool"]
        self.cid = subprocess.check_output(self.tool+["random-uuid"], cwd=root, text=True,
                                           timeout=30).strip().splitlines()[-1]
        self.cfg = {"bootstrap.servers":self.addr[10], "log_level":0}

    def port(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        if port in self.booked:
            return self.port()
        self.booked.add(port)
        return f"127.0.0.1:{port}"

    def spawn(self, name, cmd, env=None, cwd=None):
        with (self.root / (name+".log")).open("ab") as log:
            proc = subprocess.Popen(cmd, cwd=cwd or self.root, stdout=log, stderr=log, env=env)
        self.stack.callback(self.finish, proc)
        return proc

    @staticmethod
    def finish(proc):
        if proc.poll() is None:
            proc.kill()
        proc.wait(timeout=20)

    def start(self, i):
        check(i not in self.nodes, "node already started")
        votes = ",".join(f"{k}@{self.addr[k]}" for k in CONTROLLERS)
        conf = self.root / f"{i}.properties"
        broker = i in BROKERS
        conf.write_text(f"""node.id={i}
process.roles={'broker' if broker else 'controller'}
controller.quorum.voters={votes}
controller.listener.names=CONTROLLER
inter.broker.listener.name=PLAINTEXT
listener.security.protocol.map=CONTROLLER:PLAINTEXT,PLAINTEXT:PLAINTEXT
listeners={'PLAINTEXT' if broker else 'CONTROLLER'}://{self.addr[i]}
log.dirs={self.root}/data-{i}
auto.create.topics.enable=false
log.cleaner.dedupe.buffer.size=16777216
offsets.topic.num.partitions=3
offsets.topic.replication.factor=3
group.initial.rebalance.delay.ms=0
""")
        subprocess.run(self.tool+["format","-t",self.cid,"-c",conf], cwd=self.root,
                       check=True, stdout=subprocess.DEVNULL, timeout=60)
        agent = f"-javaagent:{self.agent}={self.jmx[i]}:{HERE}/exporter.yml"
        self.nodes[i] = self.spawn(str(i), self.java+[agent, "kafka.Kafka",conf])

    def ready(self):
        for i, p in self.nodes.items():
            check(p.poll() is None, f"node {i} stopped")
        try:
            info = self.admin.list_topics(timeout=2)
            return info.cluster_id == self.cid and set(info.brokers) == set(BROKERS)
        except KafkaException:
            return False

    def execute(self):
        with self.stack:
            for i in self.addr:
                self.start(i)
            self.admin = AdminClient(self.cfg)
            wait(self.ready)
            print("registered",len(BROKERS),"brokers")
            runpy.run_path(str(HERE / "observe.py"))["exercise"](self, COURSE, check, wait)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        Lab(Path(directory), *(Path(s).resolve() for s in sys.argv[1:])).execute()
