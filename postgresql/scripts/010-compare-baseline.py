#!/usr/bin/env python3
"""Compare bounded PostgreSQL 18 lab snapshots; never connect or change a server."""
import argparse
import csv
import ipaddress
from pathlib import Path
import stat
import sys

FIELDS = ["name", "setting_visible", "setting", "unit", "source", "context",
          "sourcefile", "sourcefile_status", "pending_restart", "server_major",
          "is_in_recovery", "login_role", "effective_role", "database_name",
          "server_address", "server_port"]
NAMES = {
    "data_directory", "port", "listen_addresses", "shared_buffers",
    "max_connections", "work_mem", "fsync", "full_page_writes",
    "synchronous_commit", "wal_level", "synchronous_standby_names",
    "log_min_duration_statement",
}
METADATA = ("server_major", "is_in_recovery", "login_role", "effective_role",
            "database_name", "server_address", "server_port")
CONTEXTS = {"internal", "postmaster", "sighup", "superuser-backend",
            "backend", "superuser", "user"}
PROFILES = {"lab_observer", "lab_app"}
MAX_BYTES = 128 * 1024


def validate_metadata(row):
    if row["server_major"] != "18":
        raise ValueError("requires PostgreSQL major 18")
    if row["is_in_recovery"] not in {"t", "f"}:
        raise ValueError("invalid recovery flag")
    if row["login_role"] not in PROFILES or row["effective_role"] != row["login_role"]:
        raise ValueError("requires matching authenticated lab_observer or lab_app role")
    if not row["database_name"] or row["database_name"].strip() != row["database_name"]:
        raise ValueError("invalid database identity")
    try:
        ipaddress.ip_address(row["server_address"])
    except ValueError as exc:
        raise ValueError("invalid TCP server address") from exc
    if (not row["server_port"].isascii() or not row["server_port"].isdigit() or
            not 1 <= int(row["server_port"]) <= 65535):
        raise ValueError("invalid TCP server port")


def validate_setting(row):
    name, visible = row["name"], row["setting_visible"]
    if visible not in {"t", "f"}:
        raise ValueError(f"{name}: invalid setting visibility")
    if visible == "f":
        if row["login_role"] != "lab_app" or name != "data_directory":
            raise ValueError(f"{name}: unexpected unavailable setting")
        if (any(row[field] for field in
                ("setting", "unit", "source", "context", "sourcefile", "pending_restart"))
                or row["sourcefile_status"] != "hidden_setting"):
            raise ValueError(f"{name}: inconsistent hidden setting evidence")
        return
    if row["pending_restart"] not in {"t", "f"}:
        raise ValueError(f"{name}: invalid pending_restart flag")
    if not row["source"] or row["context"] not in CONTEXTS:
        raise ValueError(f"{name}: invalid source/context")
    sourcefile_status = row["sourcefile_status"]
    if row["source"] == "configuration file":
        expected = "visible" if row["sourcefile"] else "unavailable"
        if sourcefile_status != expected:
            raise ValueError(f"{name}: inconsistent file provenance")
        if row["login_role"] == "lab_observer" and expected != "visible":
            raise ValueError(f"{name}: observer file provenance is missing")
    elif sourcefile_status != "not_applicable" or row["sourcefile"]:
        raise ValueError(f"{name}: inconsistent non-file provenance")
    if name not in {"listen_addresses", "synchronous_standby_names"} and not row["setting"]:
        raise ValueError(f"{name}: missing visible value")
    if name in {"port", "shared_buffers", "max_connections", "work_mem", "log_min_duration_statement"}:
        value = row["setting"]
        try:
            number = int(value)
        except ValueError as exc:
            raise ValueError(f"{name}: invalid normalized integer") from exc
        if str(number) != value:
            raise ValueError(f"{name}: invalid normalized integer")
        if (name == "log_min_duration_statement" and (number < -1 or row["unit"] != "ms")
                or name != "log_min_duration_statement" and number <= 0):
            raise ValueError(f"{name}: unexpected value/unit")
        if name in {"port", "max_connections"} and row["unit"]:
            raise ValueError(f"{name}: unexpected unit")
        if name in {"shared_buffers", "work_mem"} and not row["unit"]:
            raise ValueError(f"{name}: missing normalized unit")
        expected_unit = {"shared_buffers": "8kB", "work_mem": "kB"}.get(name)
        if expected_unit and row["unit"] != expected_unit:
            raise ValueError(f"{name}: unexpected normalized unit for Chapter 004")
    elif row["unit"]:
        raise ValueError(f"{name}: unexpected unit")
    if name in {"fsync", "full_page_writes"} and row["setting"] not in {"on", "off"}:
        raise ValueError(f"{name}: invalid Boolean value")
    if name == "synchronous_commit" and row["setting"] not in {
            "off", "local", "remote_write", "on", "remote_apply"}:
        raise ValueError(f"{name}: invalid synchronous_commit")
    if name == "wal_level" and row["setting"] not in {"minimal", "replica", "logical"}:
        raise ValueError(f"{name}: invalid wal_level")
    if name == "port" and int(row["setting"]) != int(row["server_port"]):
        raise ValueError("port setting disagrees with connected server port")


def read_snapshot(path):
    path = Path(path)
    # This is a bounded local-file reader, not an adversarial race sandbox.
    st = path.stat()
    if path.is_symlink() or not stat.S_ISREG(st.st_mode) or st.st_size > MAX_BYTES:
        raise ValueError(f"{path}: expected regular CSV <= {MAX_BYTES} bytes")
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.reader(handle, strict=True)
        if next(reader, None) != FIELDS:
            raise ValueError(f"{path}: unexpected CSV header")
        rows = {}
        for record in reader:
            if len(record) != len(FIELDS) or any("\x00" in cell for cell in record):
                raise ValueError(f"{path}: malformed row")
            row = dict(zip(FIELDS, record))
            name = row["name"]
            if name not in NAMES or name in rows:
                raise ValueError(f"{path}: unknown or duplicate name {name!r}")
            validate_metadata(row)
            validate_setting(row)
            rows[name] = row
        if set(rows) != NAMES:
            raise ValueError(f"{path}: missing settings {sorted(NAMES - set(rows))}")
        if len({tuple(row[k] for k in METADATA) for row in rows.values()}) != 1:
            raise ValueError(f"{path}: inconsistent instance/session metadata")
        return rows


def compare(approved, observed):
    if any(row["pending_restart"] == "t" for row in approved.values()):
        raise ValueError("approved baseline contains a selected pending restart")
    differences = []
    # Repeat metadata in each CSV row for validation, but report a difference once.
    for field in METADATA:
        before, after = approved["port"][field], observed["port"][field]
        if before != after:
            differences.append(f"DRIFT identity.{field}: approved={before!r} observed={after!r}")
    for name in sorted(NAMES):
        for field in FIELDS[1:FIELDS.index("server_major")]:
            before, after = approved[name][field], observed[name][field]
            if before != after:
                differences.append(f"DRIFT {name}.{field}: approved={before!r} observed={after!r}")
        if observed[name]["pending_restart"] == "t":
            differences.append(f"PENDING RESTART {name}")
    return differences


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("approved", type=Path)
    parser.add_argument("observed", type=Path)
    args = parser.parse_args()
    try:
        differences = compare(read_snapshot(args.approved), read_snapshot(args.observed))
    except (OSError, UnicodeError, csv.Error, ValueError) as exc:
        print(f"INVALID: {exc}", file=sys.stderr)
        return 2
    if differences:
        print("\n".join(differences))
        return 1
    print("PASS: selected visible PG18 settings, visibility, provenance and session "
          "identity match; no selected visible pending restart. Privileged and "
          "all-settings acceptance gates remain required.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
