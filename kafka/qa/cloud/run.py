"""Disposable Kafka clusters only. No cloud credentials or external endpoints."""

import hashlib, json, runpy, socket, sqlite3, tarfile, tempfile
from contextlib import closing
from pathlib import Path
from confluent_kafka import TopicPartition as TP

qa = Path(__file__).resolve().parents[1]
runtime = runpy.run_path(str(qa / "recovery/run.py"))
cases = runpy.run_path(str(qa / "recovery/cases.py"))
check, wait = runtime["check"], runtime["wait"]
topic, producer, reader, submit, take = [
    cases[k] for k in ("topic", "producer", "reader", "submit", "take")
]


def lesson(name):
    return runpy.run_path(str(runtime["COURSE"] / (name + ".py")))


def paths(lab):
    w = "west"
    admin = lab.sites[w][1]
    ids = [10, 11, 12]
    layout = [ids[i:] + ids[:i] for i in [0, 1, 2] * 4]
    topic(lab, w, "routes", 12, layout)

    def snapshot(expected):
        # A successful create response can precede metadata propagation.
        routes = admin.list_topics(timeout=6).topics.get("routes")
        if routes is None or routes.error or set(routes.partitions) != set(range(12)):
            return None
        rows = routes.partitions
        if any(row.error or set(row.isrs) != expected or row.leader not in expected
               for row in rows.values()):
            return None
        return rows

    initial = wait(lambda: snapshot(set(ids)))
    leaders = {i: p.leader - 10 for i, p in initial.items()}
    m = lesson("gke-paths")
    with socket.socket() as blocked:
        blocked.bind(("127.0.0.1", 0))
        endpoints = admin.list_topics(timeout=6).brokers
        for fault in (True, False):
            result = {}
            for z, b in m["PATHS"]:
                node = endpoints[b + 10]
                target = (
                    blocked.getsockname()
                    if fault and (z, b) == ("A", 1)
                    else (node.host, node.port)
                )
                try:
                    with socket.create_connection(target, timeout=3):
                        result[z, b] = "ok"
                except ConnectionRefusedError:
                    result[z, b] = "tcp"
            check(result == m["INCIDENT" if fault else "HEALTHY"], result)
            affected = m["impact"](result, leaders)
            check(
                affected == {"A": [1, 4, 7, 10] if fault else [], "B": [], "C": []},
                affected,
            )
            print("110 TCP matrix with controlled endpoint substitution", affected)
    aws = lesson("aws-review")
    gcp = lesson("gcp-handoff")
    lab.stop("west11")
    degraded = wait(lambda: snapshot({10, 12}))

    def decision(rows, ok):
        isr = frozenset(i - 10 for i in rows[4].isrs)
        holds = aws["review"](aws["Review"]("ok", 850, 850, 45, 780, True, isr))[-1]
        check(holds == ([] if ok else ["replicas"]), holds)
        for model in ["managed", "strimzi"]:
            state = gcp["assess"](
                gcp["Sample"](model, full_isr=len(isr) == 3, sink_verified=None)
            )
            check(state.endswith("UNKNOWN" if ok else "HOLD"), state)
            print("102/109 measured ISR", sorted(isr), "AWS holds", holds, model, state)

    decision(degraded, False)
    p = producer(lab, w)
    for i in range(12):
        check(submit(p, "routes", i, str(i)) == 0, i)
    lab.start("west11")
    restored = wait(lambda: snapshot(set(ids)))
    decision(restored, True)
    for zone in "ABC":
        with closing(reader(lab, w, "probe-" + zone)) as c:
            c.subscribe(
                ["routes"],
                on_assign=lambda c, ts: c.assign(
                    [TP(t.topic, t.partition, 0) for t in ts]
                ),
            )
            check(
                {(m.partition(), int(m.value())) for m in take(c, 12)}
                == {(i, i) for i in range(12)},
                zone,
            )
    print(
        "104/110 full ISR restored, three independent groups each read 12 outage writes"
    )


def migrate(lab):
    m = lesson("kafka-migration")
    a = lesson("azure-fallback")
    for site in ("east", "west"):
        topic(lab, site, "move", 12)

    def put(site, events):
        p = producer(lab, site)
        for e in events:
            key = getattr(e, "key", None) or e.order
            submit(p, "move", int(key == "B"), json.dumps([e.event_id, e.state]), key)

    def get(site, n, cls):
        with closing(reader(lab, site)) as c:
            c.assign([TP("move", i, 0) for i in range(12)])
            rows = take(c, n)
            check(
                sum(
                    c.get_watermark_offsets(TP("move", i), timeout=6)[1]
                    for i in range(12)
                )
                == n,
                "unexpected tail",
            )
            return tuple(
                cls(
                    json.loads(x.value())[0], x.key().decode(), json.loads(x.value())[1]
                )
                for x in rows
            )

    put("east", m["SOURCE"])
    put("west", get("east", 6, m["Event"]))
    exported = get("west", 6, m["Event"])
    check(
        m["reconcile"](exported) == "matched"
        and m["reconcile"](exported + exported[:1]) == "duplicate",
        "effects",
    )
    print("103/106 12 partitions, two active keys, six matched events, duplicate held")
    put("west", a["Drill"]().captured)

    def tail(site, n):
        allrows = get(site, n + 6, a["Event"])
        return tuple(r for r in allrows if r.event_id not in m["BY_ID"])

    captured = tail("west", 3)
    check(
        a["simulate"](a["Drill"](captured=captured))
        == "REVIEW restored=3 new_effects=1",
        "boundary",
    )
    put("east", [a["B4"]])
    db = lab.root / "effects.db"

    def apply(events):
        with closing(sqlite3.connect(db)) as con, con:
            con.execute(
                "create table if not exists effects(id text primary key,k text,state text)"
            )
            for e in events:
                old = con.execute("select k,state from effects where id=?", (e.event_id,)).fetchone()
                if old is None:
                    con.execute("insert into effects values(?,?,?)", (e.event_id, e.order, e.state))
                elif old != (e.order, e.state):
                    raise ValueError("conflicting effect")
            rows = tuple(
                a["Event"](*r)
                for r in con.execute("select * from effects order by rowid")
            )
            return rows, con.total_changes

    prior, _ = apply(a["Drill"]().applied)
    try:
        apply([a["B5"], a["Event"]("B4", "B", "wrong")])
    except ValueError as error:
        check(str(error) == "conflicting effect", error)
    else:
        raise AssertionError("conflict accepted")
    check(apply([]) == (prior, 0), "partial effect escaped rollback")
    print("108 conflicting B4 rolled back the preceding B5 insert")
    source = tail("east", 1)
    result = a["simulate"](
        a["Drill"](captured=captured, applied=prior, source_prior=source)
    )
    check(result == "REVIEW restored=2 new_effects=1", result)
    put("east", [e for e in captured if e not in source])
    restored = tail("east", 3)
    final, count = apply(restored)
    check(
        count == 1
        and apply(restored) == (final, 0)
        and a["simulate"](
            a["Drill"](captured=captured, applied=final, source_prior=restored)
        )
        == "REVIEW restored=0 new_effects=0",
        "retry",
    )
    print("108", result, "SQLite retry inserted zero additional effects")


def main(archive, phase="all"):
    with archive.open("rb") as f:
        check(
            hashlib.file_digest(f, "sha512").hexdigest()
            == runpy.run_path(str(qa / "foundations/run.py"))["SHA512"],
            "archive",
        )
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        with tarfile.open(archive) as tar:
            tar.extractall(root, filter="data")
        lab = runtime["Lab"](root, root / "kafka_2.13-4.1.2")
        try:
            lab.cluster("east", [1], [1])
            lab.cluster("west", [10, 11, 12], [10, 11, 12], {10: "A", 11: "B", 12: "C"})
            if phase in ("all", "migration"):
                paths(lab)
                migrate(lab)
            if phase == "migration":
                return
            lab.worker("worker1", 15000)
            for phase in ("seed", "mirror", "translated"):
                cases[phase](lab, runtime["COURSE"], check, wait)
            lab.stop("east1")
            with closing(reader(lab, "west", "status")) as c:
                c.subscribe(["east.orders"])
                check([r.value() for r in take(c, 2)] == [b"e4", b"e5"], "resume")
                c.commit(offsets=[TP("east.orders", 0, 46)], asynchronous=False)
                check(
                    c.committed([TP("east.orders", 0)], timeout=6)[0].offset == 46,
                    "commit",
                )
            print(
                "101 source stopped, target group resumed at 44, read e4 and e5 and committed 46"
            )
        finally:
            lab.close()


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--phase", choices=("all", "migration", "replication"), default="all")
    args = parser.parse_args()
    main(args.archive.resolve(), args.phase)
