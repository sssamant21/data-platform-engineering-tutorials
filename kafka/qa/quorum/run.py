"""Run only against a fresh, isolated Kafka distribution in a trusted checkout."""
import base64
import hashlib
import os
from pathlib import Path
import runpy
import socket
import subprocess
import sys
import tarfile
import tempfile

HERE = Path(__file__).resolve().parent
COURSE = HERE.parents[1] / "edition-2"
VOTERS = (101, 102, 103)
NODES = (*VOTERS, 104, 201, 202, 203)


def check(ok, message):
    if not ok:
        raise RuntimeError(message)


def uid():
    return base64.urlsafe_b64encode(os.urandom(16)).decode().rstrip("=")


def run(root, archive):
    with archive.open("rb") as f:
        check(hashlib.file_digest(f, "sha512").hexdigest() ==
              runpy.run_path(str(HERE.parent / "foundations/run.py"))["SHA512"], "archive mismatch")
    with tarfile.open(archive) as tar:
        tar.extractall(root, filter="data")
    home = root / "kafka_2.13-4.1.2"
    java = ["java", "-XX:ActiveProcessorCount=2", "-Xms64m", "-Xmx256m", "-cp", str(home / "libs/*")]
    sockets = {i: socket.socket() for i in NODES}
    for s in sockets.values():
        s.bind(("127.0.0.1", 0))
    addr = {i: f"127.0.0.1:{s.getsockname()[1]}" for i, s in sockets.items()}
    cid = uid()
    initial = ",".join(f"{i}@{addr[i]}:{uid()}" for i in VOTERS)
    seeds = ",".join(addr[i] for i in VOTERS)
    processes = {}

    def start(i):
        check(i not in processes, "already running")
        config = root / f"{i}.properties"
        if not config.exists():
            config.write_text(f"""node.id={i}
process.roles={'controller' if i < 200 else 'broker'}
controller.quorum.bootstrap.servers={seeds}
controller.listener.names=CONTROLLER
inter.broker.listener.name=PLAINTEXT
listener.security.protocol.map=CONTROLLER:PLAINTEXT,PLAINTEXT:PLAINTEXT
listeners={'CONTROLLER' if i < 200 else 'PLAINTEXT'}://{addr[i]}
log.dirs={root}/data-{i}
metadata.log.max.record.bytes.between.snapshots=1024
metadata.log.max.snapshot.interval.ms=4000
auto.create.topics.enable=false
""")
            flags = ["--initial-controllers", initial] if i in VOTERS else ["--no-initial-controllers"]
            subprocess.run(java + ["kafka.tools.StorageTool", "format", "-t", cid, "-c", config,
                                   "--feature", "kraft.version=1", *flags],
                           cwd=root, check=True, timeout=40, stdout=subprocess.DEVNULL)
        sockets[i].close()
        with (root / f"{i}.log").open("a") as log:
            processes[i] = subprocess.Popen(java + ["kafka.Kafka", str(config)], cwd=root,
                                            stdout=log, stderr=log)

    def stop(i):
        proc = processes.pop(i)
        check(proc.poll() is None, f"{i} exited prematurely")
        proc.kill()
        proc.wait(15)

    try:
        for i in NODES:
            start(i)
        print("Nodes started", flush=True)
        runpy.run_path(str(HERE / "checks.py"))["exercise"](root, home, addr, cid, start, stop, COURSE)
    except Exception:
        for i, proc in processes.items():
            if proc.poll() is not None:
                print((root / f"{i}.log").read_text()[-600:], file=sys.stderr)
        raise
    finally:
        for proc in processes.values():
            proc.kill()
        for proc in processes.values():
            proc.wait(15)
        for s in sockets.values():
            s.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        run(Path(tmp), Path(sys.argv[1]).resolve())
