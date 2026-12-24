#!/usr/bin/env python3
"""Verify the served leaf at the guarded disposable endpoint, without SQL login."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import socket
import ssl
import struct
import subprocess
import sys


class NoTLS(ValueError):
    """Server explicitly declined PostgreSQL SSLRequest."""


def certificate_fingerprint(path):
    pem = Path(path).read_text(encoding="ascii")
    if not re.fullmatch(r"\s*-----BEGIN CERTIFICATE-----\s+[A-Za-z0-9+/=\s]+-----END CERTIFICATE-----\s*", pem):
        raise ValueError("Expected exactly one PEM leaf certificate")
    return hashlib.sha256(ssl.PEM_cert_to_DER_cert(pem.strip())).hexdigest()


def peer_record(cafile, expected, timeout=5, port=55432, hostname="postgresql-lab.invalid"):
    # The CLI never permits an alternate endpoint. The port argument allows
    # offline fixture tests against an ephemeral local SSLRequest responder.
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.check_hostname = True
    context.hostname_checks_common_name = False
    context.load_verify_locations(cafile=str(cafile))
    with socket.create_connection(("127.0.0.1", port), timeout=timeout) as raw:
        raw.sendall(struct.pack("!II", 8, 80877103))  # PostgreSQL SSLRequest
        response = raw.recv(1)
        if response == b"N":
            raise NoTLS("Endpoint declined PostgreSQL SSLRequest")
        if response != b"S":
            raise ValueError("Unexpected PostgreSQL SSLRequest response")
        with context.wrap_socket(raw, server_hostname=hostname) as secured:
            actual = hashlib.sha256(secured.getpeercert(binary_form=True)).hexdigest()
            return {"endpoint": f"127.0.0.1:{port}", "hostname": hostname,
                    "tls": secured.version(), "cipher": secured.cipher(),
                    "served_leaf_sha256": actual, "matches_expected": actual == expected}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cafile", required=True)
    parser.add_argument("--expect-cert", required=True)
    args = parser.parse_args()
    try:
        common = runpy.run_path(str(Path(__file__).with_name("012-hba-lab.py")))
        root = Path(os.environ.get("PG_LAB_ROOT", ""))
        common["guard"](root)
        common["check_client"](root)
        tls = root / "tls-013"
        common["owned"](tls, directory=True, mode=0o700)
        ca, leaf = Path(args.cafile), Path(args.expect_cert)
        if ca != tls / "ca.crt" or leaf not in (tls / "leaf-v1.crt", tls / "leaf-v2.crt"):
            raise ValueError("Expected known Chapter 013 CA and leaf paths")
        for path in (ca, leaf):
            common["owned"](path, mode=0o600)
        start = common["admin_start"](root)
        record = peer_record(ca, certificate_fingerprint(leaf))
        if common["admin_start"](root) != start:
            raise ValueError("Primary changed during the peer probe")
        print(json.dumps(record))
        return 0 if record["matches_expected"] else 1
    except (OSError, ValueError, UnicodeError, KeyError, subprocess.TimeoutExpired) as exc:
        print(f"TLS PROBE FAILED: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
