"""Offline scoring of synthetic observations. Never connects to Kafka."""
import csv
import sys
from pathlib import Path

FIELDS = ["event_id", "writer", "sent_s", "ack_s", "received_s"]
EXPECTED = {f"E{i+1:02}": i * 10 for i in range(12)}


def continuity(rows):
    seen = set()
    received = []
    for row in rows:
        if set(row) != set(FIELDS) or None in row.values():
            raise ValueError("Malformed row")
        event = row["event_id"]
        if event not in EXPECTED or event in seen:
            raise ValueError("Unexpected or duplicate ID")
        seen.add(event)
        if any(not row[k].isascii() or not row[k].isdecimal() for k in FIELDS[2:]):
            raise ValueError("Use unsigned whole seconds")
        sent, ack, end = (int(row[k]) for k in FIELDS[2:])
        if sent != EXPECTED[event] or row["writer"] != ("v1" if sent < 20 else "v2"):
            raise ValueError("Unexpected schedule or writer")
        if not (sent <= ack <= sent + 2 and sent <= end <= sent + 5):
            raise ValueError("Delivery target missed")
        received.append(end)
    if seen != set(EXPECTED):
        raise ValueError("Missing ID")
    received.sort()
    gap = max(b - a for a, b in zip(received, received[1:]))
    if gap > 13:
        raise ValueError("Receipt gap too large")
    return gap


def review(old_login, old_session, new_login, red_write, blue_write):
    """Evaluate fixed scenario labels supplied by the exercise author."""
    return (old_login == "authentication-failed"
            and old_session == "closed-confirmed"
            and new_login == "authenticated"
            and red_write == "acknowledged-and-received"
            and blue_write == "topic-denied")


def main():
    try:
        with Path(__file__).with_name("rotation-events.csv").open(
                newline="", encoding="utf-8") as stream:
            reader = csv.DictReader(stream, strict=True)
            if reader.fieldnames != FIELDS:
                raise ValueError("Unexpected header")
            gap = continuity(reader)
    except (OSError, csv.Error, ValueError):
        print("HOLD: inspect event file, identities and timing")
        return 1
    print(f"12 unique scheduled events | largest receipt gap: {gap} s")
    for label, session in [("A", "unknown"), ("B", "closed-confirmed")]:
        ok = review("authentication-failed", session, "authenticated",
                    "acknowledged-and-received", "topic-denied")
        print(label, "scenario checks met" if ok else "HOLD")
    return 0


if __name__ == "__main__":
    sys.exit(main())
