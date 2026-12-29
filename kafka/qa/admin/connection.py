"""070. Reuse the isolated listener, identity and authorization fixtures."""

from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
delivery = HERE.parent / "delivery"


def incident(root, *args):
    hosts = root / "hosts"
    hosts.write_text("127.0.0.1 localhost\n")
    source = root / "Lookup.java"
    source.write_text("""
import java.net.*;
class Lookup {
    public static void main(String[] args) throws Exception {
        if (!InetAddress.getByName("localhost").isLoopbackAddress()) throw new AssertionError();
        try {
            InetAddress.getByName("absent.test");
            throw new AssertionError();
        } catch (UnknownHostException expected) {
            System.out.println("070 isolated hosts file, loopback control and UnknownHostException");
        }
    }
}
""")
    subprocess.run(
        ["java", f"-Djdk.net.hosts.file={hosts}", source], check=True, timeout=30
    )
    access = runpy.run_path(str(delivery / "cases.py"))["access"]
    access(root, *args, HERE.parents[1] / "edition-2")
    print("070 TLS name, SCRAM, group and topic denials with successful controls")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d:
        runpy.run_path(str(delivery / "run.py"))["cluster"](
            Path(d), Path(sys.argv[1]).resolve(), incident
        )
