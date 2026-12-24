"""Teaching example: retry complete Serializable transactions, never individual SQL.

connect() returns a fresh, exclusively owned Psycopg 3 connection with
autocommit=False and IDLE transaction status. work(cursor) reruns decision
reads and performs transactional SQL only. It must not commit, roll back,
catch and suppress database errors, or cause external side effects.
No driver installation, credentials, connection pool or live DB is included.
"""
import math
import random
import time

RETRYABLE_SQLSTATES = frozenset({"40001", "40P01"})


class CommitOutcomeUnknown(RuntimeError):
    """COMMIT did not yield an acknowledged outcome; reconcile before replay."""


class TransactionCleanupError(RuntimeError):
    """Cleanup failed; outcome identifies whether COMMIT was acknowledged."""

    def __init__(self, action, outcome):
        super().__init__(f"{action} failed; transaction outcome={outcome}; do not blindly replay")
        self.outcome = outcome


class TransactionContractError(RuntimeError):
    """Callback/factory violated the transaction boundary; inspect outcome."""


def _status(connection):
    # Psycopg 3 exposes pq.TransactionStatus (IntEnum) via Connection.info.
    return connection.info.transaction_status.name


def _rollback(connection):
    try:
        connection.rollback()
        if _status(connection) != "IDLE":
            raise RuntimeError("Rollback did not restore IDLE")
    except Exception as cleanup:
        raise TransactionCleanupError("rollback", "unknown") from cleanup


def _attempt(connect, work):
    # Deliberately outside the retry classification: the factory owns any
    # partial connection allocation and is responsible for cleaning it up.
    connection = connect()
    outcome = "unknown"
    try:
        if connection.autocommit or _status(connection) != "IDLE":
            raise TransactionContractError("Require a fresh IDLE non-autocommit connection")
        outcome = "not_committed"
        try:
            with connection.cursor() as cursor:
                cursor.execute("SET TRANSACTION ISOLATION LEVEL SERIALIZABLE, READ WRITE")
                cursor.execute("SET LOCAL statement_timeout = '5s'")
                cursor.execute("SET LOCAL lock_timeout = '1s'")
                result = work(cursor)
        except Exception as error:
            if _status(connection) == "IDLE":
                # A callback that ended its transaction is not safe to retry.
                outcome = "unknown"
                raise TransactionContractError("Transaction ended before helper COMMIT") from error
            outcome = "unknown"
            _rollback(connection)
            outcome = "aborted"
            if getattr(error, "sqlstate", None) in RETRYABLE_SQLSTATES:
                return False, error
            raise

        status = _status(connection)
        if status != "INTRANS":
            outcome = "unknown"
            if status == "INERROR":
                _rollback(connection)
                outcome = "aborted"
            raise TransactionContractError("Expected healthy open transaction before COMMIT")

        # After COMMIT starts, assume uncertainty until success or a known abort.
        outcome = "unknown"
        try:
            connection.commit()
        except Exception as error:
            if getattr(error, "sqlstate", None) in RETRYABLE_SQLSTATES:
                outcome = "aborted"
                _rollback(connection)
                return False, error
            # Deferred integrity violations may be definitively rejected; this
            # conservative teaching helper does not classify other COMMIT errors.
            raise CommitOutcomeUnknown("COMMIT not acknowledged; reconcile before replay") from error
        outcome = "committed"
        return True, result
    finally:
        try:
            connection.close()
        except Exception as cleanup:
            # Even a retryable SQLSTATE from close must never trigger replay.
            raise TransactionCleanupError("close", outcome) from cleanup


def run_serializable(connect, work, *, max_attempts=3, base_delay=0.05,
                     max_delay=0.5, sleep=time.sleep, random_value=random.random):
    if isinstance(max_attempts, bool) or not isinstance(max_attempts, int) or not 1 <= max_attempts <= 10:
        raise ValueError("Teaching helper accepts 1..10 total attempts")
    if not math.isfinite(base_delay) or not math.isfinite(max_delay) or not 0 <= base_delay <= max_delay:
        raise ValueError("Require finite 0 <= base_delay <= max_delay")
    for attempt in range(1, max_attempts + 1):
        committed, result = _attempt(connect, work)
        if committed:
            return result
        if attempt == max_attempts:
            raise result
        # Only a known abort whose rollback and close succeeded reaches jitter.
        fraction = random_value()
        if not 0 <= fraction <= 1:
            raise ValueError("Jitter source must return 0..1")
        sleep(min(max_delay, base_delay * 2 ** (attempt - 1)) * fraction)
