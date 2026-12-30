"""Test the actual recovery fixture guards without starting Kafka or sleeping."""

import runpy
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock, patch

HERE = Path(__file__).resolve().parent
COURSE = HERE.parents[1] / "edition-2"
CASES = runpy.run_path(str(HERE / "cases.py"))


class StopProbe(Exception):
    """Stop before publication or during the first paused poll."""


class Guards(unittest.TestCase):
    def test_writer_pause(self):
        cutover = CASES["cutover"]
        with tempfile.TemporaryDirectory() as directory:
            lab = Mock(root=Path(directory))
            with patch.dict(cutover.__globals__, topic=Mock(), producer=Mock(side_effect=StopProbe)):
                with self.assertRaises(StopProbe):
                    cutover(lab, COURSE, self.assertTrue, None)
            with closing(sqlite3.connect(lab.root / "authority.db")) as db:
                self.assertEqual(db.execute("SELECT * FROM owner").fetchall(), [("west", 2)])
                self.assertEqual(db.execute("SELECT * FROM events").fetchall(), [("baseline", "ok", 1)])

    def test_transitions(self):
        transition = CASES["transition"]
        with closing(sqlite3.connect(":memory:")) as db:
            db.executescript("CREATE TABLE owner(site TEXT, epoch INTEGER);"
                             "INSERT INTO owner VALUES('east',1);")
            def state():
                return db.execute("SELECT * FROM owner").fetchall()
            for old, epoch, new, result in (
                    ("east", 1, "paused", 2), ("paused", 2, "west", 2),
                    ("west", 2, "paused", 3), ("paused", 3, "east", 3)):
                for wrong in {"paused", "east", "west", "unknown"} - {new}:
                    self.assertRaises(ValueError, transition, db, old, epoch, wrong)
                self.assertRaises(ValueError, transition, db, old, True, new)
                self.assertEqual(state(), [(old, epoch)])
                transition(db, old, epoch, new)
                self.assertRaises(ValueError, transition, db, old, epoch, new)
                self.assertEqual(state(), [(new, result)])

    def test_complete_copy(self):
        verify = CASES["verify_copy"]
        rows = [("a", "paid"), ("b", "sent")]
        def message(i, key, value):
            m = Mock()
            m.offset.return_value = i
            m.key.return_value = key.encode()
            m.value.return_value = value.encode()
            return m
        good = [message(i, *row) for i, row in enumerate(rows)]
        c = Mock()
        for bounds, records in [
                ([(0, 2), (0, 2)], good),
                ([(0, 3)], good), ([(1, 2)], good), ([(0, 1)], good),
                ([(0, 2), (0, 3)], good), ([(0, 2), (1, 2)], good),
                ([(0, 2)], good[::-1]),
                ([(0, 2)], [good[0], message(2, *rows[1])]),
                ([(0, 2)], [good[0], message(1, "b", "changed")]),
                ([(0, 2)], [good[0], message(1, "wrong", "sent")])]:
            c.get_watermark_offsets.side_effect = bounds
            with patch.dict(verify.__globals__, take=Mock(return_value=records)):
                if bounds == [(0, 2), (0, 2)]:
                    verify(c, "copy", rows)
                else:
                    self.assertRaises(ValueError, verify, c, "copy", rows)

    def test_cleanup(self):
        game = CASES["game"]
        for event in ("on_revoke", "on_lost", None):
            with self.subTest(event=event):
                consumer = Mock()
                consumer.assignment.return_value = ["partition0"]
                consumer.poll.return_value = None

                def stop(*args):
                    # Even if the partition list looks identical after reassignment,
                    # the revoked or lost ownership must invalidate this drill.
                    if event:
                        callback = consumer.subscribe.call_args.kwargs[event]
                        callback(consumer, consumer.assignment())
                    raise StopProbe

                def join(ready):
                    self.assertTrue(ready())
                    consumer.poll.side_effect = stop

                with patch.dict(
                    game.__globals__, topic=Mock(), producer=Mock(), time=Mock(monotonic=lambda: 0),
                    reader=Mock(return_value=consumer), submit=Mock(side_effect=[0, 1]),
                ):
                    with self.assertRaises(StopProbe):
                        game(Mock(), COURSE, self.assertTrue, join)
                consumer.pause.assert_called_once_with(["partition0"])
                if event:
                    consumer.resume.assert_not_called()
                else:
                    consumer.resume.assert_called_once_with(["partition0"])


if __name__ == "__main__":
    unittest.main()
