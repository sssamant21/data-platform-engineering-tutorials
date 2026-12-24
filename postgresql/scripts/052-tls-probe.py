"""One read-only SCRAM connection to a fixed, disposable loopback TLS endpoint."""
import argparse
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys

SQL = Path(__file__).resolve().parents[1] / "labs/sql/052-session.sql"
HOST = "db.ch052.test"
CONNECTION = (f"host={HOST} hostaddr=127.0.0.1 port=55452 dbname=ch052_lab user=ch052_app "
              "sslmode=verify-full gssencmode=disable sslcertmode=disable "
              "require_auth=scram-sha-256 channel_binding=require connect_timeout=5 "
              "application_name=chapter052")


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def environment():
    env = {k: os.environ[k] for k in ("PATH","HOME","SystemRoot","APPDATA","USERPROFILE",
                                     "TEMP","TMP") if k in os.environ}
    for key in ("PGPASSFILE","PGSSLROOTCERT"):
        path = Path(os.environ[key])
        check(path.is_absolute() and not path.is_symlink() and path.is_file(),
              "Use absolute paths to regular lab files")
        if key == "PGPASSFILE" and os.name == "posix":
            info = path.stat()
            check(info.st_uid == os.geteuid() and stat.S_IMODE(info.st_mode) in (0o400,0o600),
                  "Use an owner-only password file")
        env[key] = str(path)
    env["PGOPTIONS"] = "-c default_transaction_read_only=on -c search_path=pg_catalog"
    return env


def validate(row):
    check(row["major"] == 18 and row["database"] == "ch052_lab"
          and row["login"] == row["effective"] == "ch052_app"
          and row["address"] == "127.0.0.1" and row["port"] == 55452, "Unexpected endpoint or role")
    check(row["auth"] == "scram-sha-256" and row["read_only"] is True, "Unexpected login or transaction")
    check(row["tls"] is True and row["protocol"] in ("TLSv1.2","TLSv1.3")
          and isinstance(row["cipher"], str) and row["cipher"].strip()
          and type(row["bits"]) is int and row["bits"] > 0, "Incomplete TLS evidence")
    return {k: row[k] for k in ("major","database","login","auth","protocol","cipher","bits")}


def probe():
    env = environment()
    version = subprocess.run(["psql","--version"], env=env, capture_output=True, timeout=5)
    check(version.returncode == 0 and re.search(rb"\(PostgreSQL\) 18(?:\.|\s|$)", version.stdout),
          "Use PostgreSQL 18 psql and matching libpq")
    result = subprocess.run(["psql","-X","-w","-qAt","-v","ON_ERROR_STOP=1","-d",CONNECTION,
                             "-f",str(SQL)], env=env, stdin=subprocess.DEVNULL,
                            capture_output=True, timeout=15)
    check(result.returncode == 0 and not result.stderr.strip(),
          "Connection or SQL diagnostics require private review")
    return validate(json.loads(result.stdout))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reserved-tls-lab", action="store_true", required=True)
    parser.parse_args()
    try:
        print(json.dumps(probe(), indent=2))
    except (ValueError, TypeError, KeyError, OSError, subprocess.TimeoutExpired) as exc:
        print(str(exc) if type(exc) is ValueError else "Missing prerequisite or invalid session evidence",
              file=sys.stderr)
        sys.exit(1)
