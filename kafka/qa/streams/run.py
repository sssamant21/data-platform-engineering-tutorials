"""Run only on an isolated Linux host in a trusted checkout."""

from pathlib import Path
import hashlib, runpy, sys, tarfile, tempfile

HERE = Path(__file__).resolve().parent
COURSE = HERE.parents[1] / "edition-2"
runtime = runpy.run_path(str(HERE.parent / "recovery/run.py"))


def run(archive, root):
    with archive.open("rb") as f:
        runtime["check"](
            hashlib.file_digest(f, "sha512").hexdigest()
            == runpy.run_path(str(HERE.parent / "foundations/run.py"))["SHA512"],
            "archive",
        )
    with tarfile.open(archive) as tar:
        tar.extractall(root, filter="data")
    lab = runtime["Lab"](root, root / "kafka_2.13-4.1.2")
    try:
        lab.cluster("west", [10, 11, 12], [10, 11, 12])
        runpy.run_path(str(HERE / "cases.py"))["exercise"](
            lab, COURSE, runtime["check"], runtime["wait"]
        )
    finally:
        lab.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        run(Path(sys.argv[1]).resolve(), Path(directory))
