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
