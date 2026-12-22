#!/usr/bin/env python3
"""Guarded disposable PG18 Chapter 014 account lifecycle (interactive secrets)."""
import argparse
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
COMMON = runpy.run_path(str(HERE / "012-hba-lab.py"))
OWN, READ, WRITE = (COMMON[k] for k in ("owned", "read_owned", "private_write"))
ROLES = ("c014_owner", "c014_reader", "c014_single", "c014_blue", "c014_green")
LOGINS = ROLES[2:]


def guard():
    root = Path(os.environ.get("PG_LAB_ROOT", ""))
    hba, _ = COMMON["guard"](root)
    if COMMON["current_state"](READ(hba)) != "original":
        raise ValueError("Require original Chapter 004 HBA")
    COMMON["check_client"](root)
    start = COMMON["admin_start"](root)
    return root, root / "evidence-014", start


def tty():
    fd = os.open("/dev/tty", os.O_RDWR | os.O_NOCTTY)
    try:
        if not os.isatty(fd):
            raise ValueError("Interactive controlling terminal required")
    finally:
        os.close(fd)


def receipt(directory, start):
    OWN(directory, directory=True, mode=0o700)
    r = json.loads(READ(directory / "identities.json"))
    if r["start"] != start or type(r["db"]) is not int or not (0 < r["db"] < 2**32):
        raise ValueError("Primary start or database receipt mismatch")
    if set(r["roles"]) != set(ROLES) or any(
            type(x) is not int or not 0 < x < 2**32 for x in r["roles"].values()
    ) or len(set(r["roles"].values())) != 5:
        raise ValueError("Malformed role identity receipt")
    retired = directory / "blue-retired.json"
    r["retired"] = os.path.lexists(retired)
    if r["retired"] and json.loads(READ(retired)) != {"start": start, "oid": r["roles"]["c014_blue"]}:
        raise ValueError("Invalid blue retirement receipt")
    return r


def predicate(root, login, db, start, r=None):
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", start):
        raise ValueError("Invalid primary start identity")
    if login not in ("lab_admin", *LOGINS) or db not in ("ops_lab", "c014_db"):
        raise ValueError("Unexpected database or identity")
    p = COMMON["predicate"](root, login, start=None if login == "lab_admin" else start)
    p = p.replace("current_database()='ops_lab'", f"current_database()='{db}'")
    p += f" AND extract(epoch FROM pg_postmaster_start_time())::text='{start}'"
    if login=="lab_admin":p += " AND current_setting('ssl')='off'"
    else:p += (" AND NOT EXISTS (SELECT FROM pg_stat_ssl WHERE pid=pg_backend_pid() AND ssl)"
               " AND NOT EXISTS (SELECT FROM pg_stat_gssapi WHERE pid=pg_backend_pid() AND encrypted)")
    if r:
        p += (f" AND EXISTS (SELECT FROM pg_database WHERE datname='c014_db' AND oid={r['db']}::oid"
              f" AND datdba={r['roles']['c014_owner']}::oid AND NOT datistemplate)")
        for name, oid in r["roles"].items():
            if name == "c014_blue" and r["retired"]:
                p += f" AND NOT EXISTS (SELECT FROM pg_roles WHERE rolname='{name}' OR oid={oid}::oid)"
            else:
                p += f" AND EXISTS (SELECT FROM pg_roles WHERE rolname='{name}' AND oid={oid}::oid)"
    return p


def args(root, login, db, start, r=None, interactive_password=False):
    p = predicate(root, login, db, start, r)
    cmd = COMMON["args_for"](root, login)
    cmd[cmd.index("-d")+1] = db
    if interactive_password:
        cmd[cmd.index("-w")] = "-W"
    return cmd + ["-c", "SELECT 1 / CASE WHEN " + p + " THEN 1 ELSE 0 END;"]


def admin(root, db, start, r, sql=None, script=None, capture=True, timeout=30):
    cmd = args(root, "lab_admin", db, start, r) + ["-f", str(script) if script else "-"]
    passfile = root / "credentials.pgpass"
    OWN(passfile, mode=0o600)
    p = subprocess.run(cmd, input=sql, env=COMMON["env_for"](passfile),
                       capture_output=capture, text=True, timeout=timeout if capture else None)
    if not capture:
        return p.returncode
    if p.returncode or p.stderr.strip() or not p.stdout.startswith("1\n"):
        raise ValueError("Guarded admin operation failed; inspect protected logs without exposing secrets")
    return p.stdout[2:].strip()


def assertion(label, condition):
    return f"SELECT '{label}',1 / CASE WHEN {condition} THEN 1 ELSE 0 END;\n"


def expect_admin(root, db, start, r, sql, expected, timeout=30):
    if admin(root, db, start, r, sql=sql, timeout=timeout) != expected:
        raise ValueError("Unexpected administrator receipt")
    print(expected)


def provision(root, directory, start):
    directory.mkdir(mode=0o700)
    raw = admin(root, "ops_lab", start, None, script=HERE / "014-provision-lab.sql")
    if not re.fullmatch(r"[1-9][0-9]*(?:\|[1-9][0-9]*){5}", raw):
        raise ValueError("Expected exact database/role OID receipt; stop and reconcile partial setup")
    db, *role_ids = map(int, raw.split("|"))
    if not all(0 < x < 2**32 for x in (db, *role_ids)) or len(set(role_ids))!=5:
        raise ValueError("Unexpected OID values")
    r = {"db": db, "roles": dict(zip(ROLES, role_ids)), "start": start}
    WRITE(directory / "identities.json", json.dumps(r).encode())
    print("Created private identity receipt:", raw)


def role_state(root, start, r, role):
    if role not in LOGINS or role == "c014_blue" and r["retired"]:
        raise ValueError("Unknown or retired service login")
    q = (f"SELECT rolcanlogin,CASE WHEN rolvaliduntil IS NULL OR rolvaliduntil>clock_timestamp() "
         f"THEN 'valid' ELSE 'expired' END FROM pg_roles WHERE rolname='{role}';")
    state = admin(root, "ops_lab", start, r, sql=q)
    if state not in ("t|valid", "t|expired", "f|valid", "f|expired"):
        raise ValueError("Unexpected service role state")
    return state


def password(root, start, r, role):
    tty()
    if role_state(root, start, r, role) != "t|valid":
        raise ValueError("Password change requires active, unexpired lab login")
    sql = (assertion("PASSWORD_PRECHECK", "current_setting('log_statement')='none' "
           "AND current_setting('log_min_duration_statement')::int=-1 "
           "AND current_setting('log_min_duration_sample')::int=-1 "
           "AND current_setting('log_transaction_sample_rate')::float=0")
           + "SET password_encryption='scram-sha-256';\n"
           + f"\\password {role}\n" + "SELECT 'PASSWORD_CHANGED';\n")
    # \password prompts on the controlling terminal. Do not persist any raw error,
    # generated verifier, or password-bearing command. No password enters Python.
    expect_admin(root, "ops_lab", start, r, sql, "PASSWORD_PRECHECK|1\nPASSWORD_CHANGED", timeout=180)


def service_env(label):
    env = COMMON["env_for"](Path("/dev/null"))
    env["PGAPPNAME"] = label
    return env


def login(root, start, r, role, held=False, access=False):
    tty()
    if role == "c014_blue" and r["retired"]:
        raise ValueError("Blue is retired")
    label = "chapter014-" + role.removeprefix("c014_") + ("-held" if held else "")
    cmd = args(root, role, "c014_db", start, r, interactive_password=True)
    cmd += ["-f", str(HERE / "014-service-access-check.sql") if access else "-"]
    return subprocess.run(cmd, env=service_env(label)).returncode


def classify(p, role):
    if p.returncode != 2 or p.stdout.strip():
        return "unexpected"
    prefix = 'psql: error: connection to server at "127.0.0.1", port 55432 failed: '
    lines = [x.strip() for x in p.stderr.splitlines() if x.strip()]
    if len(lines)!=1 or not lines[0].startswith(prefix):
        return "unexpected"
    reason = lines[0][len(prefix):]
    if re.fullmatch(r'FATAL:\s+password authentication failed for user "'+re.escape(role)+'"', reason):
        return "password"
    if re.fullmatch(r'FATAL:\s+role "'+re.escape(role)+'" is not permitted to log in', reason):
        return "nologin"
    return "unexpected"


def negative(root, start, r, action):
    tty()
    role, state, goal = {
        "expect-stale-single": ("c014_single", "t|valid", "password"),
        "expect-expired-single": ("c014_single", "t|expired", "password"),
        "expect-nologin-blue": ("c014_blue", "f|valid", "nologin"),
    }[action]
    if role_state(root, start, r, role)!=state:
        raise ValueError("Unexpected pre-probe role state")
    # -W prompts through /dev/tty, with no ambient/cached credentials.
    # The operator selects the intended P1/P2 or blue secret; never capture it.
    p = subprocess.run(args(root, role, "c014_db", start, r, True),
                       env=service_env("chapter014-negative"), capture_output=True,
                       text=True, timeout=120)
    observed=classify(p,role)
    if COMMON["admin_start"](root)!=start or role_state(root,start,r,role)!=state:
        raise ValueError("Primary or role state changed during failed-login probe")
    if observed!=goal:
        raise ValueError(f"Expected {goal}; observed {observed}; check intended secret and logs")
    print(f"probe={action} state={state} observed={observed} exit={p.returncode}")
    print(p.stderr,file=sys.stderr,end="")


def canary_receipt(directory, start, r):
    gate=json.loads(READ(directory/"green-canary.json"))
    if (gate["start"]!=start or gate["oid"]!=r["roles"]["c014_green"]
        or not 0 <= time.time()-gate["observed_at"] <= 900):
        raise ValueError("Missing current green canary; reconcile before disabling blue")


def change_state(root, start, r, action):
    role, prior, statement, desired = {
        "expire-single": ("c014_single","t|valid","ALTER ROLE c014_single VALID UNTIL '2000-01-01 00:00:00+00';","t|expired"),
        "restore-expiry": ("c014_single","t|expired","ALTER ROLE c014_single VALID UNTIL 'infinity';","t|valid"),
        "disable-blue": ("c014_blue","t|valid","ALTER ROLE c014_blue NOLOGIN;","f|valid"),
    }[action]
    canlogin, expiry = prior.split("|")
    timecheck = "(rolvaliduntil IS NULL OR rolvaliduntil>clock_timestamp())"
    check = (f"EXISTS (SELECT FROM pg_roles WHERE rolname='{role}' AND rolcanlogin={str(canlogin=='t').lower()}"
             + f" AND {'NOT ' if expiry=='expired' else ''}{timecheck})")
    expect_admin(root,"ops_lab",start,r,assertion("STATE_PRECHECK",check)+statement+"\nSELECT 'CHANGED';\n",
                 "STATE_PRECHECK|1\nCHANGED")
    if role_state(root,start,r,role)!=desired:
        raise ValueError("Role state did not change as intended")
    print(f"{role}|{desired}")


def no_sessions(ids, db=None):
    condition=f"usesysid IN ({','.join(str(i)+'::oid' for i in ids)})"
    if db is not None:
        condition+=f" OR datid={db}::oid"
    return f"NOT EXISTS (SELECT FROM pg_stat_activity WHERE {condition})"


def edges(r, roles, members):
    ids=",".join(str(r["roles"][x])+"::oid" for x in roles)
    member_ids=",".join(str(r["roles"][x])+"::oid" for x in members)
    related=f"(roleid IN ({ids}) OR member IN ({ids}) OR grantor IN ({ids}))"
    exact=(f"roleid={r['roles']['c014_reader']}::oid AND member IN ({member_ids}) "
           "AND grantor='lab_admin'::regrole AND inherit_option AND NOT set_option AND NOT admin_option")
    return (f"(SELECT count(*) FROM pg_auth_members WHERE {related})={len(members)}"
            f" AND (SELECT count(*) FROM pg_auth_members WHERE {exact})={len(members)}")


def dependencies(r, roles, allow_local):
    ids=",".join(str(r["roles"][x]) for x in roles)
    allowed=f"(dbid=0 AND classid='pg_database'::regclass AND objid={r['db']}::oid"
    if not allow_local:
        allowed+=" AND deptype='a'"
    allowed+=")"
    if allow_local:
        allowed=f"(dbid={r['db']}::oid OR {allowed})"
    return (f"NOT EXISTS (SELECT FROM pg_shdepend WHERE refclassid='pg_authid'::regclass"
            f" AND refobjid IN ({ids}) AND NOT {allowed})")


def terminate(root,start,r,pid,backend_start):
    if r["retired"] or not re.fullmatch(r"[1-9][0-9]{0,9}",pid or "") or int(pid)>2147483647:
        raise ValueError("Expected recorded blue PID")
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?",backend_start or ""):
        raise ValueError("Expected exact recorded backend-start epoch")
    if role_state(root,start,r,"c014_blue")!="f|valid":
        raise ValueError("Disable old admission before termination")
    match=(f"pid={pid} AND usesysid={r['roles']['c014_blue']}::oid AND datid={r['db']}::oid "
           "AND usename='c014_blue' AND datname='c014_db' AND application_name='chapter014-blue-held' "
           "AND backend_type='client backend' AND host(client_addr)='127.0.0.1' "
           f"AND extract(epoch FROM backend_start)::text='{backend_start}' AND state='idle' AND xact_start IS NULL "
           f"AND (SELECT count(*) FROM pg_stat_activity WHERE usesysid={r['roles']['c014_blue']}::oid)=1")
    sql=("SET statement_timeout='10s';\n"+f"WITH target AS MATERIALIZED (SELECT pid FROM pg_stat_activity WHERE {match}), "
         "result AS MATERIALIZED (SELECT pg_terminate_backend(pid,5000) AS gone FROM target) "
         "SELECT 'TERMINATED',1 / CASE WHEN count(*)=1 AND bool_and(gone) THEN 1 ELSE 0 END FROM result;\n"
         +assertion("NO_BLUE_SESSIONS",no_sessions([r["roles"]["c014_blue"]])))
    expect_admin(root,"ops_lab",start,r,sql,"TERMINATED|1\nNO_BLUE_SESSIONS|1")


def retire(root,directory,start,r):
    if r["retired"]:
        raise ValueError("Blue already retired")
    blue=r["roles"]["c014_blue"]
    pre=(f"EXISTS (SELECT FROM pg_roles WHERE oid={blue}::oid AND NOT rolcanlogin AND NOT (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls))"
         +" AND "+no_sessions([blue])+" AND "+edges(r,["c014_blue"],["c014_blue"])
         +" AND "+dependencies(r,["c014_blue"],False))
    sql=("BEGIN;\n"+assertion("RETIRE_GUARD",pre)
         +"ALTER ROLE c014_blue PASSWORD NULL;\nREVOKE c014_reader FROM c014_blue;\nREVOKE CONNECT ON DATABASE c014_db FROM c014_blue;\n"
         +assertion("NO_BLUE_DEPENDENCIES",f"NOT EXISTS (SELECT FROM pg_shdepend WHERE refclassid='pg_authid'::regclass AND refobjid={blue}::oid) "
                    f"AND NOT EXISTS (SELECT FROM pg_auth_members WHERE roleid={blue}::oid OR member={blue}::oid OR grantor={blue}::oid)")
         +"DROP ROLE c014_blue;\nCOMMIT;\n"
         +assertion("BLUE_RETIRED",f"NOT EXISTS (SELECT FROM pg_roles WHERE rolname='c014_blue' OR oid={blue}::oid)"))
    expect_admin(root,"ops_lab",start,r,sql,"RETIRE_GUARD|1\nNO_BLUE_DEPENDENCIES|1\nBLUE_RETIRED|1")
    WRITE(directory/"blue-retired.json",json.dumps({"start":start,"oid":blue}).encode())


def cleanup(root,start,r,confirm):
    if not r["retired"] or confirm!=f"DROP c014_db {r['db']}":
        raise ValueError("Require verified blue retirement and exact typed database/OID confirmation")
    retained=[x for x in ROLES if x!="c014_blue"]
    ids=[r["roles"][x] for x in retained]
    pre=(no_sessions(ids,r["db"])+" AND "+edges(r,retained,["c014_single","c014_green"])
         +" AND "+dependencies(r,retained,True))
    # DROP DATABASE is not transactional with DROP ROLE. Never force or cascade.
    sql=(assertion("CLEANUP_GUARD",pre)+"DROP DATABASE c014_db;\nBEGIN;\n"
         +"DROP ROLE c014_single,c014_green,c014_reader,c014_owner;\nCOMMIT;\n"
         +assertion("CLEANUP","NOT EXISTS (SELECT FROM pg_database WHERE datname='c014_db') "
           "AND NOT EXISTS (SELECT FROM pg_roles WHERE rolname IN ('c014_owner','c014_reader','c014_single','c014_blue','c014_green'))"))
    expect_admin(root,"ops_lab",start,r,sql,"CLEANUP_GUARD|1\nCLEANUP|1")


def main():
    actions=["provision","objects","admin","inventory","expire-single","restore-expiry","disable-blue",
             "expect-stale-single","expect-expired-single","expect-nologin-blue","terminate-blue","retire-blue","cleanup","canary-green"]
    actions += [f"{verb}-{name.removeprefix('c014_')}" for verb in ("password","access","hold") for name in LOGINS]
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=actions)
    parser.add_argument("--pid")
    parser.add_argument("--backend-start")
    parser.add_argument("--confirm")
    a=parser.parse_args()
    try:
        if a.action!="terminate-blue" and (a.pid is not None or a.backend_start is not None):
            raise ValueError("PID/start options only for terminate-blue")
        if a.action!="cleanup" and a.confirm is not None:
            raise ValueError("Confirmation only for cleanup")
        root,directory,start=guard()
        if a.action=="provision":
            provision(root,directory,start);return 0
        r=receipt(directory,start)
        act=a.action
        if act=="objects":
            out=admin(root,"c014_db",start,r,script=HERE/"014-provision-objects.sql")
            if out!="lab_admin|lab_admin":raise ValueError("Unexpected object setup receipt")
            print(out)
        elif act=="admin":
            return admin(root,"c014_db",start,r,capture=False)
        elif act=="inventory":
            return subprocess.run(args(root,"lab_admin","c014_db",start,r)+["-f",str(HERE/"014-account-lifecycle-inspection.sql")],
                                  env=COMMON["env_for"](root/"credentials.pgpass")).returncode
        elif act.startswith("password-"):
            password(root,start,r,"c014_"+act.split("-",1)[1])
        elif act.startswith(("access-","hold-")):
            verb,name=act.split("-",1)
            return login(root,start,r,"c014_"+name,held=verb=="hold",access=verb=="access")
        elif act=="canary-green":
            if role_state(root,start,r,"c014_blue")!="t|valid" or os.path.lexists(directory/"green-canary.json"):
                raise ValueError("Canary requires active blue and a fresh receipt")
            rc=login(root,start,r,"c014_green",access=True)
            if rc:return rc
            if COMMON["admin_start"](root)!=start:
                raise ValueError("Primary changed after green canary")
            WRITE(directory/"green-canary.json",json.dumps({"start":start,"oid":r["roles"]["c014_green"],"observed_at":time.time()}).encode())
            print("GREEN_CANARY|1")
        elif act in ("expire-single","restore-expiry","disable-blue"):
            if act=="disable-blue":canary_receipt(directory,start,r)
            change_state(root,start,r,act)
        elif act.startswith("expect-"):
            negative(root,start,r,act)
        elif act=="terminate-blue":
            terminate(root,start,r,a.pid,a.backend_start)
        elif act=="retire-blue":
            retire(root,directory,start,r)
        elif act=="cleanup":
            cleanup(root,start,r,a.confirm)
        return 0
    except (OSError,ValueError,UnicodeError,KeyError,TypeError,subprocess.TimeoutExpired) as exc:
        print(f"REFUSED: {exc}",file=sys.stderr)
        return 2


if __name__=="__main__":
    sys.exit(main())
