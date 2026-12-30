"""Fresh hosted runner only, invoked by hosted.sh."""

from pathlib import Path
import json, os, re, runpy, sqlite3, subprocess, sys, time
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from confluent_kafka import Consumer, TopicPartition as TP
from confluent_kafka.admin import AdminClient, NewTopic

course = Path(__file__).resolve().parents[2] / "edition-2"
mode, prefix = sys.argv[1:]
port = {"cdc": 8083, "registry": 8081}[mode]
cfg = {"bootstrap.servers": "127.0.0.1:9092"}


def check(ok, detail):
    if not ok:
        raise RuntimeError(detail)


def wait(fn, seconds=100):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        try:
            if fn():
                return
        except (URLError, TimeoutError):
            pass
        time.sleep(1)
    raise TimeoutError(fn)


def api(path, data=None, method="GET"):
    req = Request(
        f"http://127.0.0.1:{port}/" + path,
        method=method,
        headers={"Content-Type": "application/json"},
        data=None if data is None else json.dumps(data).encode(),
    )
    try:
        with urlopen(req, timeout=20) as r:
            body = r.read()
            return json.loads(body) if body else True
    except HTTPError as e:
        if e.code in (404, 409, 503):
            raise
        raise RuntimeError(
            path,
            e.code,
            e.read()[:240] if mode == "registry" else "connector request failed",
        ) from None


def sql(statement):
    return subprocess.check_output(
        [
            "docker",
            "exec",
            "-i",
            prefix + "-db",
            "psql",
            "-U",
            "postgres",
            "-XAtq",
            "-v",
            "ON_ERROR_STOP=1",
        ],
        input=statement,
        text=True,
        timeout=20,
    ).strip()


def cdc():
    wait(lambda: api("connector-plugins"))
    print("Connect version", api("")["version"])
    sql("""create table orders(id int primary key,state text not null);
        alter table orders replica identity full;
        insert into orders values (41,'NEW'),(42,'NEW');""")
    print("Postgres", sql("show server_version;"))
    name = "lab.public.orders"
    admin = AdminClient(cfg)
    topics = [NewTopic(name, 1, 1), NewTopic("__debezium-heartbeat.lab", 1, 1)]
    for created in admin.create_topics(topics).values():
        created.result(30)
    base = "connectors/capture/"
    options = {
        "connector.class": "io.debezium.connector.postgresql.PostgresConnector",
        "database.hostname": "127.0.0.1",
        "database.port": "5432",
        "database.user": "postgres",
        "database.password": os.environ["POSTGRES_PASSWORD"],
        "database.dbname": "postgres",
        "topic.prefix": "lab",
        "table.include.list": r"public\.orders",
        "slot.name": "orders_cdc",
        "plugin.name": "pgoutput",
        "publication.name": "lab_pub",
        "snapshot.mode": "initial",
        "tombstones.on.delete": "false",
        "heartbeat.interval.ms": "1000",
        "header.converter": "org.apache.kafka.connect.storage.SimpleHeaderConverter",
        "key.converter": "org.apache.kafka.connect.json.JsonConverter",
        "value.converter": "org.apache.kafka.connect.json.JsonConverter",
        "value.converter.schemas.enable": "false",
        "key.converter.schemas.enable": "false",
    }
    api(base + "config", options, "PUT")

    def running():
        s = api(base + "status")
        states = [t["state"] for t in s["tasks"]]
        check(
            "FAILED" not in states and s["connector"]["state"] != "FAILED",
            "failed capture task",
        )
        return states == ["RUNNING"]

    wait(running)
    c = Consumer(
        {
            **cfg,
            "group.id": "audit",
            "enable.auto.commit": False,
            "auto.offset.reset": "earliest",
        }
    )
    c.assign([TP(name, 0, 0)])

    def read(n):
        events = []
        for _ in range(n):
            m = c.poll(45)
            check(m is not None and not m.error(), "record missing")
            e = json.loads(m.value())
            row = e["after"] or e["before"]
            source = e["source"]
            check((source["db"], source["schema"], source["table"]) ==
                  ("postgres", "public", "orders"), "unexpected source")
            check(json.loads(m.key()) == {"id": row["id"]}, "wrong event key")
            events.append(
                (m.offset(), e["op"], row["id"], row["state"] if e["after"] else None)
            )
        return events

    seed = read(2)
    check(
        [r[0] for r in seed] == [0, 1]
        and sorted((op, k, v) for _, op, k, v in seed)
        == [("r", 41, "NEW"), ("r", 42, "NEW")],
        seed,
    )
    wait(lambda: api(base + "offsets")["offsets"])
    (query,) = re.findall(
        r"```sql\n(.*?)```", next(course.glob("083-*md")).read_text(), re.S
    )

    def slot(active):
        row = sql(query).split("|")
        check(
            row[2:6] == ["orders_cdc", "postgres", "pgoutput", active]
            and (bool(row[6]) == (active == "t"))
            and row[7] and row[8]
            and row[9] in ("reserved", "extended")
            and row[10] == ""
            and int(row[11]) > 0
            and int(row[14]) >= 0,
            row,
        )
        print(
            "083 slot active, status, safe bytes, distance",
            active,
            row[9],
            row[11],
            row[14],
        )

    slot("t")
    api(base + "stop", method="PUT")
    wait(
        lambda: sql(
            "select active from pg_replication_slots where slot_name='orders_cdc';"
        )
        == "f"
    )
    sql(
        """begin; update orders set state='VOID' where id=41; rollback;
           insert into orders values(43,'NEW'); update orders set state='PAID' where id=41;
           delete from orders where id=42; update orders set state='SHIPPED' where id=41;"""
    )
    slot("f")
    api(base + "resume", method="PUT")
    wait(running)
    rows = read(4)
    check(
        rows
        == [
            (2, "c", 43, "NEW"),
            (3, "u", 41, "PAID"),
            (4, "d", 42, None),
            (5, "u", 41, "SHIPPED"),
        ],
        rows,
    )
    print("081 two snapshot reads, no rolled-back VOID, four streamed changes", rows)
    slot("t")
    model = runpy.run_path(str(course / "cdc-recovery-lab.py"))
    db = sqlite3.connect(":memory:")
    db.executescript(model["TARGET"])
    db.executemany("INSERT INTO orders VALUES(?,?)", model["SEED"])
    db.commit()
    try:
        model["apply"](db, rows[0], True)
    except InterruptedError:
        pass
    check(model["rows"](db) == model["SEED"], "rollback")
    for event in rows:
        check(model["apply"](db, event) == "applied", "apply")
    check(model["apply"](db, rows[0]) == "duplicate", "replay")
    check(model["rows"](db) == [(41, "SHIPPED"), (43, "NEW")], "state")
    c.commit(offsets=[TP(name, 0, 6)], asynchronous=False)
    sql("insert into orders values(44,'NEW');")
    fresh = read(1)[0]
    check(
        fresh == (6, "c", 44, "NEW") and model["apply"](db, fresh) == "applied", fresh
    )
    expected = [(41, "SHIPPED"), (43, "NEW"), (44, "NEW")]
    check(sql("SELECT id, state FROM public.orders ORDER BY id")
          == "41|SHIPPED\n43|NEW\n44|NEW", "unexpected source state")
    check(model["rows"](db) == expected, "unexpected target state")
    receipts = db.execute("SELECT * FROM receipts ORDER BY seq").fetchall()
    check(receipts == rows + [fresh], "receipt mismatch")
    check(c.get_watermark_offsets(TP(name, 0), timeout=10) == (0, 7), "topic bounds")
    c.commit(offsets=[TP(name, 0, 7)], asynchronous=False)
    check(c.committed([TP(name, 0)], timeout=10)[0].offset == 7, "commit")
    print("084 keys and source verified, rollback, replay, five receipts, source and sink match at commit 7")
    c.close()


def rollout(v1, v2, first, second):
    from confluent_kafka import Producer
    from confluent_kafka.schema_registry import SchemaRegistryClient
    from confluent_kafka.schema_registry.json_schema import (
        JSONSerializer,
        JSONDeserializer,
    )
    from confluent_kafka.serialization import SerializationContext, MessageField

    url = {"url": "http://127.0.0.1:8081"}
    sr = SchemaRegistryClient(url)
    writers = [
        JSONSerializer(json.dumps(schema), sr, conf={"auto.register.schemas": False})
        for schema in (v1, v2)
    ]
    decode = JSONDeserializer(None, schema_registry_client=SchemaRegistryClient(url))
    name = "orders.accepted"
    admin = AdminClient(cfg)
    admin.create_topics([NewTopic(name, 1, 1)])[name].result(20)
    ctx = SerializationContext(name, MessageField.VALUE)
    fixtures = runpy.run_path(str(course / "reader-matrix.py"))
    old, new = fixtures["readers"]()
    history = [
        fixtures["V1"],
        fixtures["V2"],
        dict(fixtures["V1"], event_id="evt-44-1", order_id="ord-44"),
    ]
    p = Producer({**cfg, "acks": "all", "enable.idempotence": True})
    for i in range(100):
        pad = dict(history[0], event_id=f"pad-{i}")
        p.produce(name, writers[0](pad, ctx), pad["order_id"])
    for writer, event in zip((0, 1, 0), history):
        p.produce(name, writers[writer](event, ctx), event["order_id"])
    check(not p.flush(30), "publish")
    c = Consumer({**cfg, "group.id": "billing", "enable.auto.commit": False})
    c.assign([TP(name, 0, 100)])
    rejected = []
    for i, (expected, sid) in enumerate(zip(history, [first, second, first]), 100):
        m = c.poll(15)
        check(m is not None and not m.error() and m.offset() == i, "offset")
        raw = m.value()
        check(raw[0] == 0 and int.from_bytes(raw[1:5], "big") == sid, "schema ID")
        record = decode(raw, ctx)
        check(
            record == expected
            and m.key().decode() == record["order_id"]
            and new.is_valid(record),
            "decode",
        )
        if not old.is_valid(record):
            rejected.append(i)
    c.close()
    check(rejected == [101], rejected)
    print(
        "085/086 serializer and fresh registry reader verified v1/v2/v1 frames at 100-102, old validator rejected 101"
    )


def registry():
    wait(lambda: api("schemas/types"))
    subject = "orders.accepted-value"

    def schema(s):
        return {"schemaType": "JSON", "schema": json.dumps(s)}

    v1, v2 = [
        json.loads((course / f"order-accepted{v}.schema.json").read_text())
        for v in ("", "-v2")
    ]
    versions = "subjects/" + subject + "/versions"
    first = api(versions, schema(v1), "POST")["id"]
    info = api(versions + "/1")
    check(info["id"] == first and json.loads(info["schema"]) == v1, "lookup")
    check(subject in api(f"schemas/ids/{first}/subjects"), "subject lookup")
    print("085 v1 ID", first, "subject and schema verified")
    required = {**v2, "required": v2["required"] + ["coupon"]}
    for policy in ("FULL_TRANSITIVE", "FORWARD_TRANSITIVE", "BACKWARD_TRANSITIVE"):
        api("config/" + subject, {"compatibility": policy}, "PUT")
        check(api("config/" + subject)["compatibilityLevel"] == policy, policy)
        verdicts = []
        for candidate in (v1, v2, required):
            result = api(
                "compatibility/" + versions + "?verbose=true", schema(candidate), "POST"
            )
            verdicts.append(result["is_compatible"])
        print("086", policy, "same, optional, required", verdicts)
        check(verdicts == [True, policy == "BACKWARD_TRANSITIVE", False], verdicts)
    if verdicts[1]:
        second = api(versions, schema(v2), "POST")["id"]
        check(second != first and api(versions) == [1, 2], "versions")
        print("086 optional registered under BACKWARD_TRANSITIVE", second)
        rollout(v1, v2, first, second)
    check(api(versions, schema(v1), "POST")["id"] == first, "reuse")


if __name__ == "__main__":
    check(
        os.getenv("RUNNER_ENVIRONMENT") == "github-hosted"
        and prefix.startswith("lab-"),
        "runner",
    )
    {"cdc": cdc, "registry": registry}[mode]()
