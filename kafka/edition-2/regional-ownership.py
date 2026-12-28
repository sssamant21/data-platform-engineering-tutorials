"""Sequential paper model only. No network, persistence or distributed lock."""
from dataclasses import dataclass

SITES = ("east", "west")


@dataclass(frozen=True)
class Evidence:
    old_paths_blocked: bool
    outcomes_reconciled: bool
    target_ready: bool
    starts_reviewed: bool


class Exercise:
    def __init__(self):
        self.owner = "east"
        self.epoch = 1
        self.destination = None
        self.accepted = {}

    def admit(self, site, epoch, event, content="original"):
        if site not in SITES or type(epoch) is not int or not isinstance(event, str) or not event.strip():
            raise ValueError("Check site, epoch and event ID")
        if type(content) is not str or not content.strip():
            raise ValueError("Supply event content")
        if site != self.owner or epoch != self.epoch:
            return "DENIED"
        if event in self.accepted:
            return "DUPLICATE" if self.accepted[event][2] == content else "CONFLICT"
        self.accepted[event] = (site, epoch, content)
        return "ACCEPTED"

    def pause(self, site, epoch):
        if site not in SITES or type(epoch) is not int or (site, epoch) != (self.owner, self.epoch):
            raise ValueError("Only the current owner can pause this exercise")
        self.destination = "west" if site == "east" else "east"
        self.owner = None
        self.epoch += 1

    def activate(self, site, epoch, proof):
        if not isinstance(proof, Evidence) or any(type(x) is not bool for x in vars(proof).values()):
            raise ValueError("Use explicit evidence flags")
        if (self.owner is not None or site not in SITES or site != self.destination
                or type(epoch) is not int or epoch != self.epoch or not all(vars(proof).values())):
            return "HOLD"
        self.owner = site
        self.destination = None
        return "ACTIVE"


if __name__ == "__main__":
    drill = Exercise()
    ready = Evidence(True, True, True, True)
    print("east e1", drill.admit("east", 1, "e1"))
    drill.pause("east", 1)
    print("west without proof", drill.activate("west", 2, Evidence(False, True, True, True)))
    print("west", drill.activate("west", 2, ready))
    print("old east", drill.admit("east", 1, "e2"))
    print("west e2", drill.admit("west", 2, "e2"))
    print("west retry", drill.admit("west", 2, "e2"))
    drill.pause("west", 2)
    print("east missing e2", drill.activate("east", 3, Evidence(True, False, True, True)))
    print("east", drill.activate("east", 3, ready))
    print("old east after return", drill.admit("east", 1, "e3"))
    print("current east", drill.admit("east", 3, "e3"))
