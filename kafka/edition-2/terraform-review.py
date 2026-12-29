"""Offline teaching model. Never feed real state or plan files to this lab."""
from copy import deepcopy

# Synthetic, reduced resource_changes entries. Only the address and actions
# follow Terraform's plan JSON shape. The inventory is separate evidence.
DISK = "aws_ebs_volume.broker_2"
TOPIC = "kubernetes_manifest.orders"
ALARM = "aws_cloudwatch_metric_alarm.lag"
CHANGES = [
    {"address": DISK, "change": {"actions": ["delete", "create"]}},
    {"address": TOPIC, "change": {"actions": ["update"]}},
    {"address": ALARM, "change": {"actions": ["no-op"]}},
]
# (canonical identity, approved writer, observed writers)
INVENTORY = {
    DISK: ("aws/lab-account/us-east-1/vol-demo2", "tf-lab", ["tf-lab"]),
    TOPIC: ("k8s/lab-7/streaming/KafkaTopic/orders", "argo-cd", ["tf-lab", "argo-cd"]),
    ALARM: ("aws/lab-account/us-east-1/alarm/lag", "tf-lab", ["tf-lab"]),
}
KNOWN = {("no-op",), ("create",), ("update",), ("delete",),
         ("delete", "create"), ("create", "delete")}


def review(changes, inventory):
    findings = []
    seen = set()
    objects = set()
    if not isinstance(inventory, dict) or not inventory:
        return ["missing inventory"]
    if not isinstance(changes, list) or not changes:
        return ["missing changes"]
    for row in changes:
        if not isinstance(row, dict):
            findings.append("invalid row")
            continue
        address = row.get("address")
        if not isinstance(address, str) or address not in inventory:
            findings.append("unmapped address")
            continue
        if not address.strip() or address != address.strip():
            findings.append("invalid address")
        if address in seen:
            findings.append(f"{address} duplicate address")
        seen.add(address)
        entry = inventory[address]
        if not isinstance(entry, (tuple, list)) or len(entry) != 3:
            findings.append(f"{address} malformed inventory")
            continue
        identity, owner, writers = entry
        if not isinstance(identity, str) or not identity.strip() or identity != identity.strip() or identity in objects:
            findings.append(f"{address} missing or duplicate identity")
        else:
            objects.add(identity)
        if owner != "tf-lab" or writers != ["tf-lab"]:
            findings.append(f"{address} ownership conflict")
        change = row.get("change")
        actions = change.get("actions") if isinstance(change, dict) else None
        if (not isinstance(actions, list) or
                not all(isinstance(a, str) for a in actions) or
                tuple(actions) not in KNOWN):
            findings.append(f"{address} unknown actions")
        elif "delete" in actions:
            findings.append(f"{address} destructive {' then '.join(actions)}")
    if seen != set(inventory):
        findings.append("inventory coverage mismatch")
    return findings


def tests():
    disk = {DISK: (INVENTORY[DISK][0], "tf-lab", ["tf-lab"])}
    for actions, held in [
        (["delete", "create"], True), (["create", "delete"], True),
        (["delete"], True), (["update"], False), (["no-op"], False),
        (["create"], False), (["future"], True), ([], True), (None, True),
    ]:
        row = {"address": DISK, "change": {"actions": actions}}
        if bool(review([row], disk)) != held:
            raise AssertionError(actions)
    clean = deepcopy(CHANGES)
    clean[0]["change"]["actions"] = ["no-op"]
    owned = {**disk, ALARM: INVENTORY[ALARM]}
    pair = [clean[0], clean[2]]
    cases = [
        (clean, INVENTORY, "ownership conflict"),
        (pair, INVENTORY, "coverage mismatch"),
        (pair + pair, owned, "duplicate address"),
        (pair, {DISK: owned[DISK], ALARM: owned[DISK]}, "duplicate identity"),
        (clean, owned, "unmapped address"),
        ([], owned, "missing changes"),
        ([{"address": DISK}], disk, "unknown actions"),
    ]
    for rows, evidence, reason in cases:
        if not any(reason in item for item in review(rows, evidence)):
            raise AssertionError(reason)
    if review(pair, owned):
        raise AssertionError("clean pair")
    print("PASS 17 checks")


if __name__ == "__main__":
    tests()
    findings = review(CHANGES, INVENTORY)
    for finding in findings:
        print("HOLD", finding)
    print("Decision:", "HOLD" if findings else "CONTINUE REVIEW")
