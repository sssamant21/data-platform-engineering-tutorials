"""Tests for isolated clusters created by run.py."""

from contextlib import closing
import json
from pathlib import Path
import re
import runpy
import subprocess
import time

from confluent_kafka import Consumer, Producer, TopicPartition as TP
from confluent_kafka.admin import (
    NewTopic,
    ConfigResource,
    ResourceType,
    ConfigEntry,
    AlterConfigOpType,
    ConfigSource,
)

HERE = Path(__file__).resolve().parent
LAYOUT = [[10, 11, 12], [12, 10, 11]]


def settings(lab, kind, name):
    resource = ConfigResource(kind, str(name))
    return lab.admin.describe_configs([resource], request_timeout=10)[resource].result(
        15
    )


def config(lab, course, check, wait):
    key = "num.io.threads"

    def observed(i):
        entry = settings(lab, ResourceType.BROKER, i)[key]
        return int(entry.value), ConfigSource(entry.source).name

    def change(i, value):
        if i == "":
            lab.cli(
                [
                    "bin/kafka-configs.sh",
                    "--bootstrap-server",
                    lab.seed,
                    "--alter",
                    "--entity-type",
                    "brokers",
                    "--entity-default",
                    *(
                        ["--delete-config", key]
                        if value is None
                        else ["--add-config", f"{key}={value}"]
                    ),
                ]
            )
            return
        resource = ConfigResource(ResourceType.BROKER, str(i))
        op = AlterConfigOpType.DELETE if value is None else AlterConfigOpType.SET
        resource.add_incremental_config(
            ConfigEntry(
                key, None if value is None else str(value), incremental_operation=op
            )
        )
        lab.admin.incremental_alter_configs([resource], request_timeout=15)[
            resource
        ].result(20)

    static = (8, "STATIC_BROKER_CONFIG")
    default = (8, "DEFAULT_CONFIG")
    inherited = (10, "DYNAMIC_DEFAULT_BROKER_CONFIG")
    local = "DYNAMIC_BROKER_CONFIG"
    check(
        observed(11) == static and observed(12) == default, (observed(11), observed(12))
    )
    change("", 10)
    wait(lambda: all(observed(i) == inherited for i in (10, 11, 12)))
    change(10, 12)
    wait(lambda: observed(10) == (12, local))
    change(11, 14)
    wait(lambda: observed(11) == (14, local))
    report = lab.lesson(61)
    check("num.io.threads=10" in report and "num.io.threads=14" in report, "061 CLI")
    change(11, None)
    wait(lambda: observed(11) == inherited)
    check(observed(10) == (12, local) and observed(12) == inherited, "scope")
    change(10, None)
    change("", None)
    wait(
        lambda: observed(10) == static
        and observed(11) == static
        and observed(12) == default
    )
    print(
        "061 verified four configuration sources, 11 inherited 10, override 14, deletion restored inheritance, baseline restored"
    )


def create(lab, name, wait, layout=LAYOUT, overrides=None):
    spec = NewTopic(
        name,
        len(layout),
        replica_assignment=layout,
        config=overrides or {"min.insync.replicas": "2"},
    )
    lab.admin.create_topics([spec], request_timeout=20)[name].result(25)
    wait(lambda: healthy(lab, name, layout))


def healthy(lab, name, layout=LAYOUT, down=None):
    topic = lab.admin.list_topics(timeout=5).topics.get(name)
    return (
        topic
        and len(topic.partitions) == len(layout)
        and all(
            t.replicas == layout[i]
            and set(t.isrs) == set(layout[i]) - {down}
            and t.leader in t.isrs
            for i, t in topic.partitions.items()
        )
    )


def reader(lab, group):
    return Consumer(
        {
            **lab.cfg,
            "group.id": group,
            "enable.auto.commit": False,
            "auto.offset.reset": "error",
            "isolation.level": "read_committed",
        }
    )


def writer(lab):
    return Producer(
        {
            **lab.cfg,
            "acks": "all",
            "enable.idempotence": True,
            "message.timeout.ms": 18000,
        }
    )


def submit(p, topic, part, value, key=None):
    results = []
    p.produce(
        topic,
        value,
        key,
        partition=part,
        on_delivery=lambda e, m: results.append((e, m.offset())),
    )
    if p.flush(20) or len(results) != 1 or results[0][0]:
        raise RuntimeError(results)
    return results[0][1]


def offsets(lab, course, check, wait):
    topic = "orders-lab"
    group = "orders-index-lab"
    create(lab, topic, wait)
    producer = writer(lab)
    for part, end in enumerate([108, 204]):
        for i in range(end):
            producer.produce(topic, str(i), partition=part)
    check(not producer.flush(20), "seed records")
    parts = [TP(topic, p) for p in range(2)]
    cut = lab.root / "cut.json"
    cut.write_text(
        json.dumps(
            {
                "version": 1,
                "partitions": [
                    {"topic": topic, "partition": i, "offset": n}
                    for i, n in enumerate([90, 180])
                ],
            }
        )
    )
    lab.cli(
        [
            "bin/kafka-delete-records.sh",
            "--bootstrap-server",
            lab.seed,
            "--offset-json-file",
            str(cut),
        ]
    )

    def committed():
        with closing(reader(lab, group)) as c:
            return [tp.offset for tp in c.committed(parts, timeout=10)]

    def save(a):
        with closing(reader(lab, group)) as c:
            saved = c.commit(offsets=[TP(topic, 0, a)], asynchronous=False)
            check(not saved[0].error, "offset")
        check(committed() == [a, 202], "scope")

    with closing(reader(lab, group)) as c:
        check(
            [c.get_watermark_offsets(tp, timeout=6) for tp in parts]
            == [(90, 108), (180, 204)],
            "bounds",
        )
        c.commit(offsets=[TP(topic, 0, 104), TP(topic, 1, 202)], asynchronous=False)
    check(committed() == [104, 202], "before")
    out = lab.lesson(62)
    check(
        re.search(r"Empty\s+0\s*$", out, re.M) and committed() == [104, 202], out[-900:]
    )
    print(
        "062 original and proposed CLI CSVs accepted, Empty group, no preview mutation"
    )
    save(101)
    with closing(reader(lab, group)) as c:
        c.assign([TP(topic, 0)])
        for expected in [101, 102, 103]:
            m = c.poll(10)
            check(
                m is not None
                and not m.error()
                and m.offset() == expected
                and m.value() == str(expected).encode(),
                expected,
            )
    save(104)
    print("062 temporary P0 rewind replayed 101-103, restored 104, P1 stayed 202")


def canary(lab, course, check, wait):
    create(lab, "paired", wait, [LAYOUT[0]] * 2)
    create(lab, "checkout", wait, LAYOUT[:1])
    args = (
        lab.java[:1]
        + ["-Dlog4j2.configurationFile=" + str(HERE / "network.xml")]
        + lab.java[1:]
    )
    with (lab.root / "client.log").open("w") as log:
        subprocess.run(
            args + [str(lab.homes["4.1.2"] / "libs/*"), HERE / "Canary.java", lab.seed],
            cwd=lab.root,
            stdout=log,
            check=True,
            timeout=330,
        )
    reconcile(lab, check)


def take(c, n):
    data = []
    until = time.monotonic() + 40
    while len(data) < n and time.monotonic() < until:
        data.extend(c.consume(min(n - len(data), 1000), timeout=1))
    if len(data) != n or any(m.error() for m in data):
        raise RuntimeError(("unexpected read", len(data), n))
    return data


def progress(lab, course, check, wait):
    import sqlite3

    import csv

    topic = "status-writer"
    create(lab, topic, wait)
    p = writer(lab)
    with (course / "incident-timeline.csv").open() as f:
        samples = [r for r in csv.DictReader(f) if r["source"] == "monitor"]
    gaps = []
    with closing(reader(lab, "index-eu")) as c:
        ends = [0, 0]
        positions = [0, 0]
        for sample in samples:
            current = []
            for part in (0, 1):
                end = int(sample[f"p{part}_end"])
                commit = int(sample[f"p{part}_commit"])
                for i in range(ends[part], end):
                    p.produce(topic, str(i), partition=part)
                check(not p.flush(20), "cohort")
                tp = TP(topic, part)
                c.assign([TP(topic, part, positions[part])])
                rows = take(c, commit - positions[part])
                c.commit(message=rows[-1], asynchronous=False)
                stop = c.get_watermark_offsets(tp, timeout=6)[1]
                saved = c.committed([tp], timeout=6)[0].offset
                check((stop, saved) == (end, commit), "timeline")
                current.append(stop - saved)
                ends[part], positions[part] = end, commit
            check(healthy(lab, topic), "replication")
            gaps.append(current)
    check(
        gaps == [[5, 5], [10, 65], [10, 145], [10, 305], [10, 185], [10, 95], [10, 15]],
        gaps,
    )
    print("067 measured P0/P1 committed gaps", gaps)

    topic = "client-progress"
    create(lab, topic, wait)
    tp = TP(topic, 1)
    for i in range(1400):
        p.produce(topic, str(i), partition=1)
    check(not p.flush(20), "progress")
    for idx, (position, durable, commit) in enumerate(
        [
            (1200, 1100, 1100),
            (1400, 1400, 1100),
            (1400, 1300, 1400),
            (1400, 1400, 1400),
        ],
        1,
    ):
        with closing(reader(lab, f"probe-{idx}")) as c, closing(
            sqlite3.connect(lab.root / f"{idx}.db")
        ) as db:
            c.assign([TP(topic, 1, 0)])
            rows = take(c, position)
            check(
                all(
                    m.offset() == i and m.value() == str(i).encode()
                    for i, m in enumerate(rows)
                ),
                "sequence",
            )
            db.execute("create table effects(id integer primary key)")
            db.executemany(
                "insert into effects values (?)",
                [(m.offset(),) for m in rows[:durable]],
            )
            db.commit()
            # C3 deliberately models an unsafe commit in a throwaway group.
            c.commit(offsets=[TP(topic, 1, commit)], asynchronous=False)
            actual = (
                c.get_watermark_offsets(tp, timeout=6)[1],
                c.position([tp])[0].offset,
                db.execute("select count(*) from effects").fetchone()[0],
                c.committed([tp], timeout=6)[0].offset,
            )
            check(actual == (1400, position, durable, commit), actual)
            found = db.execute("select count(*) from effects where id=1350").fetchone()[
                0
            ]
            check(found == int(durable > 1350), "sink")
            print("069 C" + str(idx), actual, "effect 1350 present", found)


def reconcile(lab, check):
    log = (lab.root / "client.log").read_text()
    for w in range(4):
        body = log.split(f"BEGIN {w}\n")[1].split(f"END {w} ")
        counts = [
            body[0].count(f"[Producer clientId={s}] Sending PRODUCE request")
            for s in ("control", "trial")
        ]
        check(all(n > 0 for n in counts), "missing requests")
        print("066 window", w, body[1].splitlines()[0], "Produce requests", counts)
    with closing(reader(lab, "probe-pair")) as c:
        for side in range(2):
            tp = TP("paired", side, 0)
            c.assign([tp])
            expected = []
            for w in range(4):
                expected.append("warm" + str(w))
                expected.extend(f"{side}-{w}-{i}" for i in range(1000))
            check(
                c.get_watermark_offsets(tp, timeout=10) == (0, len(expected))
                and [m.value().decode() for m in take(c, len(expected))] == expected,
                "canary sink",
            )
        tp = TP("checkout", 0, 0)
        c.assign([tp])
        check(
            c.get_watermark_offsets(tp, timeout=10) == (0, 2)
            and [m.value() for m in take(c, 2)] == [b"warm", b"unique"],
            "duplicate",
        )
    print("066 reconciled 8000 measured IDs and 8 warm-ups")
    for line in log.splitlines():
        if line.startswith("069 "):
            print(line)


def record(e):
    return json.dumps([e["id"], e["value"]])


def capture(lab, topic, events, source):
    out = {}
    with closing(reader(lab, "backup")) as c:
        for part, rows in events.items():
            start = rows[0]["source_offset"] if source else 0
            tp = TP(topic, int(part), start)
            c.assign([tp])
            out[part] = []
            for m in take(c, len(rows)):
                eid, val = json.loads(m.value())
                out[part].append(
                    dict(
                        source_offset=m.offset(),
                        key=m.key().decode(),
                        id=eid,
                        value=val,
                    )
                )
            if (
                c.get_watermark_offsets(tp, timeout=6)[1]
                != out[part][-1]["source_offset"] + 1
            ):
                raise RuntimeError("unexpected end")
    return out


def identity(lab, spec, check):
    from confluent_kafka import TopicCollection

    name = spec["name"]
    data = lab.admin.describe_topics(TopicCollection([name]))[name].result(15)
    cfg = settings(lab, ResourceType.TOPIC, name)
    check(
        len(data.partitions) == spec["partitions"]
        and all(len(p.replicas) == spec["replication_factor"] for p in data.partitions),
        "shape",
    )
    check(
        {
            k: v.value
            for k, v in cfg.items()
            if ConfigSource(v.source) == ConfigSource.DYNAMIC_TOPIC_CONFIG
        }
        == spec["overrides"],
        "topic overrides",
    )
    return str(data.topic_id)


def backup(lab, course, check, wait):
    demo = runpy.run_path(str(course / "restore-rehearsal.py"))
    spec, events = demo["TOPIC"], demo["EVENTS"]
    name = spec["name"]
    create(lab, name, wait, overrides=spec["overrides"])
    tid = identity(lab, spec, check)
    p = writer(lab)
    for part, n in enumerate([70, 15]):
        for _ in range(n):
            p.produce(name, "padding", partition=part)
    check(not p.flush(20), "padding")
    tx = Producer({**lab.cfg, "transactional.id": "source-export"})
    tx.init_transactions(45)
    for part, rows in events.items():
        for e in rows:
            first = e["id"] == "e1"
            if first:
                tx.begin_transaction()
            check(
                submit(tx if first else p, name, int(part), record(e), e["key"])
                == e["source_offset"],
                e,
            )
            if first:
                tx.commit_transaction(30)
                with closing(reader(lab, "marker")) as c:
                    wait(
                        lambda: c.get_watermark_offsets(TP(name, 0), timeout=8)[1]
                        == 72,
                        30,
                    )
    actual = capture(lab, name, events, True)
    check(actual == events, "source export")
    (lab.root.parent / "export.json").write_text(
        json.dumps([lab.cid, tid, spec, actual])
    )
    print(
        "065 logical export matched 70,72 and 15,16 including a transaction marker gap"
    )
    return lab.cid, tid


def restore(lab, course, check, wait, source_ids):
    demo = runpy.run_path(str(course / "restore-rehearsal.py"))
    cid, tid, spec, events = demo["checked_export"](lab.root.parent / "export.json", source_ids)
    check(cid != lab.cid, "source and target clusters must differ")
    print("065 source IDs matched memory and contents matched independent fixtures")
    for phase in (config, offsets, progress):
        phase(lab, course, check, wait)
    name = spec["name"]
    create(lab, name, wait, overrides=spec["overrides"])
    check(identity(lab, spec, check) != tid, "topic identity")
    p = writer(lab)
    for part, rows in events.items():
        for i, e in enumerate(rows):
            check(submit(p, name, int(part), record(e), e["key"]) == i, "target")
    expected = {
        part: [dict(e, source_offset=i) for i, e in enumerate(rows)]
        for part, rows in events.items()
    }
    check(capture(lab, name, events, False) == expected, "target comparison")
    print(
        "065 distinct cluster and topic, shape, both overrides, keys, ordered payloads and new offsets 0,1 verified"
    )


def voters(out):
    rows = [
        r
        for line in out.splitlines()
        if len(r := line.split()) >= 7 and r[-1] in {"Leader", "Follower"}
    ]
    return (
        sorted(int(r[0]) for r in rows) == [101, 102, 103]
        and sum(r[-1] == "Leader" for r in rows) == 1
        and all(
            int(r[3]) == 0 and abs(time.time() * 1000 - int(r[5])) < 15000 for r in rows
        )
    )


def roll(lab, course, check, wait):
    new = "4.2.0"
    topic = "orders"
    create(lab, topic, wait)
    check(
        settings(lab, ResourceType.TOPIC, topic)["min.insync.replicas"].value == "2",
        "min ISR",
    )
    out = lab.lesson(63)
    check(
        lab.cid in out
        and "ReplicationFactor: 3" in out
        and "min.insync.replicas=2" in out,
        "063",
    )

    def pin(version, level):
        out = lab.lesson(64, version)
        check(
            lab.cid in out
            and re.search(
                r"metadata\.version.*FinalizedVersionLevel:\s+" + re.escape(level), out
            ),
            out[:700],
        )
        print("064", version, "metadata", level)

    pin("4.1.2", "4.1-IV1")
    out = lab.lesson(68)
    dirs = next(
        json.loads(s)["brokers"] for s in out.splitlines() if s.startswith('{"brokers"')
    )
    check(
        lab.cid in out
        and sorted(b["broker"] for b in dirs) == [10, 11, 12]
        and all(
            all(d["error"] is None for d in b["logDirs"])
            and any(
                p["partition"] == "orders-0"
                for d in b["logDirs"]
                for p in d["partitions"]
            )
            for b in dirs
        ),
        "dirs",
    )
    print("068 healthy quorum and three error-free directory reports with orders-0")

    def quorum():
        return voters(
            lab.cli(
                [
                    "bin/kafka-metadata-quorum.sh",
                    "--bootstrap-server",
                    lab.seed,
                    "describe",
                    "--replication",
                ],
                new,
            )
        )

    def ready():
        if not lab.ready():
            return False
        topics = lab.admin.list_topics(timeout=5).topics
        return healthy(lab, topic) and all(
            t.leader in t.isrs and len(t.isrs) == len(t.replicas) == 3
            for item in topics.values()
            for t in item.partitions.values()
        )

    def ids(i):
        return sorted(
            s
            for s in (lab.root / f"data-{i}/meta.properties").read_text().splitlines()
            if ".id=" in s
        )

    p = writer(lab)
    tx = Producer({**lab.cfg, "transactional.id": "roll-probe"})
    tx.init_transactions(40)

    def probe():
        for commit in (False, True):
            tx.begin_transaction()
            offset = submit(tx, topic, 0, "visible" if commit else "aborted")
            if commit:
                tx.commit_transaction(30)
            else:
                tx.abort_transaction(30)
        with closing(reader(lab, "acceptance")) as c:
            c.assign([TP(topic, 0, offset - 2)])
            m = take(c, 1)[0]
            check(m.offset() == offset and m.value() == b"visible", "isolation")
            c.commit(message=m, asynchronous=False)
            check(
                c.committed([TP(topic, 0)], timeout=10)[0].offset == offset + 1,
                "checkpoint",
            )

    probe()
    wait(ready)
    wait(quorum)
    writes = []
    for i in lab.addr:
        before = ids(i)
        check(len(before) == 3, "node identity")
        lab.stop(i)
        if i < 100:
            wait(lambda: healthy(lab, topic, down=i))
            if i == 12:
                try:
                    lab.cli(
                        [
                            "bin/kafka-log-dirs.sh",
                            "--bootstrap-server",
                            lab.seed,
                            "--describe",
                            "--broker-list",
                            "10,11,12",
                        ]
                    )
                except RuntimeError as e:
                    check("12" in str(e) and "broker" in str(e).lower(), str(e))
                    print("068 requested list rejected with 12 absent")
                else:
                    raise RuntimeError("unexpected directory success")
            for part in range(2):
                writes.append((part, submit(p, topic, part, str(i)), str(i)))
        lab.start(i, new)
        time.sleep(4)
        wait(ready)
        wait(quorum)
        check(ids(i) == before, "storage identity")
        print(
            "063/064 returned",
            i,
            "directory identity, full ISR and three caught-up voters",
        )
    with closing(reader(lab, "after-roll")) as c:
        for part, offset, value in writes:
            c.assign([TP(topic, part, offset)])
            m = take(c, 1)[0]
            check(
                m.offset() == offset and m.value().decode() == value, "degraded write"
            )
    print("063 six acks=all records during single-broker outages read back")
    pin(new, "4.1-IV1")
    probe()
    cmd = [
        "bin/kafka-features.sh",
        "--bootstrap-server",
        lab.seed,
        "upgrade",
        "--feature",
        "metadata.version=29",
    ]
    lab.cli(cmd + ["--dry-run"], new)
    lab.cli(cmd, new)
    pin(new, "4.2-IV1")
    wait(ready)
    wait(quorum)
    probe()
    print(
        "064 committed visible, aborted hidden and offset saved before, pinned and finalized"
    )


def source(*args):
    source_ids = backup(*args)
    roll(*args)
    return source_ids
