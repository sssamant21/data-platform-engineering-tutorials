"""093. A local-file stand-in for the EBS address in the worksheet."""

import time, json, os, re, runpy, subprocess, sys, tempfile
from pathlib import Path

course = Path(__file__).resolve().parents[2] / "edition-2"


def check(ok, detail):
    if not ok:
        raise RuntimeError(detail)


def run(root, plugins):
    def tf(*args, blocked=False):
        result = subprocess.run(
            ["terraform", *args],
            text=True,
            capture_output=True,
            timeout=45,
            cwd=root,
            env={
                "HOME": str(root),
                "PATH": os.environ["PATH"],
                "CHECKPOINT_DISABLE": "1",
                "TF_IN_AUTOMATION": "1",
            },
        )
        if blocked:
            check(
                result.returncode != 0
                and "acquiring the state lock" in (result.stderr + result.stdout),
                ("lock", result.returncode, result.stderr[:360], result.stdout[:180]),
            )
        elif result.returncode:
            raise RuntimeError(result.stderr[:850])
        return result.stdout

    source = next(course.glob("093-*md")).read_text()
    (move,) = re.findall(r"```(?:hcl|terraform)\n(moved .*?)```", source, re.S)
    builtin = plugins is None
    kind = "terraform_data" if builtin else "local_file"
    move = move.replace("aws_ebs_volume.", kind + ".")
    base = """terraform {
  required_providers {
    local = {
      source = "hashicorp/local"
      version = "2.5.3"
    }
  }
}
resource "local_file" "old_name" {
  filename = "data.txt"
  content = "orders"
}
"""
    if builtin:
        base = 'resource "terraform_data" "old_name" {\n  input = "orders"\n}\n'
    path = root / "main.tf"
    path.write_text(base)
    init_args = [] if builtin else ["-plugin-dir=" + str(plugins)]
    tf("init", "-input=false", *init_args)
    tf("apply", "-input=false", "-auto-approve")

    def resource():
        return json.loads(tf("show", "-json"))["values"]["root_module"]["resources"][0]

    before = resource()
    inode = None if builtin else (root / "data.txt").stat().st_ino
    with subprocess.Popen(
        ["terraform", "console", "-no-color"],
        cwd=root,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env={"HOME": str(root), "PATH": os.environ["PATH"], "CHECKPOINT_DISABLE": "1"},
    ) as owner:
        try:
            for _ in range(100):
                if (root / ".terraform.tfstate.lock.info").exists():
                    break
                time.sleep(0.1)
            check(
                owner.poll() is None
                and (root / ".terraform.tfstate.lock.info").exists(),
                "console lock",
            )
            tf("plan", "-input=false", "-lock-timeout=0s", "-no-color", blocked=True)
        finally:
            owner.communicate(input=b"exit\n", timeout=15)
    path.write_text(base.replace("old_name", "broker_2") + move)
    tf("validate")

    def plan(*args):
        tf("plan", "-out=plan", "-input=false", *args)
        changes = json.loads(tf("show", "-json", "plan"))["resource_changes"]
        check(len(changes) == 1, "inventory")
        return changes[0]

    row = plan()
    address = kind + ".broker_2"
    review = runpy.run_path(str(course / "terraform-review.py"))["review"]
    identity = "terraform_data/" + before["values"]["id"] if builtin else "file/data.txt"
    owner = {address: (identity, "tf-lab", ["tf-lab"])}
    check(
        row["previous_address"] == before["address"] == kind + ".old_name"
        and row["change"]["actions"] == ["no-op"]
        and not review([row], owner),
        "move",
    )
    tf("apply", "-input=false", "plan")
    after = resource()
    check(
        after["address"] == address
        and after["values"]["id"] == before["values"]["id"]
        and (builtin or (root / "data.txt").stat().st_ino == inode),
        "identity",
    )
    check(
        review([row], {address: (identity, "tf-lab", ["tf-lab", "argo-cd"])}),
        "ownership",
    )
    for replace in (False, True):
        if replace:
            marker = "  input" if builtin else "  filename"
            path.write_text(
                path.read_text().replace(
                    marker,
                    "  lifecycle { create_before_destroy = true }\n" + marker,
                )
            )
        row = plan("-replace=" + address)
        actions = ["create", "delete"] if replace else ["delete", "create"]
        check(
            row["change"]["actions"] == actions and review([row], owner), "replacement"
        )
    if builtin:
        print("093 terraform_data lock contention blocked, no-op move retained ID, both replacements and dual ownership held")
        return
    print(
        "093 local provider 2.5.3 lock contention blocked, previous address and no-op verified, file ID and inode retained, both replacement plans and dual ownership held"
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d:
        run(Path(d), None if sys.argv[1] == "--builtin" else Path(sys.argv[1]).resolve())
