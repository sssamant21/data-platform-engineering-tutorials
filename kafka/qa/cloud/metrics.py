"""Synthetic one-minute Azure Monitor namespace totals."""

from pathlib import Path
import runpy
import math

lab = runpy.run_path(
    str(Path(__file__).resolve().parents[2] / "edition-2/azure-capacity.py")
)
names = ("IncomingBytes", "IncomingMessages", "OutgoingBytes", "OutgoingMessages")
minute = "2026-12-01T10:00:00Z"


def floor(rows):
    if not isinstance(rows, list):
        return None
    totals = {}
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("name"), dict):
            return None
        name = row["name"].get("value")
        series = row.get("timeseries")
        if (name not in names or name in totals or not isinstance(series, list)
                or len(series) != 1 or not isinstance(series[0], dict)):
            return None
        unit = "Bytes" if name.endswith("Bytes") else "Count"
        if row.get("errorCode") != "Success" or row.get("errorMessage") or row.get("unit") != unit:
            return None
        data = series[0].get("data")
        if (series[0].get("metadatavalues") != [] or not isinstance(data, list)
                or len(data) != 1 or not isinstance(data[0], dict)):
            return None
        point = data[0]
        total = point.get("total")
        if point.get("timeStamp") != minute:
            return None
        if type(total) is float:
            if not math.isfinite(total) or not total.is_integer() or abs(total) >= 2**53:
                return None
            total = int(total)
        if type(total) is not int or total < 0:
            return None
        totals[name] = total
    if set(totals) != set(names):
        return None
    return max(lab["minimum"]([totals[n] for n in names]))


def series(name, total, stamp=minute, dimensions=None):
    return {
        "name": {"value": name},
        "unit": "Bytes" if name.endswith("Bytes") else "Count",
        "errorCode": "Success",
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
    if floor([series(n, float(v)) for n, v in zip(names, lab["REQUESTED"], strict=True)]) != 6:
        raise RuntimeError("integral doubles")
    for i, row in enumerate(rows):
        for change in ({"unit": None}, {"unit": "Bytes" if i % 2 else "Count"},
                       {"errorCode": "BadRequest"}, {"errorCode": None},
                       {"errorMessage": "Incomplete result"}):
            if floor(rows[:i] + [row | change] + rows[i+1:]) is not None:
                raise RuntimeError("accepted an invalid unit or unsuccessful query")
    print("107 held 20 invalid unit or query status combinations")
    for replacement in (
        [{}], [None], [dict(rows[0], timeseries=[{}])],
        [series(names[0], True)], [series(names[0], 1.25)],
        [series(names[0], float("nan"))], [series(names[0], float("inf"))],
        [series(names[0], float(2**53))],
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
