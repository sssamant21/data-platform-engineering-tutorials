"""Check the lab scorecard and measured objectives before human review."""
import argparse
import csv
from datetime import datetime, timedelta
import json
from pathlib import Path
import re

HEADER = "gate_id,run_id,category,mandatory,target,observed,evidence_ref,result,owner,notes".split(",")
GATES = {f"DR{i:02}" for i in range(1,13)}
TIMES = ("incident_utc","verified_through_utc","first_ack","target_utc","second_start","second_ack")
CLOCKS = ("incident_ms","stable_start_ms","validated_ms")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def filled(s):
    return isinstance(s,str) and s.strip().lower() not in {
        "", "-", "pending", "unknown", "tbd", "n/a", "none", "not verified"}


def timestamp(s):
    require(isinstance(s,str) and re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?Z",s),
        "Use UTC timestamps ending in Z")
    return datetime.fromisoformat(s)


def review(stream, timing, run, rpo, rto, window):
    require(filled(run) and re.fullmatch("[A-Za-z0-9_-]{1,48}",run), "Invalid run ID")
    require(all(type(x) is int and x>=0 for x in (rpo,rto,window)) and 0<window<=rto,
            "Check objective seconds and stable window")
    rows = csv.DictReader(stream,strict=True)
    require(rows.fieldnames==HEADER,"Incorrect scorecard header")
    seen = set()
    for row in rows:
        key=row["gate_id"]
        require(None not in row and None not in row.values() and key in GATES and key not in seen,
                "Invalid, extra or duplicate gate")
        require(row["run_id"]==run and row["mandatory"]=="yes" and row["result"]=="PASS",
                "Incomplete gate or mismatched run: "+key)
        require(all(filled(row[k]) for k in ("category","target","observed","evidence_ref","owner")),
                "Missing evidence: "+key)
        seen.add(key)
    require(seen==GATES,"Missing mandatory gates")
    require(isinstance(timing,dict) and set(timing)=={"run_id",*TIMES,*CLOCKS}
            and timing["run_id"]==run,"Wrong timing record")
    incident,through,first,target,start,second = [timestamp(timing[k]) for k in TIMES]
    require(first<target<start<=second<=incident,"Invalid historical recovery boundary")
    require(second<=through<=incident,"Verified point must cover the second acknowledgment and precede or equal the incident")
    gap=incident-through
    require(gap<=timedelta(seconds=rpo),"Recovery point objective missed")
    require(all(type(timing[k]) is int and timing[k]>=0 for k in CLOCKS),"Invalid monotonic clock")
    begin,stable,end = [timing[k] for k in CLOCKS]
    require(begin<=stable and end-stable>=window*1000,"Insufficient stable service window")
    require(end-begin<=rto*1000,"Recovery time objective missed")
    return dict(run_id=run,gates=len(seen),gap_seconds=gap.total_seconds(),
                elapsed_ms=end-begin,decision="Human evidence review and signoff required")


def unique(pairs):
    data=dict(pairs)
    require(len(data)==len(pairs),"Duplicate timing key")
    return data


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("scorecard",type=Path)
    p.add_argument("timing",type=Path)
    p.add_argument("--run",required=True)
    for flag in ("rpo","rto","window"):
        p.add_argument("--"+flag,required=True,type=int,help="seconds")
    a=p.parse_args()
    try:
        with a.scorecard.open(encoding="utf-8-sig",newline="") as f:
            print(json.dumps(review(f,json.loads(a.timing.read_text(encoding="utf-8-sig"),
                object_pairs_hook=unique),a.run,a.rpo,a.rto,a.window)))
    except (ValueError,OverflowError,OSError,csv.Error) as e:
        p.error(str(e))
