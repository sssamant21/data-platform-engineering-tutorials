#!/usr/bin/env python3
"""Guarded Chapter 013 TLS settings, fresh-session probes and fixture cleanup.

Requires Chapter 012's reviewed helper; no arbitrary server, SQL file,
certificate path or connection parameter is accepted for mutating actions.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import ssl
import sys
import time

COMMON = runpy.run_path(str(Path(__file__).with_name("012-hba-lab.py")))
PEER = runpy.run_path(str(Path(__file__).with_name("013-tls-peer-probe.py")))
OWN = COMMON["owned"]
READ = COMMON["read_owned"]
WRITE = COMMON["private_write"]
FINGERPRINT = PEER["certificate_fingerprint"]
SECRETS = ("ca.key", "wrong-ca.key", "leaf-v1.key", "leaf-v2.key", "app.pgpass",
           "original-auto.conf")


def root_and_tls():
    root = Path(os.environ.get("PG_LAB_ROOT", ""))
    hba, evidence = COMMON["guard"](root)
    state = COMMON["current_state"](READ(hba))
    if state not in ("original", "reject"):
        raise ValueError("Chapter 013 requires the original or scoped reject HBA")
    COMMON["check_client"](root)
    tls = root / "tls-013"
    OWN(tls, directory=True, mode=0o700)
    return root, tls, state


def admin(root, script, start, captured=True):
    credentials = root / "credentials.pgpass"
    OWN(credentials, mode=0o600)
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", start):
        raise ValueError("Invalid primary start receipt")
    guard = ("SELECT 1 / CASE WHEN " + COMMON["predicate"](root, "lab_admin")
             + f" AND extract(epoch FROM pg_postmaster_start_time())::text='{start}' THEN 1 ELSE 0 END;")
    cmd = COMMON["args_for"](root, "lab_admin") + ["-c", guard, "-f", "-"]
    p = subprocess.run(cmd, input=script, text=True, capture_output=captured,
                       env=COMMON["env_for"](credentials), timeout=15)
    if p.returncode:
        # Do not expose arbitrary file-setting contents or possible secrets.
        raise ValueError("Guarded administrator SQL failed; inspect protected primary logs")
    if captured:
        if p.stderr.strip() or not p.stdout.startswith("1\n"):
            raise ValueError("Unexpected administrator diagnostic or guard result")
        return p.stdout[2:].strip()


def auto_digest(root):
    auto = root / "primary/postgresql.auto.conf"
    # Preserve the complete set of unrelated rows without showing their values;
    # no duplicate unrelated keys allowed. Hash sorted names/values.
    return ("(SELECT encode(sha256(convert_to(COALESCE("
            "jsonb_agg(jsonb_build_array(name,setting) ORDER BY name)::text,'[]'),'UTF8')),'hex')"
            f" FROM pg_file_settings WHERE sourcefile='{auto}' AND name NOT LIKE 'ssl%')")


def disk_guard(root, tls, expected, digest=None):
    auto = root / "primary/postgresql.auto.conf"
    conf = root / "primary/postgresql.conf"
    allowed = f"sourcefile='{auto}' AND name LIKE 'ssl%'"
    # Exactly the reviewed baseline ssl=off in postgresql.conf. No additional
    # ssl* directives in includes or auto.conf beyond the three owned entries.
    outside = f"name LIKE 'ssl%' AND sourcefile IS DISTINCT FROM '{auto}'"
    guard = ("NOT EXISTS (SELECT FROM pg_file_settings WHERE error IS NOT NULL)"
             f" AND (SELECT count(*) FROM pg_file_settings WHERE {outside})=1"
             f" AND EXISTS (SELECT FROM pg_file_settings WHERE sourcefile='{conf}' AND name='ssl' AND setting='off')"
             f" AND (SELECT count(*) FROM pg_file_settings WHERE sourcefile='{auto}' AND name NOT LIKE 'ssl%')"
             f" = (SELECT count(DISTINCT name) FROM pg_file_settings WHERE sourcefile='{auto}' AND name NOT LIKE 'ssl%')")
    if expected == "original":
        guard += f" AND NOT EXISTS (SELECT FROM pg_file_settings WHERE {allowed})"
    else:
        versions = (expected,) if expected in ("v1", "v2") else ("v1", "v2")
        paths = lambda suffix: ",".join(f"'{tls}/leaf-{v}.{suffix}'" for v in versions)
        valid = ("(name='ssl' AND setting='on') OR "
                 f"(name='ssl_cert_file' AND setting IN ({paths('crt')})) OR "
                 f"(name='ssl_key_file' AND setting IN ({paths('key')}))")
        guard += (f" AND NOT EXISTS (SELECT FROM pg_file_settings WHERE {allowed} AND NOT COALESCE(({valid}),false))"
                  f" AND (SELECT count(*) FROM pg_file_settings WHERE {allowed})"
                  f" = (SELECT count(DISTINCT name) FROM pg_file_settings WHERE {allowed})")
        if expected != "partial":
            guard += f" AND (SELECT count(*) FROM pg_file_settings WHERE {allowed})=3"
    if digest is not None:
        if not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ValueError("Malformed baseline auto.conf digest")
        guard += f" AND {auto_digest(root)}='{digest}'"
    return guard


def loaded_guard(root, tls, expected):
    defaults = ("current_setting('ssl_ca_file')='' AND current_setting('ssl_crl_file')='' "
                "AND current_setting('ssl_crl_dir')='' AND current_setting('ssl_passphrase_command')='' "
                "AND current_setting('ssl_min_protocol_version')='TLSv1.2' AND current_setting('ssl_max_protocol_version')=''")
    if expected == "original":
        return (defaults + " AND current_setting('ssl')='off'"
                " AND current_setting('ssl_cert_file')='server.crt'"
                " AND current_setting('ssl_key_file')='server.key'"
                f" AND EXISTS (SELECT FROM pg_settings WHERE name='ssl' AND sourcefile='{root}/primary/postgresql.conf')"
                " AND (SELECT count(*) FROM pg_settings WHERE name IN ('ssl_cert_file','ssl_key_file') AND source='default')=2")
    return (defaults + " AND current_setting('ssl')='on'"
            f" AND current_setting('ssl_cert_file')='{tls}/leaf-{expected}.crt'"
            f" AND current_setting('ssl_key_file')='{tls}/leaf-{expected}.key'")


def assertion(label, predicate):
    return f"SELECT '{label}', 1 / CASE WHEN {predicate} THEN 1 ELSE 0 END;\n"


def public_receipts(tls):
    for name in ("ca.crt", "wrong-ca.crt", "leaf-v1.crt", "leaf-v2.crt"):
        OWN(tls / name, mode=0o600)
    receipts = {n: FINGERPRINT(tls / n) for n in ("ca.crt", "wrong-ca.crt", "leaf-v1.crt", "leaf-v2.crt")}
    if len(set(receipts.values())) != len(receipts):
        raise ValueError("Expected distinct CA and leaf certificates")
    return receipts


def openssl(tls, *args):
    # All files are known owned fixtures. Do not print key components or errors.
    p = subprocess.run(["openssl", *args], capture_output=True,
                       env={"PATH": os.environ["PATH"], "HOME": os.environ["HOME"], "LC_ALL": "C"},
                       timeout=5)
    if p.returncode:
        raise ValueError("Offline OpenSSL validation failed; inspect the known fixture")
    return p.stdout


def offline_pair(tls, version):
    if version not in ("v1", "v2"):
        raise ValueError("Unexpected leaf version")
    crt, key, ca = (tls / f"leaf-{version}.crt", tls / f"leaf-{version}.key", tls / "ca.crt")
    for path in (crt, key, ca):
        OWN(path, mode=0o600)
    version_text = openssl(tls, "version")
    if not version_text.startswith(b"OpenSSL 3."):
        raise ValueError("Use OpenSSL 3.x")
    for verify_arg, value in (("-verify_hostname", "postgresql-lab.invalid"), ("-verify_ip", "127.0.0.1")):
        openssl(tls, "verify", "-no-CApath", "-no-CAstore", "-CAfile", str(ca),
                "-purpose", "sslserver", verify_arg, value, str(crt))
    openssl(tls, "x509", "-in", str(crt), "-checkend", "3600", "-noout")
    cert_pub = openssl(tls, "x509", "-in", str(crt), "-pubkey", "-noout")
    key_pub = openssl(tls, "pkey", "-in", str(key), "-pubout")
    if cert_pub != key_pub:
        raise ValueError("Leaf and private key public components mismatch")
    return key_pub


def baseline(root, tls, state):
    if state != "original":
        raise ValueError("Begin with the original HBA")
    public = public_receipts(tls)
    if offline_pair(tls, "v1") == offline_pair(tls, "v2"):
        raise ValueError("Expected different leaf keys")
    start = COMMON["admin_start"](root)
    auto = root / "primary/postgresql.auto.conf"
    before = READ(auto)
    sql = ("SELECT " + auto_digest(root) + " WHERE "
           + disk_guard(root, tls, "original") + " AND " + loaded_guard(root, tls, "original") + ";")
    digest = admin(root, sql, start)
    if not re.fullmatch(r"[0-9a-f]{64}", digest) or READ(auto) != before:
        raise ValueError("Original TLS baseline not verified or auto.conf changed")
    # Never print or overwrite auto.conf: unrelated settings may be sensitive.
    WRITE(tls / "original-auto.conf", before)
    WRITE(tls / "baseline.json", json.dumps({"start": start, "auto_digest": digest,
                                             "public": public, "backup_sha256": hashlib.sha256(before).hexdigest()}).encode())
    print("Original SSL disk/loaded settings verified; private baseline and auto.conf backup recorded")


def receipt(root, tls):
    r = json.loads(READ(tls / "baseline.json"))
    if r["public"] != public_receipts(tls) or COMMON["admin_start"](root) != r["start"]:
        raise ValueError("Primary start identity or public PKI changed from baseline")
    if hashlib.sha256(READ(tls / "original-auto.conf")).hexdigest() != r["backup_sha256"]:
        raise ValueError("Protected original auto.conf backup changed")
    return r


def configure(root, tls, action, state, r):
    prior, desired = {"enable": ("original", "v1"), "rotate": ("v1", "v2"),
                      "rollback": ("v2", "v1"), "reset": ("partial", "original")}[action]
    if action == "enable" and state != "original":
        raise ValueError("Enable TLS before adding plaintext rejection")
    if action == "reset" and state != "original":
        raise ValueError("Restore original HBA before disabling TLS")
    if action in ("rotate", "rollback") and state != "reject":
        raise ValueError("Require scoped plaintext reject during rotation/rollback")
    condition = disk_guard(root, tls, prior, r["auto_digest"])
    if prior != "partial":
        condition += " AND " + loaded_guard(root, tls, prior)
    # Before any settings change revalidate the intended valid pair.
    sql = assertion("PRECHECK", condition)
    if desired == "original":
        auto = root / "primary/postgresql.auto.conf"
        # reset only present, exact known entries; the preceding guard also
        # permits partial writes of an interrupted lab stage, but not unknown values.
        sql += ("SELECT format('ALTER SYSTEM RESET %I',name) FROM pg_file_settings "
                f"WHERE sourcefile='{auto}' AND name IN ('ssl','ssl_cert_file','ssl_key_file') "
                "ORDER BY name \\gexec\n")
    else:
        offline_pair(tls, desired)
        sql += (f"ALTER SYSTEM SET ssl_cert_file = '{tls}/leaf-{desired}.crt';\n"
                f"ALTER SYSTEM SET ssl_key_file = '{tls}/leaf-{desired}.key';\n")
        if action == "enable":
            sql += "ALTER SYSTEM SET ssl = 'on';\n"
    sql += assertion("STAGED", disk_guard(root, tls, desired, r["auto_digest"]))
    output = admin(root, sql, r["start"])
    if output != "PRECHECK|1\nSTAGED|1":
        raise ValueError("Unexpected configuration output; inspect disk and do not reload")
    print(output)
    print(f"Staged {desired}; no reload performed. ALTER SYSTEM changes are not group-atomic.")


def app_env(root, tls, wrong_ca=False):
    actual = COMMON["app_password"](root)
    passfile = tls / "app.pgpass"
    expected = "".join(f"{host}:55432:ops_lab:lab_app:{actual}\n"
                       for host in ("127.0.0.1", "postgresql-lab.invalid", "wrong-name.invalid"))
    if READ(passfile) != expected.encode():
        raise ValueError("Unexpected app passfile contents")
    # Explicitly use only fixture trust; no ambient client cert or root CRL.
    crl = tls / "no-crl-for-disposable-lab"
    if os.path.lexists(crl):
        raise ValueError("Unexpected CRL path in disposable PKI")
    env = COMMON["env_for"](passfile)
    env.update(PGHOSTADDR="127.0.0.1", PGSSLMODE="verify-full",
               PGSSLROOTCERT=str(tls / ("wrong-ca.crt" if wrong_ca else "ca.crt")),
               PGSSLNEGOTIATION="postgres", PGSSLCERTMODE="disable", PGAPPNAME="chapter013-tls",
               PGSSLMINPROTOCOLVERSION="TLSv1.2", PGSSLCRL=str(crl))
    return env


def app_args(root, start, wrong_name=False):
    host = "wrong-name.invalid" if wrong_name else "postgresql-lab.invalid"
    args = COMMON["args_for"](root, "lab_app")
    args[args.index("-h")+1] = host
    condition = (COMMON["predicate"](root, "lab_app", start=start)
                 + " AND EXISTS (SELECT FROM pg_stat_ssl WHERE pid=pg_backend_pid() AND ssl AND client_dn IS NULL)"
                 + " AND NOT EXISTS (SELECT FROM pg_stat_gssapi WHERE pid=pg_backend_pid() AND encrypted)")
    return args + ["-c", "SELECT 1 / CASE WHEN " + condition + " THEN 1 ELSE 0 END;"]


def fresh_app(root, tls, r, action=None):
    name = action == "wrong-name"
    p = subprocess.run(app_args(root, r["start"], name), env=app_env(root, tls, action == "wrong-ca"),
                       capture_output=True, text=True, timeout=8)
    return p


def classify(p, action):
    if p.returncode == 0 and p.stdout.strip() == "1" and not p.stderr.strip():
        return "accepted"
    if p.returncode != 2 or p.stdout.strip():
        return "unexpected"
    # With explicit hostaddr, libpq prints the numeric address, not the verification host.
    prefix = 'psql: error: connection to server at "127.0.0.1", port 55432 failed: '
    lines = [line.strip() for line in p.stderr.splitlines() if line.strip()]
    if len(lines) != 1 or not lines[0].startswith(prefix):
        return "unexpected"
    reason = lines[0][len(prefix):]
    if action == "wrong-ca" and re.fullmatch(
            r"SSL error: certificate verify failed(?:: (unable to get local issuer certificate|unable to verify the first certificate|self-signed certificate in certificate chain))?", reason):
        return "certificate-verification-failed"
    if action == "wrong-name" and re.fullmatch(
            r'server certificate for "postgresql-lab\.invalid"(?: \(and [1-9][0-9]* other names?\))? does not match host name "wrong-name\.invalid"', reason):
        return "name-mismatch"
    return "unexpected"


def negative(root, tls, r, action):
    # Prove the correct trust/name and restricted login immediately before/after
    # each failure, while binding the attempt to the verified primary identity.
    if classify(fresh_app(root, tls, r), None) != "accepted":
        raise ValueError("Correct TLS/SCRAM pre-probe did not succeed")
    p = fresh_app(root, tls, r, action)
    observed = classify(p, action)
    if (COMMON["admin_start"](root) != r["start"] or
            classify(fresh_app(root, tls, r), None) != "accepted"):
        raise ValueError("Correct TLS/SCRAM post-probe or primary identity failed")
    goal = {"wrong-ca": "certificate-verification-failed", "wrong-name": "name-mismatch"}[action]
    if observed != goal:
        raise ValueError(f"Expected {goal}; got {observed}; do not weaken verification")
    # Some OpenSSL/libpq builds report only "certificate verify failed".
    # Independently prove the specific trust/name error on the same verified
    # loopback primary with a Python/OpenSSL raw handshake, not a generic failure.
    ca = tls / ("wrong-ca.crt" if action == "wrong-ca" else "ca.crt")
    hostname = "wrong-name.invalid" if action == "wrong-name" else "postgresql-lab.invalid"
    try:
        PEER["peer_record"](ca, "", hostname=hostname)
    except ssl.SSLCertVerificationError as exc:
        codes = {19, 20, 21} if action == "wrong-ca" else {62}
        if exc.verify_code not in codes:
            raise ValueError("Independent TLS failure was not the expected issuer/name error") from exc
        verify_code = exc.verify_code
    else:
        raise ValueError("Independent negative TLS handshake unexpectedly succeeded")
    if COMMON["admin_start"](root) != r["start"] or classify(fresh_app(root, tls, r), None) != "accepted":
        raise ValueError("Correct TLS/SCRAM or primary identity failed after independent TLS check")
    print(f"probe={action} observed={observed} exit={p.returncode} independent_verify_code={verify_code}")
    print(p.stderr, file=sys.stderr, end="")


def wait_peer(root, tls, r, action):
    desired, previous = {"wait-enable": ("v1", "off"), "wait-v2": ("v2", "v1"),
                         "wait-rollback": ("v1", "v2"), "wait-off": ("off", "v1")}[action]
    expected = r["public"].get(f"leaf-{desired}.crt", "")
    deadline = time.monotonic()+15
    while time.monotonic() < deadline:
        try:
            record = PEER["peer_record"](tls / "ca.crt", expected,
                                         timeout=min(4, max(0.01, deadline-time.monotonic())))
            observed = record["served_leaf_sha256"]
            allowed_old = ({r["public"]["leaf-v1.crt"], r["public"]["leaf-v2.crt"]} if desired == "off"
                           else {r["public"].get(f"leaf-{previous}.crt")})
            if desired != "off" and observed == expected:
                if COMMON["admin_start"](root) != r["start"]:
                    raise ValueError("Primary changed during peer observation")
                print(json.dumps(record))
                return
            if observed not in allowed_old:
                raise ValueError("Unexpected served certificate; stop instead of retrying")
        except PEER["NoTLS"]:
            if desired == "off":
                if COMMON["admin_start"](root) != r["start"]:
                    raise ValueError("Primary changed during TLS-off observation")
                print("Expected PostgreSQL SSLRequest N; TLS no longer offered")
                return
            if previous != "off":
                raise ValueError("Unexpected TLS refusal during leaf rotation")
        time.sleep(0.2)
    raise ValueError("Timed out observing the intended served TLS state")


def verify_restored(root, tls, r, state):
    if state != "original":
        raise ValueError("Restore the original HBA before final verification")
    no_path = (f"NOT EXISTS (SELECT FROM pg_settings WHERE position('{tls}' in setting)>0)"
               f" AND NOT EXISTS (SELECT FROM pg_file_settings WHERE position('{tls}' in setting)>0)")
    condition = (disk_guard(root, tls, "original", r["auto_digest"]) + " AND "
                 + loaded_guard(root, tls, "original") + " AND " + no_path
                 + " AND NOT EXISTS (SELECT FROM pg_stat_ssl WHERE ssl)")
    if admin(root, assertion("RESTORED", condition), r["start"]) != "RESTORED|1":
        raise ValueError("Unexpected restored configuration result")
    print("RESTORED|1")


def cleanup(root, tls, r, state):
    verify_restored(root, tls, r, state)
    # Independently confirm fresh plaintext SCRAM and an actual SSLRequest N
    # rather than deleting keys merely because a disk setting was reset.
    result = subprocess.run([sys.executable, str(Path(__file__).with_name("012-hba-lab.py")), "wait-allow"],
                            timeout=20)
    if result.returncode:
        raise ValueError("Fresh plaintext acceptance failed; retain keys")
    wait_peer(root, tls, r, "wait-off")
    for name in SECRETS:
        OWN(tls / name, mode=0o600)
    for name in SECRETS:
        (tls / name).unlink()
    print("Removed known private keys, copied password and backup after verified restoration")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["baseline", "enable", "rotate", "rollback", "reset",
        "app", "wrong-ca", "wrong-name", "wait-enable", "wait-v2", "wait-rollback", "wait-off",
        "verify-restored", "cleanup"])
    action = parser.parse_args().action
    try:
        root, tls, state = root_and_tls()
        if action == "baseline":
            baseline(root, tls, state)
            return 0
        r = receipt(root, tls)
        if action in ("enable", "rotate", "rollback", "reset"):
            configure(root, tls, action, state, r)
        elif action == "app":
            return subprocess.run(app_args(root, r["start"]) + ["-f", "-"],
                                  env=app_env(root, tls)).returncode
        elif action in ("wrong-ca", "wrong-name"):
            negative(root, tls, r, action)
        elif action.startswith("wait-"):
            wait_peer(root, tls, r, action)
        elif action == "verify-restored":
            verify_restored(root, tls, r, state)
        elif action == "cleanup":
            cleanup(root, tls, r, state)
        return 0
    except (OSError, ValueError, UnicodeError, KeyError, TypeError, subprocess.TimeoutExpired) as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
