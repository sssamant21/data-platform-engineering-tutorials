"""Linux-only disposable cluster. No external endpoints or credentials accepted."""
import hashlib
import os
from pathlib import Path
import runpy
import secrets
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


def check(ok, why):
    if not ok:
        raise RuntimeError(why)


def wait(fn, seconds=65):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        if fn():
            return
        time.sleep(.5)
    raise TimeoutError(fn)


def cluster(root, archive, scenario=None):
    with archive.open("rb") as f:
        check(hashlib.file_digest(f, "sha512").hexdigest() ==
              runpy.run_path(str(HERE.parent / "foundations/run.py"))["SHA512"], "archive")
    with tarfile.open(archive) as tar:
        tar.extractall(root, filter="data")
    home = root / "kafka_2.13-4.1.2"
    java = ["java", "-XX:ActiveProcessorCount=2", "-Xms64m", "-Xmx256m", "-cp", str(home / "libs/*")]
    tool = java + ["kafka.tools.StorageTool"]
    cid = subprocess.check_output(tool + ["random-uuid"], text=True, cwd=root, timeout=30).strip().splitlines()[-1]
    password = secrets.token_hex(20)
    cert = root / "server.pem"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                    "-subj", "/CN=lab", "-addext", "subjectAltName=IP:127.0.0.1",
                    "-addext", "extendedKeyUsage=serverAuth,clientAuth", "-keyout", "key.pem", "-out", cert],
                   cwd=root, capture_output=True, timeout=20, check=True)
    subprocess.run(["openssl", "pkcs12", "-export", "-inkey", "key.pem", "-in", cert,
                    "-out", "server.p12", "-passout", "stdin"], input=password+"\n", text=True,
                   cwd=root, check=True, timeout=20)
    tls = f"""ssl.keystore.location={root}/server.p12
ssl.keystore.type=PKCS12
ssl.keystore.password={password}
ssl.key.password={password}
ssl.truststore.location={cert}
ssl.truststore.type=PEM
"""
    (root / "reviewer.properties").write_text("security.protocol=SSL\n" + tls)
    socks = {i: socket.socket() for i in [100, *range(10, 16), *range(20, 26)]}
    for s in socks.values():
        s.bind(("127.0.0.1", 0))
    addr = {i: f"127.0.0.1:{s.getsockname()[1]}" for i, s in socks.items()}
    procs = {}

    def start(i):
        check(i not in procs, "already started")
        path = root / f"{i}.properties"
        if not path.exists():
            listener = f"CONTROLLER://{addr[100]}" if i == 100 else f"INTERNAL://{addr[i]},CLIENT://{addr[i+10]}"
            path.write_text(f"""node.id={i}
process.roles={'controller' if i == 100 else 'broker'}
controller.quorum.voters=100@{addr[100]}
controller.listener.names=CONTROLLER
inter.broker.listener.name=INTERNAL
listener.security.protocol.map=CONTROLLER:SSL,INTERNAL:SSL,CLIENT:SASL_SSL
listeners={listener}
log.dirs={root}/data-{i}
authorizer.class.name=org.apache.kafka.metadata.authorizer.StandardAuthorizer
super.users=User:CN=lab
allow.everyone.if.no.acl.found=false
auto.create.topics.enable=false
offsets.topic.replication.factor=3
offsets.topic.num.partitions=3
group.initial.rebalance.delay.ms=0
ssl.client.auth=required
listener.name.client.ssl.client.auth=none
{tls}
""")
            if i != 100:
                with path.open("a") as f:
                    f.write(f"""broker.rack={dict(zip(range(10,16),'ABCBCA'))[i]}
sasl.enabled.mechanisms=SCRAM-SHA-512
listener.name.client.scram-sha-512.sasl.jaas.config=org.apache.kafka.common.security.scram.ScramLoginModule required;
""")
            subprocess.run(tool + ["format", "-t", cid, "-c", path], cwd=root,
                           stdout=subprocess.DEVNULL, timeout=35, check=True)
        socks[i].close()
        if i != 100:
            socks[i+10].close()
        with (root / f"{i}.log").open("a") as log:
            procs[i] = subprocess.Popen(java + ["kafka.Kafka", path], cwd=root, stdout=log, stderr=log)

    def stop(i):
        p = procs.pop(i)
        check(p.poll() is None, "unexpected exit")
        p.kill()
        p.wait(15)

    try:
        for i in [100, 10, 11, 12, 13, 14]:
            start(i)
        cfg = {"bootstrap.servers": addr[11], "log_level": 0, "security.protocol": "ssl",
               "ssl.ca.location": str(cert), "ssl.certificate.location": str(cert),
               "ssl.key.location": str(root / "key.pem")}
        admin = AdminClient(cfg)

        def registered(n):
            try:
                info = admin.list_topics(timeout=2)
                return info.cluster_id == cid and set(info.brokers) == set(range(10, 10+n))
            except KafkaException:
                return False
        wait(lambda: registered(5))
        print("Five brokers registered")
        (scenario or exercise)(root, home, addr, cfg, admin, registered, start, stop, java)
    finally:
        for p in procs.values():
            p.kill()
        for p in procs.values():
            p.wait(20)
        for s in socks.values():
            s.close()


def exercise(root, home, addr, cfg, admin, registered, start, stop, java):
    cases = runpy.run_path(str(HERE / "cases.py"))
    for phase in ("move", "access", "privacy", "benchmark"):
        cases[phase](root, home, addr, cfg, admin, registered, start, stop, java, COURSE)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d:
        cluster(Path(d), Path(sys.argv[1]).resolve())
