"""Chapter 021. Offline, single-partition, time-only exercise. Python 3.11+."""
from bisect import bisect_right

# Minutes since midnight UTC on a single day. All records use broker append time.
# Base offset -> largest timestamp for each closed segment.
CLOSED = {100: 9 * 60 + 48, 200: 10 * 60 + 28}
ACTIVE = 300
END = 340
# Simplified absolute offset -> byte position in the first segment.
ANCHORS = {120: 8192, 150: 20480, 180: 32768}


def seek(offset):
    if not 100 <= offset < 200:
        raise ValueError("the supplied index covers only offsets 100 through 199")
    keys = sorted(ANCHORS)
    i = bisect_right(keys, offset) - 1
    return (100, 0) if i < 0 else (keys[i], ANCHORS[keys[i]])


def log_start(check_minute, retention=60):
    """Model one successful scan of the original snapshot, oldest first."""
    if not 0 <= check_minute < 1440 or retention < -1:
        raise ValueError("invalid check minute or retention")
    for base, latest in sorted(CLOSED.items()):
        if retention == -1 or check_minute - latest <= retention:
            return base
    return ACTIVE


def replay(position, start):
    if not start <= position <= END:
        return "outside range"
    return "at end" if position == END else "available"


if __name__ == "__main__":
    offset, byte = seek(167)
    print(f"Seek 167 from offset {offset} at byte {byte}")
    for minute in (630, 645, 650, 690):
        start = log_start(minute)
        print(f"{minute // 60:02d}:{minute % 60:02d} UTC | start {start} | "
              f"position 167 {replay(167, start)}")
