"""Chapter checks against disposable Kafka processes."""

from contextlib import closing
from pathlib import Path
import re, runpy, time, subprocess, struct, json

from confluent_kafka import Consumer, TopicPartition as TP

HERE = Path(__file__).resolve().parent
reuse = runpy.run_path(str(HERE.parent / "recovery/cases.py"))
topic, producer, put, take, submit = [
    reuse[x] for x in ("topic", "producer", "put", "take", "submit")
]


def blocks(course, n, language):
    return re.findall(
        r"```" + language + r"\n(.*?)```",
        next(course.glob(f"{n:03}-*md")).read_text(),
        re.S,
    )


def reader(lab, group="verify", level="read_committed"):
    return Consumer(
        {
            **lab.sites["west"][0],
            "group.id": group,
            "enable.auto.commit": False,
            "auto.offset.reset": "earliest",
            "isolation.level": level,
        }
    )


def dlq(lab, course, check, wait):
    opts = dict(
        line.split("=", 1) for line in blocks(course, 82, "properties")[0].splitlines()
    )
    quarantine = opts["errors.deadletterqueue.topic.name"]
    for name in ("incoming", quarantine):
        topic(lab, "west", name)
    lab.worker("worker1", 2000)
    dst = lab.root / "output.txt"
    config = {
        **opts,
        "connector.class": "org.apache.kafka.connect.file.FileStreamSinkConnector",
        "file": str(dst),
        "topics": "incoming",
        "tasks.max": "1",
        "key.converter": "org.apache.kafka.connect.storage.StringConverter",
        "value.converter": "org.apache.kafka.connect.json.JsonConverter",
        "value.converter.schemas.enable": "false",
        "transforms": "id",
        "transforms.id.type": "org.apache.kafka.connect.transforms.ExtractField$Value",
        "transforms.id.field": "event_id",
    }
    put(lab, wait, "project", config)
    base = "connectors/project/"
    lab.rest(base + "pause", method="PUT")

    def state(s):
        meta = lab.rest(base + "status")
        return meta and [x["state"] for x in meta["tasks"]] == [s]

    wait(lambda: state("PAUSED"))
    p = producer(lab, "west")
    for i in range(26400):
        p.produce(
            "incoming", json.dumps({"event_id": i}) if i != 1 else b"{bad", partition=0
        )
    check(p.flush(25) == 0, "produce")
    with closing(reader(lab, "west-probe")) as c:
        check(
            c.get_watermark_offsets(TP("incoming", 0), timeout=10) == (0, 26400)
            and not dst.read_bytes(),
            "backlog",
        )
        lab.rest(base + "resume", method="PUT")
        wait(lambda: state("RUNNING"))
        c.assign([TP(quarantine, 0, 0)])
        m = take(c, 1)[0]
        headers = dict(m.headers())
        check(
            m.value() == b"{bad"
            and headers["__connect.errors.offset"] == b"1"
            and headers["__connect.errors.topic"] == b"incoming",
            headers,
        )
        with closing(reader(lab, "connect-project")) as g:
            wait(lambda: g.committed([TP("incoming", 0)], timeout=8)[0].offset == 26400)
        check(
            c.get_watermark_offsets(TP(quarantine, 0), timeout=8) == (0, 1), "DLQ count"
        )
        check(
            list(map(int, dst.read_text().splitlines()))
            == [i for i in range(26400) if i != 1],
            "sink",
        )
        print(
            "082 paused backlog 26400, committed 26400, 26399 good IDs, one malformed record at 1 with DLQ headers"
        )
    lab.stop("worker1")


def start(lab, course, app, mode="normal"):
    source = (HERE / "Exercise.java.in").read_text()
    for n in (87, 88):
        (snippet,) = blocks(course, n, "java")
        source = source.replace(f"// CHAPTER{n:03}", snippet)
    path = lab.root / "Exercise.java"
    path.write_text(source)
    state = lab.root / (app + "-" + mode)
    state.mkdir()
    cmd = lab.jvm + [path, lab.sites["west"][0]["bootstrap.servers"], app, state, mode]
    with (lab.root / (app + "-" + mode + ".log")).open("w") as f:
        lab.process["streams"] = subprocess.Popen(cmd, cwd=lab.root, stdout=f, stderr=f)
    print("launched", app, mode)


def finish(lab):
    p = lab.process["streams"]
    if p.poll() is not None:
        raise RuntimeError("Streams exited early")
    p.terminate()
    if p.wait(30) not in (-15, 143, 0):
        raise RuntimeError("shutdown")
    del lab.process["streams"]


def committed(lab, group, name, pos, wait):
    with closing(reader(lab, group)) as c:

        def done():
            if lab.process["streams"].poll() is not None:
                raise RuntimeError("Streams exited")
            return [
                t.offset
                for t in c.committed([TP(name, i) for i in range(len(pos))], timeout=8)
            ] == pos

        wait(done, 135)


def counts(lab, course, check, wait):
    for name in ("orders.by-id", "orders.counts"):
        topic(lab, "west", name, 2)
    start(lab, course, "counts")
    p = producer(lab, "west")
    items = runpy.run_path(str(course / "streams-partition-trace.py"))["ORDERS"]
    for part, _, key, value in items:
        submit(p, "orders.by-id", part, value, key)
    committed(lab, "counts", "orders.by-id", [3, 2], wait)
    with closing(reader(lab)) as c:
        c.assign([TP("orders.counts", i, 0) for i in range(2)])
        seen = {}
        routes = {}
        for m in take(c, 5):
            k = m.key().decode()
            n = struct.unpack(">q", m.value())[0]
            check(n == seen.get(k, 0) + 1, "split count")
            seen[k] = n
            check(
                routes.setdefault(k, m.partition()) == m.partition(), "customer moved"
            )
        check(seen == {"Ada": 3, "Bo": 1, "Cy": 1}, seen)
        submit(p, "orders.by-id", 0, "Ada", "o5")
        m = take(c, 1)[0]
        check(m.key() == b"Ada" and int.from_bytes(m.value(), "big") == 4, "duplicate")
    check(
        "counts-by-customer-repartition"
        in lab.sites["west"][1].list_topics(timeout=10).topics,
        "shuffle",
    )
    print(
        "087 two partitions, by-customer repartition, totals",
        seen,
        "then Ada 4 on duplicate o5, output partitions",
        routes,
    )
    finish(lab)


def timing(lab, course, check, wait):
    for name in ("sales", "windows", "order-times", "payments", "symmetric", "after"):
        topic(lab, "west", name)
    model = runpy.run_path(str(course / "window-join-trace.py"))
    p = producer(lab, "west")
    # Recent event times keep window stores within the current broker timestamp range.
    base = (int(time.time()) // 300 - 3) * 300

    def send(name, k, v, ts):
        p.produce(name, v, k, partition=0, timestamp=(base + ts) * 1000)

    for ts, cents in model["ORDERS"]:
        send("sales", "USD", struct.pack(">q", cents), ts)
    send("order-times", "o7", "order", 300)
    for payment, k, ts in model["PAYMENTS"]:
        send("payments", k, payment, ts)
    check(p.flush(15) == 0, "timing input")
    start(lab, course, "timing")
    for name, end in [("sales", 6), ("payments", 4), ("order-times", 1)]:
        committed(lab, "timing", name, [end], wait)
    finish(lab)
    with closing(reader(lab)) as c:

        def records(name, n):
            t = TP(name, 0, 0)
            check(c.get_watermark_offsets(t, timeout=8) == (0, n), name)
            c.assign([t])
            return take(c, n)

        totals = {
            int(m.key()) // 1000 - base: struct.unpack(">q", m.value())[0]
            for m in records("windows", 5)
        }
        check(totals == model["aggregate"](model["ORDERS"], 120)[0], totals)
        for name, expected in [("symmetric", ["p1", "p2"]), ("after", ["p2"])]:
            check(
                sorted(m.value().decode() for m in records(name, len(expected)))
                == expected,
                name,
            )
        print(
            "088 five accepted updates, window cents",
            totals,
            "symmetric p1,p2, after-only p2",
        )


def recovery(lab, course, check, wait):
    data = runpy.run_path(str(course / "stateful-recovery.py"))
    items = data["INPUT"]
    for name in ["amounts", "balances"]:
        topic(lab, "west", name)
    p = producer(lab, "west")

    def send(events):
        for pos, event, customer, cents in events:
            delivered = []
            p.produce(
                "amounts",
                struct.pack(">q", cents),
                customer,
                partition=0,
                headers={"event_id": event.encode()},
                on_delivery=lambda err, m: delivered.append(
                    m.offset() if not err else None
                ),
            )
            check(p.flush(12) == 0 and delivered == [pos], event)

    send(items[:4])
    start(lab, course, "ledger", "interrupt")
    committed(lab, "ledger", "amounts", [4], wait)
    send(items[4:5])
    wait(lambda: (lab.root / "blocked").exists())
    lab.stop("streams")
    with closing(reader(lab, "ledger")) as c:
        check(
            c.committed([TP("amounts", 0)], timeout=10)[0].offset == 4, "commit moved"
        )

    def outputs(name, n):
        with closing(reader(lab)) as c:
            c.assign([TP(name, 0, 0)])
            rows = take(c, n)
            check(c.poll(1) is None, "unexpected committed output")
            return [(m.key().decode(), struct.unpack(">q", m.value())[0]) for m in rows]

    check(outputs("balances", 4) == list(data["CHANGES"]), "prefix")
    print(
        "089 killed with Bo=700 in progress, committed prefix 4 and four visible outputs"
    )
    send(items[5:])
    start(lab, course, "ledger", "recover")
    committed(lab, "ledger", "amounts", [6], wait)
    finish(lab)
    restored = [
        v
        for v in (lab.root / "restores").read_text().splitlines()
        if v.startswith("totals=")
    ]
    check(
        any(x.startswith("totals=") and int(x.split("=")[1]) > 0 for x in restored),
        restored,
    )
    check(
        (lab.root / "attempts").read_text().splitlines().count("Bo=700") == 2,
        "attempts",
    )
    rows = outputs("balances", 6)
    changes = outputs("ledger-totals-changelog", 6)
    check(
        rows == changes == list(data["CHANGES"]) + [("Bo", 700), ("Ada", 1800)],
        (rows, changes),
    )
    with closing(reader(lab)) as c:
        c.assign([TP("amounts", 0, 0)])
        actual = tuple(
            (
                m.offset(),
                dict(m.headers())["event_id"].decode(),
                m.key().decode(),
                struct.unpack(">q", m.value())[0],
            )
            for m in take(c, 6)
        )
    check(actual == items, "source")
    for end in (4, 6):
        check(dict(changes[:end]) == data["replay"](actual, end), "SQL reconciliation")
    print(
        "090 new state directory, restore callbacks",
        restored,
        "commit 6, attempts Bo=700 twice, committed once, SQL matched",
        dict(rows),
    )


def visibility(lab, course, check, wait):
    from confluent_kafka import Producer

    topic(lab, "west", "visibility")
    tx = Producer({**lab.sites["west"][0], "transactional.id": "visibility-test"})
    tx.init_transactions(45)
    for commit in (False, True):
        tx.begin_transaction()
        submit(tx, "visibility", 0, "keep" if commit else "discard")
        if commit:
            tx.commit_transaction(30)
        else:
            tx.abort_transaction(30)
    for isolation, expected in [
        ("read_uncommitted", [b"discard", b"keep"]),
        ("read_committed", [b"keep"]),
    ]:
        with closing(reader(lab, level=isolation)) as c:
            c.assign([TP("visibility", 0, 0)])
            check(
                [m.value() for m in take(c, len(expected))] == expected
                and c.poll(0.5) is None,
                isolation,
            )
    print("089 separate transaction probe, two raw values and only one committed value")


def exercise(*args):
    for phase in (dlq, counts, timing, visibility, recovery):
        phase(*args)
