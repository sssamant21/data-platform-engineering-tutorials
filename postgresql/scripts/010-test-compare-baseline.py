#!/usr/bin/env python3
"""Offline regression tests for 010-compare-baseline.py; no database required."""
import copy
import csv
import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

COMPARATOR = Path(__file__).with_name("010-compare-baseline.py")
sys.dont_write_bytecode = True
SPEC = importlib.util.spec_from_file_location("compare_baseline", COMPARATOR)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)
FIELDS = MODULE.FIELDS

# Synthetic PG18 lab settings; not live capture evidence.
VALUES = {
    "data_directory": ("/tmp/postgresql-dbre-lab.example/primary", "", "override", "postmaster"),
    "port": ("55432", "", "configuration file", "postmaster"),
    "listen_addresses": ("127.0.0.1", "", "configuration file", "postmaster"),
    "shared_buffers": ("8192", "8kB", "configuration file", "postmaster"),
    "max_connections": ("30", "", "configuration file", "postmaster"),
    "work_mem": ("4096", "kB", "default", "user"),
    "fsync": ("on", "", "configuration file", "sighup"),
    "full_page_writes": ("on", "", "configuration file", "sighup"),
    "synchronous_commit": ("on", "", "configuration file", "user"),
    "wal_level": ("replica", "", "configuration file", "postmaster"),
    "synchronous_standby_names": ("", "", "configuration file", "sighup"),
    "log_min_duration_statement": ("-1", "ms", "default", "superuser"),
}
CONFIG = "/tmp/postgresql-dbre-lab.example/primary/postgresql.conf"


def fixture(role="lab_observer"):
    rows = []
    for name, (value, unit, source, context) in sorted(VALUES.items()):
        file_backed = source == "configuration file"
        sourcefile = CONFIG if file_backed and role == "lab_observer" else ""
        status = ("visible" if sourcefile else "unavailable") if file_backed else "not_applicable"
        row = dict(name=name, setting_visible="t", setting=value, unit=unit, source=source,
                   context=context, sourcefile=sourcefile, sourcefile_status=status,
                   pending_restart="f", server_major="18", is_in_recovery="f",
                   login_role=role, effective_role=role, database_name="ops_lab",
                   server_address="127.0.0.1", server_port="55432")
        if role == "lab_app" and name == "data_directory":
            row.update(setting_visible="f", setting="", unit="", source="", context="",
                       sourcefile="", sourcefile_status="hidden_setting", pending_restart="")
        rows.append(row)
    return rows


def mutate(rows, target_name, **changes):
    rows = copy.deepcopy(rows)
    next(row for row in rows if row["name"] == target_name).update(changes)
    return rows


class BaselineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="pg010-comparator-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.approved = self.root / "approved.csv"
        self.observed = self.root / "observed.csv"

    def write(self, path, rows, fields=FIELDS):
        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)

    def invoke(self, code, contains=None):
        result = subprocess.run([sys.executable, str(COMPARATOR), str(self.approved),
                                 str(self.observed)], capture_output=True, text=True,
                                timeout=10)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        if contains:
            self.assertIn(contains, result.stdout + result.stderr)
        if code in (0, 1):
            self.assertEqual(result.stderr, "")
        else:
            self.assertIn("INVALID:", result.stderr)
        return result

    def check(self, before, after, code, contains=None):
        self.write(self.approved, before)
        self.write(self.observed, after)
        return self.invoke(code, contains)

    def test_observer_match(self):
        self.check(fixture(), fixture(), 0, "PASS:")

    def test_app_match_hidden_data_directory(self):
        self.check(fixture("lab_app"), fixture("lab_app"), 0, "PASS:")

    def test_row_order_ignored(self):
        self.check(fixture(), list(reversed(fixture())), 0)

    def test_session_work_mem_drift(self):
        before = fixture("lab_app")
        self.check(before, mutate(before, "work_mem", setting="8192", source="session"),
                   1, "DRIFT work_mem.setting")

    def test_source_only_drift(self):
        self.check(fixture(), mutate(fixture(), "work_mem", source="session"),
                   1, "DRIFT work_mem.source")

    def test_config_file_path_drift(self):
        self.check(fixture(), mutate(fixture(), "shared_buffers", sourcefile="/other/postgresql.conf"),
                   1, "DRIFT shared_buffers.sourcefile")

    def test_logging_drift(self):
        self.check(fixture(), mutate(fixture(), "log_min_duration_statement",
                   setting="1000", source="configuration file", sourcefile=CONFIG,
                   sourcefile_status="visible"), 1, "DRIFT log_min_duration_statement.setting")

    def test_pending_without_value_drift(self):
        self.check(fixture(), mutate(fixture(), "shared_buffers", pending_restart="t"),
                   1, "PENDING RESTART shared_buffers")

    def test_approved_pending_invalid(self):
        self.check(mutate(fixture(), "shared_buffers", pending_restart="t"),
                   fixture(), 2, "approved baseline")

    def test_profile_mismatch(self):
        self.check(fixture(), fixture("lab_app"), 1, "DRIFT identity.login_role")

    def test_consistent_database_drift(self):
        after = fixture()
        for row in after:
            row["database_name"] = "other_db"
        self.check(fixture(), after, 1, "DRIFT identity.database_name")

    def test_consistent_endpoint_drift(self):
        after = fixture()
        for row in after:
            row["server_address"] = "127.0.0.2"
        self.check(fixture(), after, 1, "DRIFT identity.server_address")

    def test_consistent_port_drift(self):
        after = mutate(fixture(), "port", setting="55433")
        for row in after:
            row["server_port"] = "55433"
        self.check(fixture(), after, 1, "DRIFT identity.server_port")

    def test_consistent_recovery_role_drift(self):
        after = fixture()
        for row in after:
            row["is_in_recovery"] = "t"
        self.check(fixture(), after, 1, "DRIFT identity.is_in_recovery")

    def test_app_visibility_change(self):
        before = fixture("lab_app")
        after = mutate(before, "data_directory", setting_visible="t",
                       setting=VALUES["data_directory"][0], context="postmaster",
                       source="override", sourcefile_status="not_applicable", pending_restart="f")
        self.check(before, after, 1, "DRIFT data_directory.setting_visible")

    def test_observer_hidden_setting_invalid(self):
        self.check(fixture(), mutate(fixture(), "data_directory", setting_visible="f"),
                   2, "unexpected unavailable setting")

    def test_app_unexpected_hidden_setting(self):
        before = fixture("lab_app")
        self.check(before, mutate(before, "work_mem", setting_visible="f"),
                   2, "unexpected unavailable setting")

    def test_hidden_pending_not_fabricated(self):
        before = fixture("lab_app")
        self.check(before, mutate(before, "data_directory", pending_restart="f"),
                   2, "inconsistent hidden setting")

    def test_missing_observer_file_provenance(self):
        self.check(fixture(), mutate(fixture(), "shared_buffers", sourcefile="",
                                     sourcefile_status="unavailable"), 2, "provenance is missing")

    def test_mislabelled_sourcefile(self):
        self.check(fixture(), mutate(fixture(), "shared_buffers", sourcefile_status="unavailable"),
                   2, "inconsistent file provenance")

    def test_nonfile_source_with_path(self):
        self.check(fixture(), mutate(fixture(), "work_mem", sourcefile=CONFIG),
                   2, "inconsistent non-file provenance")

    def test_missing_row(self):
        self.check(fixture(), fixture()[:-1], 2, "missing settings")

    def test_duplicate_row(self):
        self.check(fixture(), fixture() + [fixture()[0]], 2, "duplicate name")

    def test_unknown_row(self):
        self.check(fixture(), mutate(fixture(), "work_mem", name="unexpected"), 2, "unknown")

    def test_wrong_major(self):
        self.check(fixture(), mutate(fixture(), "work_mem", server_major="17"), 2, "major 18")

    def test_wrong_profile(self):
        self.check(fixture(), mutate(fixture(), "work_mem", login_role="other", effective_role="other"),
                   2, "matching authenticated")

    def test_effective_role_mismatch(self):
        self.check(fixture(), mutate(fixture(), "work_mem", effective_role="lab_app"), 2, "matching authenticated")

    def test_inconsistent_metadata(self):
        self.check(fixture(), mutate(fixture(), "work_mem", database_name="other"), 2, "inconsistent instance")

    def test_invalid_address(self):
        self.check(fixture(), mutate(fixture(), "work_mem", server_address="not-an-ip"), 2, "TCP server address")

    def test_invalid_port(self):
        self.check(fixture(), mutate(fixture(), "work_mem", server_port="70000"), 2, "TCP server port")

    def test_port_disagrees(self):
        self.check(fixture(), mutate(fixture(), "port", setting="5432"), 2, "disagrees")

    def test_invalid_boolean(self):
        self.check(fixture(), mutate(fixture(), "fsync", setting="false"), 2, "invalid Boolean")

    def test_invalid_pending_flag(self):
        self.check(fixture(), mutate(fixture(), "work_mem", pending_restart="false"), 2, "pending_restart")

    def test_invalid_visibility(self):
        self.check(fixture(), mutate(fixture(), "work_mem", setting_visible="yes"), 2, "visibility")

    def test_invalid_context(self):
        self.check(fixture(), mutate(fixture(), "work_mem", context="unknown"), 2, "source/context")

    def test_invalid_numeric_value(self):
        self.check(fixture(), mutate(fixture(), "shared_buffers", setting="64MB"), 2, "normalized integer")

    def test_missing_memory_unit(self):
        self.check(fixture(), mutate(fixture(), "work_mem", unit=""), 2, "missing normalized unit")

    def test_matching_invalid_work_mem_units(self):
        rows = mutate(fixture(), "work_mem", unit="MB")
        self.check(rows, rows, 2, "unexpected normalized unit")

    def test_nonstandard_block_profile(self):
        self.check(fixture(), mutate(fixture(), "shared_buffers", unit="16kB"),
                   2, "unexpected normalized unit")

    def test_invalid_log_unit(self):
        self.check(fixture(), mutate(fixture(), "log_min_duration_statement", unit="s"), 2, "value/unit")

    def test_invalid_wal_level(self):
        self.check(fixture(), mutate(fixture(), "wal_level", setting="unknown"), 2, "invalid wal_level")

    def test_invalid_sync_commit(self):
        self.check(fixture(), mutate(fixture(), "synchronous_commit", setting="unknown"), 2, "invalid synchronous_commit")

    def test_empty_header(self):
        self.write(self.approved, fixture())
        self.observed.write_text("", encoding="utf-8")
        self.invoke(2, "unexpected CSV header")

    def test_wrong_header(self):
        self.write(self.approved, fixture())
        self.write(self.observed, fixture(), fields=FIELDS[:-1])
        self.invoke(2, "unexpected CSV header")

    def test_extra_column(self):
        self.write(self.approved, fixture())
        self.write(self.observed, fixture())
        with self.observed.open("a", encoding="utf-8") as handle:
            handle.write("extra,column\n")
        self.invoke(2, "malformed row")

    def test_bad_csv_quote(self):
        self.write(self.approved, fixture())
        self.observed.write_text(",".join(FIELDS) + '\n"unterminated', encoding="utf-8")
        self.invoke(2)

    def test_invalid_utf8(self):
        self.write(self.approved, fixture())
        self.observed.write_bytes(b"\xff")
        self.invoke(2)

    def test_oversized_file(self):
        self.write(self.approved, fixture())
        self.observed.write_bytes(b"x" * (MODULE.MAX_BYTES + 1))
        self.invoke(2, "regular CSV")

    def test_symlink_rejected(self):
        self.write(self.approved, fixture())
        self.observed.symlink_to(self.approved)
        self.invoke(2, "regular CSV")

    def test_missing_file(self):
        self.write(self.approved, fixture())
        self.invoke(2)

    def test_directory_rejected(self):
        self.write(self.approved, fixture())
        self.observed.mkdir()
        self.invoke(2, "regular CSV")


if __name__ == "__main__":
    unittest.main()
