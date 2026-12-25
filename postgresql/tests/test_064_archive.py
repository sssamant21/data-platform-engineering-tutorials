from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch

archive = runpy.run_path(str(Path(__file__).resolve().parents[1]/"scripts/064-archive.py"))["archive"]


class Archive(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.base = Path(t.name).resolve()
        self.root = self.base/"archive"
        self.root.mkdir(mode=0o700)
        self.name = "00000001000000000000000A"
        self.src, self.dest = self.base/self.name, self.root/self.name
        self.src.write_bytes(b"synthetic")

    def send(self):
        archive(self.src, self.name, self.root)

    def tearDown(self):
        self.assertFalse(list(self.root.glob(".pending-*")))

    def test_publish(self):
        self.send()
        self.assertEqual(self.dest.read_bytes(), b"synthetic")
        self.assertEqual(self.dest.stat().st_mode & 0o777, 0o600)

    def test_retry(self):
        self.send()
        inode = self.dest.stat().st_ino
        self.send()
        self.assertEqual(self.dest.stat().st_ino, inode)

    def test_concurrent_identical(self):
        with ThreadPoolExecutor(4) as pool:
            list(pool.map(lambda _:self.send(), range(8)))
        self.assertEqual(self.dest.read_bytes(),b"synthetic")

    def test_collision(self):
        for old in (b"synthetiC", b"syn", b"synthetic-extra"):
            self.dest.write_bytes(old)
            self.assertRaises(ValueError,self.send)
            self.assertEqual(self.dest.read_bytes(),old)

    def test_other_files(self):
        for name in ("00000002.history",self.name+".00000028.backup",self.name+".partial"):
            path=self.base/name
            path.write_bytes(b"history")
            archive(path,name,self.root)
            self.assertEqual((self.root/name).read_bytes(),b"history")

    def test_bad_name(self):
        self.assertRaises(ValueError,archive,self.src,"../"+self.name,self.root)

    def test_mismatch(self):
        self.assertRaises(ValueError,archive,self.src,"00000002.history",self.root)

    def test_empty(self):
        self.src.write_bytes(b"")
        self.assertRaises(ValueError,self.send)

    def test_permissions(self):
        self.root.chmod(0o755)
        self.assertRaises(ValueError,self.send)

    def test_redirected_archive(self):
        link=self.base/"link"
        link.symlink_to(self.root)
        self.assertRaises(ValueError,archive,self.src,self.name,link)

    def test_existing_link(self):
        self.dest.symlink_to(self.src)
        self.assertRaises(OSError,self.send)

    def test_source_link(self):
        self.src.unlink()
        self.src.symlink_to(Path(__file__).resolve())
        self.assertRaises(OSError,self.send)

    def test_publish_error(self):
        with patch("os.link",side_effect=OSError):
            self.assertRaises(OSError,self.send)
        self.assertFalse(self.dest.exists())

    def test_sync_error(self):
        with patch("os.fsync",side_effect=OSError):
            self.assertRaises(OSError,self.send)
        self.assertFalse(self.dest.exists())

    def test_directory_sync_retry(self):
        with patch("os.fsync",side_effect=[None,OSError()]):
            self.assertRaises(OSError,self.send)
        self.send()
        self.assertEqual(self.dest.read_bytes(),b"synthetic")


class FlushBoundary(unittest.TestCase):
    """Keep both lab expressions consistent with the PG18 boundary probe."""

    def test_flush_file_uses_last_covered_byte(self):
        sql = Path(__file__).resolve().parents[1] / "labs/sql"
        for script, sample, alias in (
            ("064-markers.sql", "first_flush", "first_segment"),
            ("064-markers.sql", "second_flush", "second_segment"),
            ("066-incident.sql", "final_flush", "final_segment"),
        ):
            with self.subTest(sample=sample):
                text = " ".join((sql/script).read_text().split())
                self.assertIn(f"pg_current_wal_flush_lsn() AS {sample}", text)
                self.assertIn(
                    f"pg_walfile_name(:'{sample}'::pg_lsn - 1::numeric) AS {alias}", text)
