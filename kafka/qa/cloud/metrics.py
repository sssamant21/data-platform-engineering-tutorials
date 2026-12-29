"""Synthetic one-minute Azure Monitor namespace totals."""

from pathlib import Path
import runpy

lab = runpy.run_path(
    str(Path(__file__).resolve().parents[2] / "edition-2/azure-capacity.py")
)
names = ("IncomingBytes", "IncomingMessages", "OutgoingBytes", "OutgoingMessages")
minute = "2026-12-01T10:00:00Z"


def floor(rows):
    totals = {}
    for row in rows:
        name = row["name"]["value"]
        if name not in names or name in totals or len(row["timeseries"]) != 1:
            return None
        series = row["timeseries"][0]
        if series["metadatavalues"] or len(series["data"]) != 1:
            return None
        point = series["data"][0]
        if (
            point.get("timeStamp") != minute
            or type(point.get("total")) is not int
            or point["total"] < 0
        ):
            return None
        totals[name] = point["total"]
    if set(totals) != set(names):
        return None
    return max(lab["minimum"]([totals[n] for n in names]))


def series(name, total, stamp=minute, dimensions=None):
    return {
        "name": {"value": name},
        "timeseries": [
            {
                "metadatavalues": dimensions or [],
                "data": [{"timeStamp": stamp, "total": total}],
            }
        ],
    }


if __name__ == "__main__":
    rows = [series(n, v) for n, v in zip(names, lab["OBSERVED"], strict=True)]
    if floor(rows[::-1]) != 4 or max(lab["minimum"](lab["REQUESTED"])) != 6:
        raise RuntimeError("capacity")
    for replacement in (
        [],
        [rows[1]],
        [series(names[0], None)],
        [series(names[0], 1, "2026-12-01T10:01:00Z")],
        [series(names[0], 1, dimensions=["EntityName"])],
    ):
        if floor(rows[1:] + replacement) is not None:
            raise RuntimeError("accepted incomplete data")
    print(
        "107 synthetic series floor 4 TU, requested floor 6 TU, missing, duplicate, null, shifted and split data rejected"
    )
