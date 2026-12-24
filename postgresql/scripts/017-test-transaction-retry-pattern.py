#!/usr/bin/env python3
"""Dependency-free deterministic tests; no PostgreSQL/driver/network access."""
import runpy
from pathlib import Path
from types import SimpleNamespace
import unittest

M = runpy.run_path(str(Path(__file__).with_name("017-transaction-retry-pattern.py")))
run = M["run_serializable"]
Unknown = M["CommitOutcomeUnknown"]
Cleanup = M["TransactionCleanupError"]
Contract = M["TransactionContractError"]


class DBError(Exception):
    def __init__(self, sqlstate):
        self.sqlstate = sqlstate


class Connection:
    def __init__(self, events, *, status="IDLE", autocommit=False,
                 commit_error=None, rollback_error=None, close_error=None):
        self.log = events
        self.autocommit = autocommit
        self.info = SimpleNamespace(transaction_status=SimpleNamespace(name=status))
        self.commit_error = commit_error
        self.rollback_error = rollback_error
        self.close_error = close_error

    def status(self, value):
        self.info.transaction_status.name = value

    def cursor(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.log.append("cursor_close")

    def execute(self, sql):
        self.log.append(sql)
        self.status("INTRANS")

    def commit(self):
        self.log.append("commit")
        self.status("IDLE")
        if self.commit_error:
            raise self.commit_error

    def rollback(self):
        self.log.append("rollback")
        if self.rollback_error:
            raise self.rollback_error
        self.status("IDLE")

    def close(self):
        self.log.append("close")
        if self.close_error:
            raise self.close_error


class RetryTests(unittest.TestCase):
    def setUp(self):
        self.events = []
        self.connections = []

    def connect(self, **kwargs):
        self.events.append("connect")
        c = Connection(self.events, **kwargs)
        self.connections.append(c)
        return c

    def invoke(self, connect, work, **kwargs):
        return run(connect, work, sleep=lambda delay: self.events.append(("sleep", delay)),
                   random_value=lambda: 0.5, **kwargs)

    def work(self, cursor):
        cursor.execute("decision read")
        return "accepted"

    def test_commit_success_and_cleanup_order(self):
        self.assertEqual(self.invoke(self.connect, self.work), "accepted")
        self.assertEqual(self.events[-3:], ["cursor_close", "commit", "close"])
        self.assertTrue(self.events[1].startswith("SET TRANSACTION ISOLATION LEVEL SERIALIZABLE"))

    def test_statement_retry_rereads(self):
        for state in ("40001", "40P01"):
            with self.subTest(state=state):
                self.events.clear()
                self.connections.clear()
                def work(cursor):
                    cursor.execute("decision read")
                    if len(self.connections) == 1:
                        cursor.status("INERROR")
                        raise DBError(state)
                    return "fresh outcome"
                self.assertEqual(self.invoke(self.connect, work), "fresh outcome")
                self.assertEqual(self.events.count("decision read"), 2)
                self.assertEqual(self.events.count("connect"), 2)
                i = self.events.index("rollback")
                self.assertEqual(self.events[i:i+3], ["rollback", "close", ("sleep", 0.025)])

    def test_commit_retry_rereads(self):
        def connect():
            return self.connect(commit_error=DBError("40001") if not self.connections else None)
        self.assertEqual(self.invoke(connect, self.work), "accepted")
        self.assertEqual(self.events.count("commit"), 2)
        self.assertEqual(self.events.count("decision read"), 2)
        self.assertEqual(self.events.count("rollback"), 1)

    def test_exhaustion(self):
        def connect():
            return self.connect(commit_error=DBError("40P01"))
        with self.assertRaises(DBError):
            self.invoke(connect, self.work, max_attempts=2)
        self.assertEqual(self.events.count("connect"), 2)
        self.assertEqual(sum(isinstance(x, tuple) for x in self.events), 1)

    def test_nonretryable_statement(self):
        for state in ("23505", "55P03", "57014", "25P02", "08006", None):
            with self.subTest(state=state):
                self.events.clear()
                self.connections.clear()
                def work(cursor):
                    cursor.status("INERROR")
                    raise DBError(state)
                with self.assertRaises(DBError):
                    self.invoke(self.connect, work)
                self.assertEqual(self.events.count("connect"), 1)
                self.assertEqual(self.events[-2:], ["rollback", "close"])

    def test_unknown_commit_never_replayed(self):
        for state in ("08006", None, "23505"):
            with self.subTest(state=state):
                self.events.clear()
                self.connections.clear()
                with self.assertRaises(Unknown):
                    self.invoke(lambda: self.connect(commit_error=DBError(state)), self.work)
                self.assertEqual(self.events.count("connect"), 1)
                self.assertEqual(self.events[-2:], ["commit", "close"])

    def test_close_after_commit_is_committed(self):
        with self.assertRaises(Cleanup) as caught:
            self.invoke(lambda: self.connect(close_error=DBError("40001")), self.work)
        self.assertEqual(caught.exception.outcome, "committed")
        self.assertEqual(self.events.count("connect"), 1)

    def test_close_after_abort_never_replayed(self):
        with self.assertRaises(Cleanup) as caught:
            self.invoke(lambda: self.connect(commit_error=DBError("40001"),
                                             close_error=DBError("40001")), self.work)
        self.assertEqual(caught.exception.outcome, "aborted")
        self.assertEqual(self.events.count("connect"), 1)

    def test_rollback_failure_never_replayed(self):
        with self.assertRaises(Cleanup):
            self.invoke(lambda: self.connect(commit_error=DBError("40001"),
                                             rollback_error=DBError("40P01")), self.work)
        self.assertEqual(self.events.count("connect"), 1)
        self.assertEqual(self.events[-1], "close")

    def test_factory_error_never_replayed(self):
        def connect():
            self.events.append("factory_error")
            raise DBError("40001")
        with self.assertRaises(DBError):
            self.invoke(connect, self.work)
        self.assertEqual(self.events, ["factory_error"])

    def test_invalid_factory_state(self):
        for config in ({"status": "INTRANS"}, {"autocommit": True}, {"status": "INERROR"}):
            with self.subTest(config=config):
                self.events.clear()
                with self.assertRaises(Contract):
                    self.invoke(lambda: self.connect(**config), self.work)
                self.assertEqual(self.events, ["connect", "close"])

    def test_callback_ends_or_aborts_transaction(self):
        for status in ("IDLE", "INERROR"):
            with self.subTest(status=status):
                self.events.clear()
                def work(cursor):
                    cursor.status(status)
                    return "not a committed result"
                with self.assertRaises(Contract):
                    self.invoke(self.connect, work)
                self.assertNotIn("commit", self.events)
                self.assertEqual(self.events[-1], "close")

    def test_invalid_configuration(self):
        for config in ({"max_attempts": 0}, {"max_attempts": 11}, {"max_attempts": True},
                       {"base_delay": -1}, {"base_delay": float("nan")}, {"max_delay": 0.01}):
            with self.subTest(config=config):
                with self.assertRaises(ValueError):
                    self.invoke(self.connect, self.work, **config)
        self.assertEqual(self.events, [])

    def test_invalid_jitter(self):
        with self.assertRaises(ValueError):
            run(lambda: self.connect(commit_error=DBError("40001")), self.work,
                random_value=lambda: float("nan"), sleep=lambda _: self.fail("sleep not expected"))
        self.assertEqual(self.events[-2:], ["rollback", "close"])


if __name__ == "__main__":
    unittest.main()
