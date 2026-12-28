"""Offline TLS exercise. Python 3.11+, OpenSSL 3.x CLI, Linux."""
import socket
import ssl
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BOOT = "bootstrap.example.test"
BROKER = "broker-1.example.test"


def exercise(directory):
    def run(*args, expected=0):
        result = subprocess.run(["openssl", *args], cwd=directory,
                                capture_output=True, text=True, timeout=15)
        if result.returncode != expected:
            raise RuntimeError(result.stderr)
        return result.stdout + result.stderr

    def key(name):
        run("genpkey", "-algorithm", "EC", "-pkeyopt", "ec_paramgen_curve:P-256",
            "-out", name + ".key")

    for ca in ("old", "new"):
        key(ca)
        run("req", "-new", "-x509", "-key", ca + ".key", "-days", "7",
            "-subj", "/CN=Lab-" + ca, "-out", ca + ".pem",
            "-addext", "basicConstraints=critical,CA:TRUE",
            "-addext", "keyUsage=critical,keyCertSign,cRLSign")
    (directory / "both.pem").write_bytes(
        (directory / "old.pem").read_bytes() + (directory / "new.pem").read_bytes())

    for serial, (leaf, ca) in enumerate(
            [("before", "old"), ("partial", "new"), ("after", "new")], 1):
        key(leaf)
        names = "DNS:" + BOOT
        if leaf != "partial":
            names += ",DNS:" + BROKER
        (directory / "leaf.ext").write_text(
            "basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\n"
            "extendedKeyUsage=serverAuth\nsubjectAltName=" + names + "\n")
        run("req", "-new", "-key", leaf + ".key", "-subj", "/CN=Lab-server",
            "-out", "request.csr")
        run("x509", "-req", "-in", "request.csr", "-CA", ca + ".pem",
            "-CAkey", ca + ".key", "-set_serial", str(serial), "-days", "2",
            "-extfile", "leaf.ext", "-out", leaf + ".pem")

    def handshake(trust, leaf, host):
        server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        server.load_cert_chain(directory / (leaf + ".pem"), directory / (leaf + ".key"))
        client = ssl.create_default_context(cafile=str(directory / (trust + ".pem")))
        client.hostname_checks_common_name = False
        a, b = socket.socketpair()
        with a, b:
            a.settimeout(5)
            b.settimeout(5)

            def serve():
                with server.wrap_socket(a, server_side=True) as channel:
                    channel.sendall(b"K")

            with ThreadPoolExecutor(max_workers=1) as pool:
                task = pool.submit(serve)
                try:
                    with client.wrap_socket(b, server_hostname=host) as channel:
                        if channel.recv(1) != b"K":
                            raise RuntimeError("Missing test byte")
                except ssl.SSLCertVerificationError as error:
                    return error.verify_code
                task.result()
                return 0

    cases = [
        ("old", "before", BROKER, 0),
        ("old", "after", BROKER, 20),
        ("both", "before", BROKER, 0),
        ("both", "partial", BOOT, 0),
        ("both", "partial", BROKER, 62),
        ("both", "after", BOOT, 0),
        ("both", "after", BROKER, 0),
        ("new", "after", BROKER, 0),
        ("new", "before", BROKER, 20),
    ]
    for trust, leaf, host, expected in cases:
        actual = handshake(trust, leaf, host)
        if actual != expected:
            raise RuntimeError((trust, leaf, host, expected, actual))
        print(trust, leaf, host, {0: "accepted", 20: "untrusted", 62: "wrong-name"}[actual])

    for purpose, error in [("sslserver", None), ("sslclient", "error 26 ")]:
        output = run("verify", "-trusted", "new.pem", "-purpose", purpose,
                     "-verify_hostname", BROKER, "after.pem", expected=2 if error else 0)
        if error and error not in output:
            raise RuntimeError(output)
        print(purpose, "rejected" if error else "accepted")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="kafka-tls-") as temp:
        exercise(Path(temp))
