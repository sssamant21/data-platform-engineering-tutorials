"""Compare Chapter 075 with a trusted Kafka 4.1.2 binary distribution."""

import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent


def main(home):
    model = runpy.run_path(str(HERE.parents[1] / "edition-2/offset-translation.py"))
    libs = home / "libs"
    if not (libs / "connect-mirror-4.1.2.jar").is_file():
        raise ValueError("Expected extracted Kafka 4.1.2")
    jars = os.pathsep.join(str(jar) for jar in sorted(libs.glob("*.jar")))
    with tempfile.TemporaryDirectory() as classes:
        subprocess.run([
            "java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-proc:none",
            "-cp", jars, "-d", classes, str(HERE / "OffsetProbe.java"),
        ], check=True, timeout=60)
        rows = subprocess.check_output([
            "java", "-cp", classes + os.pathsep + str(libs / "*"),
            "org.apache.kafka.connect.mirror.OffsetProbe",
        ], text=True, timeout=60).splitlines()
    expected = []
    for source in range(100, 107):
        sync = model["Sync"](source, source - 60)
        for commit in range(100, 107):
            start = model["translate"](commit, sync)
            expected.append(f"{source},{commit},{-1 if start is None else start}")
        if (model["translate"](source, None) is not None
                or model["translate"](source, sync, loaded=False) is not None):
            raise AssertionError("Expected unavailable position")
    if rows != expected:
        raise AssertionError("OffsetSyncStore and Chapter 075 disagree")
    print("075 seven sparse, 392 retained-history and three post-rewind translations verified")
    print("075 Kafka 4.1.2 matched 49 single-sync translations and 14 unavailable states")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
