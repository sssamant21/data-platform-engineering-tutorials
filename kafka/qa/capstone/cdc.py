"""Only for the disposable containers started by streams/hosted.sh."""

from pathlib import Path
import io, json, os, runpy, sqlite3, tempfile, time
from contextlib import redirect_stdout, closing
from confluent_kafka import Consumer, TopicPartition
from confluent_kafka.admin import AdminClient, NewTopic

qa = Path(__file__).resolve().parents[1]
h = runpy.run_path(str(qa / "streams/hosted.py"))
api, sql, check, wait, cfg, course = [
    h[k] for k in ("api", "sql", "check", "wait", "cfg", "course")
]
check(
    os.getenv("RUNNER_ENVIRONMENT") == "github-hosted"
    and h["prefix"].startswith("lab-"),
    "runner",
)
wait(lambda: api("connector-plugins"))
print("Connect", api("")["version"], "PostgreSQL", sql("show server_version;"))
sql("CREATE DATABASE orders_lab;")


def query(s):
    return sql("\\connect orders_lab\n" + s)


query((course / "orders-source.sql").read_text())
query("BEGIN; SELECT checkout.accept_order('rollback','void',7); ROLLBACK;")
check(query("select count(*) from checkout.outbox;") == "0", "rollback")
query(
    "CREATE ROLE orders_reader LOGIN REPLICATION PASSWORD '"
    + os.environ["POSTGRES_PASSWORD"]
    + "'; GRANT USAGE ON SCHEMA checkout TO orders_reader; GRANT SELECT ON checkout.outbox TO orders_reader;"
)
name = "orders.accepted"
admin = AdminClient(cfg)
admin.create_topics([NewTopic(name, 12, 1)])[name].result(30)
template = json.loads((course / "orders-cdc.json").read_text())
options = template["config"]
options.update(
    {
        "database.hostname": "127.0.0.1",
        "database.password": os.environ["POSTGRES_PASSWORD"],
        "database.sslmode": "disable",
    }
)
del options["database.sslrootcert"]
base = "connectors/orders-cdc/"
api(base + "config", options, "PUT")


def running():
    status = api(base + "status")
    states = [t["state"] for t in status["tasks"]]
    check(
        "FAILED" not in states and status["connector"]["state"] != "FAILED",
        "task failure",
    )
    return states == ["RUNNING"]


wait(running)
wait(
    lambda: query(
        "select active from pg_replication_slots where slot_name='orders_lab_117';"
    )
    == "t"
)
time.sleep(5)
doc = next(course.glob("117-*.md")).read_text()
statement = doc.split('> "$evidence/source.jsonl"\n')[1].split("\nSQL\n")[0]
source = [json.loads(line) for line in query(statement).splitlines()]
check(len(source) == 3, "source count")
with closing(Consumer({**cfg, "group.id": "bounds", "enable.auto.commit": False})) as c:

    def ready():
        return (
            running()
            and sum(
                c.get_watermark_offsets(TopicPartition(name, i), timeout=8)[1]
                for i in range(12)
            )
            >= 3
        )

    wait(ready)
    c.assign([TopicPartition(name, i, 0) for i in range(12)])
    probe = c.poll(20)
    check(probe is not None and not probe.error(), "probe")
    print("Header names", [k for k, _ in probe.headers() or []])
audit = runpy.run_path(str(course / "orders_audit.py"))
with tempfile.TemporaryDirectory() as d:
    for attempt in range(2):
        out = io.StringIO()
        with redirect_stdout(out):
            audit["capture"](cfg["bootstrap.servers"])
        records = [audit["decode"](line) for line in out.getvalue().splitlines()]
        with closing(sqlite3.connect(Path(d) / "ledger.db")) as db:
            result = audit["reconcile"](source, records, db)
            check(
                result
                == dict(deliveries=3, repeats=3 * attempt, orders=3, usd_cents=6000),
                result,
            )
            print("PASS bounded capture", attempt, result)
print("PASS rollback excluded, publication active, keys and event identities matched")
