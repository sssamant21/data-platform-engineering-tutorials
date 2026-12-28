"""Edition 2, 001–010. Only use review-approved lesson sources in a trusted checkout."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
COURSE = HERE.parent.parent / "edition-2"
SHA512 = ("78ac6e488b1071122f9608dfdb363f6fe50e1dbbc492347002c0398dfbf77e0d"
          "8caa5bf794c5937379721004dfe92025937d238b0faf4eb715529417fd43b491")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def offline(tmp):
    subprocess.run([sys.executable, "-I", str(COURSE / "check-foundations.py")],
                   cwd=tmp, check=True, timeout=30)
    results = {}
    for n in range(1, 11):
        name = f"{n:03}"
        path, = COURSE.glob(name + "-*.md")
        body = path.read_text(encoding="utf-8")
        item = {"sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "scope": "Worked example" if n in (1, 6) else "Inline program"}
        results[name] = item
        if n == 1:
            require("| 0 | Leader | Follower | — |" in body and
                    "| 1 | — | Leader | Follower |" in body, "placement changed")
            remaining = {p: [b for b in replicas if b != 2]
                         for p, replicas in enumerate([[1, 2], [2, 3]])}
            require(remaining == {0: [1], 1: [3]}, "placement calculation")
            item["surviving_replicas"] = remaining
        if n == 4:
            item["capacity_needed_per_second"] = 600 + 90000 // 180
            item["remaining_at_0908"] = 90000 - (900 - 600) * 180
            require("1,100" in body and "36,000" in body, "deadline answer")
        if n == 6:
            rows = [line.split("|")[1:-1] for line in body.splitlines() if line.startswith("| 0 |")]
            require(len(rows) == 3 and rows[1][2:] == rows[2][2:] and
                    [r[2].strip() for r in rows] == ["e1", "e2", "e2"], "reconciliation")
            pending = 450 * 120
            catchup = pending // (750 - 450)
            item.update(pending=pending, recovery_seconds=catchup, total_seconds=120 + catchup,
                        history_hours=24 + 2 + 1, next_position=77 + 1)
            for answer in ["54,000 records", "180 seconds", "300 seconds", "27 hours old", "commit **78**"]:
                require(answer in body, "missing worked answer " + answer)
    print(json.dumps(results, indent=2), flush=True)


def live(tmp, archive):
    import tarfile
    with archive.open("rb") as src:
        require(hashlib.file_digest(src, "sha512").hexdigest() == SHA512, "Kafka archive checksum")
    with tarfile.open(archive) as tar:
        tar.extractall(tmp, filter="data")
    home = tmp / "kafka_2.13-4.1.2"
    cp = str(home / "libs/*")
    java = ["java", "-XX:ActiveProcessorCount=2", "-Xms128m", "-Xmx384m", "-cp", cp]
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-cp", str(home / "libs/kafka-clients-4.1.2.jar"),
                    "-d", str(tmp), str(HERE / "Foundations.java"), str(HERE / "Growth.java"),
                    str(HERE / "Zones.java")], check=True, timeout=60)
    # No external bootstrap argument, inherited client configuration or reused log directories.
    sockets = [socket.socket() for _ in range(9)]
    for s in sockets:
        s.bind(("127.0.0.1", 0))
    ports = [s.getsockname()[1] for s in sockets]
    cluster = subprocess.check_output(java + ["kafka.tools.StorageTool", "random-uuid"],
                                      text=True, timeout=20).strip().splitlines()[-1]
    print("Disposable cluster", cluster, ports, flush=True)
    processes = {}

    def start(i):
        # Sockets 4–6 are the client lab listeners, 7 is deliberately unreachable.
        port_index = 8 if i == 4 else i
        conf = tmp / f"{i}.properties"
        if not conf.exists():
            role = "controller" if not i else "broker"
            listener = "CONTROLLER" if not i else "PLAINTEXT"
            listeners = f"{listener}://127.0.0.1:{ports[port_index]}"
            advertised = ""
            if 1 <= i <= 3:
                # A bound but non-listening socket models one unreachable endpoint.
                listeners += f",LAB://127.0.0.1:{ports[i+3]}"
                advertised = "advertised.listeners=" + listeners
                if i == 3:
                    advertised = advertised.rsplit(":", 1)[0] + ":" + str(ports[7])
            conf.write_text(f"""process.roles={role}
node.id={i or 100}
controller.quorum.voters=100@127.0.0.1:{ports[0]}
controller.listener.names=CONTROLLER
inter.broker.listener.name=PLAINTEXT
listener.security.protocol.map=CONTROLLER:PLAINTEXT,PLAINTEXT:PLAINTEXT,LAB:PLAINTEXT
listeners={listeners}
{advertised}
log.dirs={tmp}/data-{i}
auto.create.topics.enable=false
offsets.topic.num.partitions=3
offsets.topic.replication.factor=3
transaction.state.log.num.partitions=3
transaction.state.log.replication.factor=3
transaction.state.log.min.isr=2
group.initial.rebalance.delay.ms=0
""")
            subprocess.run(java + ["kafka.tools.StorageTool", "format", "-t", cluster, "-c", str(conf)],
                           check=True, timeout=30)
            sockets[port_index].close()
            if 1 <= i <= 3:
                sockets[i+3].close()
        with (tmp / f"node-{i}.log").open("ab") as log:
            processes[i] = subprocess.Popen(java + ["kafka.Kafka", str(conf)], stdout=log,
                                            stderr=subprocess.STDOUT, cwd=tmp)

    def stop(i):
        p = processes[i]
        p.terminate()
        try:
            p.wait(timeout=22)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()
        del processes[i]

    def phase(label):
        require(all(p.poll() is None for p in processes.values()), "node exited")
        subprocess.run(java[:-1] + [cp + os.pathsep + str(tmp), "Foundations", cluster, label,
                                    *map(str, ports[1:])], check=True, timeout=150, cwd=tmp)

    try:
        for i in range(4):
            start(i)
        phase("baseline")
        phase("growth")
        stop(2)
        phase("failover")
        stop(3)
        phase("below-minimum")
        start(2)
        start(3)
        phase("recovery")
        start(4)
        phase("zones-create")
        stop(2)
        stop(1)
        phase("zones-loss")
        start(1)
        start(2)
        phase("zones-recover")
        print("All live extensions passed", flush=True)
    except Exception:
        for log in sorted(tmp.glob("node-*.log")):
            print(log.name, log.read_text(errors="replace")[-1200:], file=sys.stderr)
        raise
    finally:
        for i in sorted(processes, reverse=True):
            stop(i)
        for s in sockets:
            s.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, help="Run live extensions with kafka_2.13-4.1.2.tgz")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="kafka-e2-") as directory:
        work = Path(directory)
        offline(work)
        if args.archive:
            live(work, args.archive)
