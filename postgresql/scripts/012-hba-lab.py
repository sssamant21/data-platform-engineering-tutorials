#!/usr/bin/env python3
"""Disposable PG18 HBA staging, guarded SQL and classified connection probes."""
import argparse
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import stat
import subprocess
import sys
import tempfile
import time

BASELINE = (
    "local all all scram-sha-256\n"
    "host all all 127.0.0.1/32 scram-sha-256\n"
    "host replication lab_repl 127.0.0.1/32 scram-sha-256\n"
).encode()
STATES = {
    "original": BASELINE,
    "reject": b"# Chapter 012: narrow deliberate rejection\n"
              b"hostnossl ops_lab lab_app 127.0.0.1/32 reject\n" + BASELINE,
    "malformed": b"# Chapter 012: deliberately invalid lab-only method\n"
                 b"hostnossl ops_lab lab_app 127.0.0.1/32 not_an_auth_method\n" + BASELINE,
}
SECRET_FILES = ("empty.pgpass", "wrong.pgpass", "socket.pgpass")
MAX_FILE = 65536


def owned(path, directory=False, mode=None):
    st = path.lstat()
    valid = stat.S_ISDIR(st.st_mode) if directory else (
        stat.S_ISREG(st.st_mode) and st.st_nlink == 1)
    if not valid or st.st_uid != os.geteuid() or (
            mode is not None and stat.S_IMODE(st.st_mode) != mode):
        raise ValueError(f"Unexpected ownership, type, link count or mode: {path}")
    return st


def read_owned(path, mode=0o600, limit=MAX_FILE):
    before = owned(path, mode=mode)
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
        st = os.fstat(f.fileno())
        if (st.st_dev, st.st_ino) != (before.st_dev, before.st_ino):
            raise ValueError(f"File changed during open: {path}")
        data = f.read(limit + 1)
        if len(data) > limit:
            raise ValueError(f"File exceeds expected size: {path}")
        return data


def current_state(content):
    for name, data in STATES.items():
        if content == data:
            return name
    raise ValueError("HBA differs from known states; refuse to overwrite unknown edits")


def replace_known(path, content):
    before = read_owned(path)
    current_state(before)
    old = owned(path, mode=0o600)
    fd, temporary = tempfile.mkstemp(prefix=".chapter012-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            os.fchmod(handle.fileno(), 0o600)
            os.fchown(handle.fileno(), -1, old.st_gid)
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        # Last-moment check; this is not a concurrency lock shared with other writers.
        now = owned(path, mode=0o600)
        if (now.st_dev, now.st_ino) != (old.st_dev, old.st_ino) or read_owned(path) != before:
            raise ValueError("HBA changed during staging")
        os.replace(temporary, path)
        directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def private_write(path, content):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as f:
        os.fchmod(f.fileno(), 0o600)
        f.write(content)
        f.flush()
        os.fsync(f.fileno())


def guard(root):
    if os.geteuid() == 0:
        raise ValueError("Use the non-root Chapter 004 lab OS account")
    if not re.fullmatch(r"/tmp/postgresql-dbre-lab\.[A-Za-z0-9]+", str(root)):
        raise ValueError("Unexpected disposable lab path")
    owned(root, directory=True, mode=0o700)
    if root.resolve(strict=True) != root:
        raise ValueError("Unexpected canonical lab path")
    if read_owned(root / "LAB_MARKER").strip() != b"postgresql18-dbre-sre-disposable":
        raise ValueError("Missing or incorrect disposable lab marker")
    primary = root / "primary"
    owned(primary, directory=True, mode=0o700)
    if read_owned(primary / "PG_VERSION").strip() != b"18":
        raise ValueError("Expected PostgreSQL 18 lab data directory")
    for name in ("standby.signal", "recovery.signal"):
        if os.path.lexists(primary / name):
            raise ValueError("Unexpected recovery signal in primary directory")
    hba = primary / "pg_hba.conf"
    owned(hba, mode=0o600)
    return hba, root / "evidence-012"


def app_password(root):
    data = read_owned(root / "credentials.pgpass").decode("ascii")
    matches = []
    for line in data.splitlines():
        fields = line.split(":")
        if fields[:4] == ["127.0.0.1", "55432", "*", "lab_app"] and len(fields) == 5:
            matches.append(fields[4])
    if len(matches) != 1 or not re.fullmatch(r"[0-9a-f]{48}", matches[0]):
        raise ValueError("Unexpected Chapter 004 app credential structure")
    return matches[0]


def verified_evidence(evidence):
    owned(evidence, directory=True, mode=0o700)
    if read_owned(evidence / "original-pg_hba.conf") != BASELINE:
        raise ValueError("Original backup differs from known baseline")


def env_for(passfile):
    # No ambient libpq service, password, options, port, hostaddr or TLS settings.
    return {"PATH": os.environ["PATH"], "HOME": os.environ["HOME"], "LC_ALL": "C",
            "PGPASSFILE": str(passfile), "PGCONNECT_TIMEOUT": "3",
            "PGREQUIREAUTH": "scram-sha-256", "PGSSLMODE": "disable",
            "PGGSSENCMODE": "disable", "PGAPPNAME": "chapter012",
            "PGOPTIONS": "-c search_path=pg_catalog -c statement_timeout=5s -c lock_timeout=1s",
            "PGCLIENTENCODING": "UTF8"}


def check_client(root, tool="psql"):
    p = subprocess.run([tool, "--version"], env=env_for(root / "credentials.pgpass"),
                       capture_output=True, text=True, timeout=3)
    if p.returncode or not re.search(r"\(PostgreSQL\)\s+18(?:\.|\s|$)", p.stdout):
        raise ValueError(f"Use PostgreSQL 18 {tool}")


def predicate(root, login, socket=False, start=None):
    # root is already checked to be a simple canonical path; all other literals
    # are fixed or a validated decimal epoch from the authenticated admin probe.
    addr = ("inet_server_addr() IS NULL AND inet_client_addr() IS NULL "
            "AND inet_server_port() IS NULL") if socket else (
        "host(inet_server_addr())='127.0.0.1' AND host(inet_client_addr())='127.0.0.1' "
        "AND inet_server_port()=55432")
    common = (f"current_database()='ops_lab' AND current_user='{login}' "
              f"AND session_user='{login}' AND NOT pg_is_in_recovery() "
              f"AND current_setting('server_version_num')::int / 10000=18 AND {addr}")
    if login == "lab_admin":
        return (common + f" AND current_setting('data_directory')='{root}/primary'"
                f" AND current_setting('hba_file')='{root}/primary/pg_hba.conf'")
    if not start or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", start):
        raise ValueError("Missing verified primary start identity")
    return common + f" AND extract(epoch FROM pg_postmaster_start_time())::text='{start}'"


def args_for(root, login, socket=False):
    host = str(root / "socket") if socket else "127.0.0.1"
    return ["psql", "-X", "-w", "-qAt", "-v", "ON_ERROR_STOP=1", "-v",
            "VERBOSITY=verbose", "-h", host, "-p", "55432", "-U", login, "-d", "ops_lab"]


def admin_start(root, timeout=6):
    credentials = root / "credentials.pgpass"
    owned(credentials, mode=0o600)
    sql = ("SELECT extract(epoch FROM pg_postmaster_start_time())::text WHERE "
           + predicate(root, "lab_admin") + ";")
    p = subprocess.run(args_for(root, "lab_admin") + ["-c", sql],
                       env=env_for(credentials), capture_output=True, text=True, timeout=timeout)
    start = p.stdout.strip()
    if p.returncode or p.stderr.strip() or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", start):
        # Do not echo arbitrary captured diagnostics from failed guard.
        raise ValueError("Could not verify authenticated primary and HBA path")
    return start


def admin_value(root, expression, start, timeout=6):
    credentials = root / "credentials.pgpass"
    owned(credentials, mode=0o600)
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", start):
        raise ValueError("Invalid primary start identity")
    sql = ("SELECT " + expression + " WHERE " + predicate(root, "lab_admin")
           + f" AND extract(epoch FROM pg_postmaster_start_time())::text='{start}';")
    p = subprocess.run(args_for(root, "lab_admin") + ["-c", sql],
                       env=env_for(credentials), capture_output=True, text=True, timeout=timeout)
    if p.returncode or p.stderr.strip() or not p.stdout.strip():
        raise ValueError("Verified administrator operation failed")
    return p.stdout.strip()


def signal_reload(root):
    check_client(root)
    start = admin_start(root)
    expression = "extract(epoch FROM pg_conf_load_time())::text"
    old = admin_value(root, expression, start)
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", old):
        raise ValueError("Unexpected configuration load timestamp")
    if admin_value(root, "pg_reload_conf()", start) != "t":
        raise ValueError("Reload signal was not delivered")
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        now = admin_value(root, expression, start, max(0.01, min(6, deadline-time.monotonic())))
        if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", now):
            raise ValueError("Unexpected configuration load timestamp")
        if Decimal(now) > Decimal(old):
            if admin_start(root) != start:
                raise ValueError("Primary changed during reload")
            print(f"Reload signal delivered; fresh configuration-load epoch advanced {old} -> {now}")
            print("Not proof of accepted HBA; verify disk, new log evidence and fresh probes.")
            return
        time.sleep(0.2)
    raise ValueError("No advance of configuration-load timestamp in fresh admin session")


def probe_file(root, evidence, name):
    verified_evidence(evidence)
    path = evidence / name
    raw = read_owned(path)
    actual = app_password(root)
    if name == "empty.pgpass":
        if raw:
            raise ValueError("Empty probe credential file is nonempty")
    elif name == "wrong.pgpass":
        m = re.fullmatch(rb"127\.0\.0\.1:55432:ops_lab:lab_app:([0-9a-f]{48})\n", raw)
        if not m or m[1].decode() == actual:
            raise ValueError("Wrong probe is not an isolated incorrect credential")
    elif name == "socket.pgpass":
        if raw != f"{root / 'socket'}:55432:ops_lab:lab_app:{actual}\n".encode():
            raise ValueError("Socket credential does not match Chapter 004 fixture")
        owned(root / "socket", directory=True)
    else:
        raise ValueError("Unexpected credential probe")
    return path


def session(root, evidence, action):
    check_client(root)
    login = "lab_admin" if action == "admin" else "lab_app"
    socket = action == "socket"
    passfile = probe_file(root, evidence, "socket.pgpass") if socket else root / "credentials.pgpass"
    owned(passfile, mode=0o600)
    start = None if login == "lab_admin" else admin_start(root)
    sql = "SELECT 1 / CASE WHEN " + predicate(root, login, socket, start) + " THEN 1 ELSE 0 END;"
    # -c guard and -f - execute in the very same authenticated session.
    return subprocess.run(args_for(root, login, socket) + ["-c", sql, "-f", "-"],
                          env=env_for(passfile)).returncode


def classify(p, wrong_file=None):
    """Exact lab diagnostics, not a universal localized error classifier."""
    if p.returncode == 0 and p.stdout.strip() == "1" and not p.stderr.strip():
        return "accepted"
    if p.returncode != 2 or p.stdout.strip():
        return "unexpected"
    lines = [line.strip() for line in p.stderr.splitlines() if line.strip()]
    # libpq can append the password source to a failed password exchange.
    # Bind that detail to the already verified negative fixture only.
    if len(lines) == 2 and wrong_file is not None and lines[1] == f'password retrieved from file "{wrong_file}"':
        lines.pop()
        if not lines[0].endswith('password authentication failed for user "lab_app"'):
            return "unexpected"
    # Require a single diagnostic from the fixed IPv4 endpoint.
    if len(lines) != 1 or not lines[0].startswith('psql: error: connection to server at "127.0.0.1", port 55432 failed:'):
        return "unexpected"
    error = lines[0].split("port 55432 failed:", 1)[1].strip()
    # Match the specific failure reason within that one connection diagnostic.
    if re.fullmatch(r"fe_sendauth: no password supplied\s*$", error):
        return "missing"
    if re.fullmatch(r'FATAL:\s+password authentication failed for user "lab_app"\s*$', error):
        return "wrong"
    if re.fullmatch(r'FATAL:\s+pg_hba\.conf rejects connection for host "127\.0\.0\.1", '
                 r'user "lab_app", database "ops_lab", no encryption\s*$', error):
        return "rejected"
    return "unexpected"


def connection_probe(root, evidence, action):
    check_client(root)
    name = {"empty": "empty.pgpass", "wrong": "wrong.pgpass"}.get(action)
    passfile = probe_file(root, evidence, name) if name else root / "credentials.pgpass"
    owned(passfile, mode=0o600)
    # Bracket each attempt with authenticated primary/HBA path checks.
    deadline = time.monotonic() + 15
    goal = {"empty": "missing", "wrong": "wrong",
            "wait-reject": "rejected", "wait-allow": "accepted"}[action]
    waiting = action.startswith("wait-")
    while True:
        remaining = lambda: max(0.01, min(6.0, deadline - time.monotonic()))
        start = admin_start(root, remaining())
        sql = "SELECT 1 / CASE WHEN " + predicate(root, "lab_app", start=start) + " THEN 1 ELSE 0 END;"
        p = subprocess.run(args_for(root, "lab_app") + ["-c", sql], env=env_for(passfile),
                           capture_output=True, text=True, timeout=remaining())
        if admin_start(root, remaining()) != start:
            raise ValueError("Primary restarted during the connection probe")
        observed = classify(p, passfile if action == "wrong" else None)
        print(f"probe={action} observed={observed} exit={p.returncode}", flush=True)
        if observed == goal:
            if p.stderr:
                print(p.stderr, file=sys.stderr, end="")
            return
        transitional = ((goal == "rejected" and observed == "accepted") or
                        (goal == "accepted" and observed == "rejected"))
        if not waiting or not transitional or time.monotonic() >= deadline:
            # Unrecognized errors are sanitized before sharing; they are never a pass.
            raise ValueError(f"Expected {goal}; observed {observed}; inspect protected logs")
        time.sleep(min(0.3, max(0, deadline-time.monotonic())))


def readiness(root):
    check_client(root, "pg_isready")
    start = admin_start(root)
    p = subprocess.run(["pg_isready", "-h", "127.0.0.1", "-p", "55432",
                        "-U", "lab_app", "-d", "ops_lab", "-t", "3"],
                       env=env_for(root / "credentials.pgpass"),
                       capture_output=True, text=True, timeout=5)
    if admin_start(root) != start or p.returncode != 0:
        raise ValueError("Expected readiness of the same verified primary")
    print(p.stdout.strip() + " (readiness only, not successful authentication)")


def log_path(root):
    owned(root / "logs", directory=True)
    log = root / "logs/primary.log"
    owned(log, mode=0o600)
    return log


def mark_log(root, evidence):
    log = log_path(root)
    start = admin_start(root)
    st = owned(log, mode=0o600)
    receipt = {"dev": st.st_dev, "inode": st.st_ino, "offset": st.st_size, "start": start}
    private_write(evidence / "malformed-log-cursor.json", json.dumps(receipt).encode())
    print("Recorded primary log cursor; subsequent evidence must be newly appended")


def wait_malformed(root, evidence, hba):
    mark = json.loads(read_owned(evidence / "malformed-log-cursor.json"))
    if admin_start(root) != mark["start"]:
        raise ValueError("Primary changed after log cursor")
    log = log_path(root)
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        before = owned(log, mode=0o600)
        with os.fdopen(os.open(log, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
            st = os.fstat(f.fileno())
            if ((st.st_dev, st.st_ino) != (before.st_dev, before.st_ino)
                or (st.st_dev, st.st_ino) != (mark["dev"], mark["inode"])
                or not mark["offset"] <= st.st_size <= mark["offset"] + MAX_FILE):
                raise ValueError("Log rotated, truncated or exceeded bounded observation window")
            f.seek(mark["offset"])
            delta = f.read(MAX_FILE + 1)
        if len(delta) > MAX_FILE:
            raise ValueError("Log delta exceeds observation bound")
        error = [line for line in delta.decode("utf-8", "replace").splitlines()
                 if 'invalid authentication method "not_an_auth_method"' in line]
        failed = [line for line in delta.decode("utf-8", "replace").splitlines()
                  if f"{hba} was not reloaded" in line]
        if error and failed:
            if admin_start(root) != mark["start"]:
                raise ValueError("Primary changed while observing failed reload")
            print(error[-1])
            print(failed[-1])
            return
        time.sleep(0.2)
    raise ValueError("No new, matching invalid-method and HBA reload-failure log evidence")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "reject", "malformed", "restore", "status",
        "clean-secrets", "admin", "app", "socket", "empty", "wrong", "wait-reject", "wait-allow",
        "readiness", "reload", "mark-log", "wait-malformed"])
    action = parser.parse_args().action
    try:
        root = Path(os.environ.get("PG_LAB_ROOT", ""))
        hba, evidence = guard(root)
        state = current_state(read_owned(hba))
        if action not in ("status", "restore", "clean-secrets"):
            check_client(root)
        if action in ("admin", "app", "socket"):
            return session(root, evidence, action)
        if action == "prepare":
            if state != "original":
                raise ValueError("Prepare requires the exact Chapter 004 HBA baseline")
            check_client(root)
            admin_start(root)
            actual = app_password(root)
            wrong = secrets.token_hex(24)
            while wrong == actual:
                wrong = secrets.token_hex(24)
            evidence.mkdir(mode=0o700)
            private_write(evidence / "original-pg_hba.conf", BASELINE)
            private_write(evidence / "empty.pgpass", b"")
            private_write(evidence / "wrong.pgpass",
                          f"127.0.0.1:55432:ops_lab:lab_app:{wrong}\n".encode())
            private_write(evidence / "socket.pgpass",
                          f"{root / 'socket'}:55432:ops_lab:lab_app:{actual}\n".encode())
            print("Prepared private backup and credential probes; no HBA change")
            return 0
        verified_evidence(evidence)
        if action in ("empty", "wrong", "wait-reject", "wait-allow"):
            expected_states = {"empty": "original", "wrong": "original",
                               "wait-reject": "reject", "wait-allow": ("original", "malformed")}
            expected = expected_states[action]
            if state not in ((expected,) if isinstance(expected, str) else expected):
                raise ValueError("Probe requires its known HBA disk state")
            connection_probe(root, evidence, action)
        elif action == "readiness":
            readiness(root)
        elif action == "reload":
            signal_reload(root)
        elif action == "mark-log":
            if state != "malformed":
                raise ValueError("Mark only after malformed disk inspection, before reload")
            mark_log(root, evidence)
        elif action == "wait-malformed":
            if state != "malformed":
                raise ValueError("Expected malformed disk state")
            wait_malformed(root, evidence, hba)
        elif action == "status":
            print(f"Disk state={state}; SHA256={hashlib.sha256(read_owned(hba)).hexdigest()}")
        elif action == "clean-secrets":
            if state != "original":
                raise ValueError("Restore HBA before removing probe credential files")
            for name in SECRET_FILES:
                path = evidence / name
                if os.path.lexists(path):
                    owned(path, mode=0o600)
            for name in SECRET_FILES:
                path = evidence / name
                if os.path.lexists(path):
                    path.unlink()
            print("Probe credential files removed; configuration evidence retained")
        else:
            desired = "original" if action == "restore" else action
            if desired != "original":
                if state != "original":
                    raise ValueError("Restore between failure experiments")
                check_client(root)
                admin_start(root)
            # Restore can run offline if SQL authentication is unavailable.
            if state != desired:
                replace_known(hba, STATES[desired])
            print(f"Staged disk state={desired}; inspect before reload; no reload performed")
        return 0
    except (OSError, ValueError, UnicodeError, subprocess.TimeoutExpired, KeyError, TypeError) as exc:
        # Paths and bounded diagnostic labels only; do not include credential data.
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
