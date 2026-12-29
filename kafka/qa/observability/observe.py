"""Verify the course artifacts on the local runner. Only synthetic order data."""
import base64
import csv
import json
import os
from pathlib import Path
import re
import runpy
import secrets
import shutil
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import subprocess
from threading import Thread
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

from confluent_kafka import Producer, Consumer, TopicPartition as TP
from confluent_kafka.admin import NewTopic

HERE = Path(__file__).resolve().parent


def http(addr, path, data=None, token=None):
    req = Request("http://"+addr+path)
    if data is not None:
        req.add_header("Content-Type", "application/json")
        req.data = json.dumps(data).encode()
    if token:
        req.add_header("Authorization", "Basic "+token)
    try:
        with urlopen(req, timeout=10) as response:
            return json.load(response)
    except HTTPError as e:
        raise RuntimeError((path, e.code, e.read()[:220])) from e


def available(addr, path):
    try:
        with urlopen("http://"+addr+path, timeout=2) as r:
            return r.status == 200
    except (URLError, TimeoutError):
        return False


def monitor(lab, course, check, wait):
    state = {"pending":False, "stale":False, "spans":[]}
    began = time.time()

    class Endpoint(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            now = time.time()
            # Accelerated synthetic deadline counts, independent of Kafka record traffic.
            slots = int(now-began)
            age = 180 if state["stale"] else 1
            body = (f"lab_orders_due_total {500*slots}\nlab_orders_late_total {100*slots}\n"
                    f"lab_last_reconcile_seconds {now-age}\n")
            if state["pending"]:
                for p, (count, created) in enumerate([(1,20),(2,110)]):
                    body += f'lab_pending_events{{partition="{p}"}} {count}\n'
                    body += f'lab_oldest_pending_created_seconds{{partition="{p}"}} {state["pending"]-120+created}\n'
            self.send_response(200)
            self.send_header("Content-Type","text/plain; version=0.0.4")
            self.end_headers()
            self.wfile.write(body.encode())

        def do_POST(self):
            from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest
            if self.path != "/v1/traces":
                self.send_error(404)
                return
            request = ExportTraceServiceRequest.FromString(self.rfile.read(int(self.headers["Content-Length"])))
            for resource in request.resource_spans:
                for scope in resource.scope_spans:
                    state["spans"].extend(scope.spans)
            self.send_response(200)
            self.send_header("Content-Type","application/x-protobuf")
            self.end_headers()

    endpoint = ThreadingHTTPServer(("127.0.0.1",int(lab.app.split(":")[1])), Endpoint)
    lab.stack.callback(endpoint.server_close)
    Thread(target=endpoint.serve_forever,daemon=True).start()
    lab.stack.callback(endpoint.shutdown)
    jobs = []
    for name, ids in [("kafka-brokers",lab.brokers),("kafka-controllers",lab.controllers),
                      ("kafka-lab",lab.brokers),("order-reconciler",[None])]:
        targets = []
        for i in ids:
            labels = {"cluster":"orders-lab"}
            if i is None:
                labels["pipeline"] = "orders"
            else:
                labels["instance"] = f"b{i}" if i in lab.brokers else f"c{i}"
            targets.append({"targets":[lab.app if i is None else lab.jmx[i]],"labels":labels})
        jobs.append({"job_name":name,"static_configs":targets})
    config = {"global":{"scrape_interval":"4s","scrape_timeout":"4s"},
              "rule_files":[str(course/"order-freshness.rules.yml")],"scrape_configs":jobs}
    prom = lab.root/"prom.yml"
    prom.write_text(json.dumps(config))
    lab.spawn("prom",["prometheus","--config.file="+str(prom),"--web.listen-address="+lab.prom,
                      "--storage.tsdb.path="+str(lab.root/"tsdb"),"--storage.tsdb.retention.time=1d"])
    wait(lambda: available(lab.prom,"/-/ready"), 35)

    def query(expr):
        result = http(lab.prom,"/api/v1/query?"+urlencode({"query":expr}))
        check(result["status"]=="success",expr)
        return [float(i["value"][1]) for i in result["data"]["result"]]
    wait(lambda: query("sum(up)")==[len(lab.addr)+len(lab.brokers)+1])
    print("055 all targets scraped")
    return state,query


def dashboard(lab, course, check, wait, query):
    home = lab.grafana
    password = secrets.token_hex(22)
    token = base64.b64encode(("admin:"+password).encode()).decode()
    env = {"PATH":os.environ["PATH"],"GF_SECURITY_ADMIN_PASSWORD":password,
           "GF_SERVER_HTTP_ADDR":"127.0.0.1","GF_SERVER_HTTP_PORT":lab.graf.split(":")[1],
           "GF_PATHS_DATA":str(lab.root/"graf-data"),"GF_PATHS_LOGS":str(lab.root/"graf-log"),
           "GF_ANALYTICS_REPORTING_ENABLED":"false","GF_ANALYTICS_CHECK_FOR_UPDATES":"false",
           "GF_ANALYTICS_CHECK_FOR_PLUGIN_UPDATES":"false","GF_PLUGINS_PREINSTALL_DISABLED":"true",
           "GF_NEWS_NEWS_FEED_ENABLED":"false","HOME":str(lab.root)}
    lab.spawn("graf",[home/"bin/grafana","server","--homepath",home],env=env,cwd=home)
    wait(lambda: available(lab.graf,"/api/health"),45)

    def api(path, data=None):
        return http(lab.graf,"/api/"+path,data,token)
    api("datasources",{"name":"Lab","type":"prometheus","uid":"labprom","access":"proxy",
                        "url":"http://"+lab.prom,"isDefault":True})
    raw = json.loads((course/"broker-controller-dashboard.json").read_text())
    response = api("dashboards/import", {"dashboard":raw, "overwrite":False,
                   "inputs":[{"name":"DS_PROMETHEUS","type":"datasource","pluginId":"prometheus","value":"labprom"}]})
    saved = api("dashboards/uid/"+response["uid"])["dashboard"]
    check(len(saved["panels"])==12,"panel count")
    wait(lab.ready)
    wait(lambda: query('sum(up{job="kafka-brokers"})')==[6] and query('sum(lab_under_replicated{job="kafka-brokers"})')==[0])
    values = []
    for panel in saved["panels"]:
        check(panel["datasource"]["uid"]=="labprom",panel["title"])
        expr = panel["targets"][0]["expr"].replace("$cluster","orders-lab")
        result = query(expr)
        check(result,panel["title"])
        values.append(result)
    check(values[:4]==[[len(lab.brokers)],[len(lab.controllers)],[1],[len(lab.brokers)]],values)
    check(all(not any(values[i]) for i in (6,7,8,9)) and min(values[11])>0,values)
    print("056 Grafana imported and evaluated 12 panels, first row",values[:4])
    return response["uid"],password


def create(lab, name, count, wait):
    layout = [[lab.brokers[(i+j)%len(lab.brokers)] for j in range(3)] for i in range(count)]
    spec = NewTopic(name,count,replica_assignment=layout,config={"min.insync.replicas":"2"})
    lab.admin.create_topics([spec],request_timeout=25)[name].result(30)
    wait(lambda: healthy(lab,name,layout))
    return layout


def healthy(lab,name,layout,down=None):
    t = lab.admin.list_topics(timeout=5).topics.get(name)
    return (t and len(t.partitions)==len(layout) and all(
        t.partitions[i].replicas==row and set(t.partitions[i].isrs)==set(row)-{down}
        and t.partitions[i].leader in t.partitions[i].isrs for i,row in enumerate(layout)))


def cli(lab,course,n):
    client = lab.root/"client.properties"
    client.write_text("security.protocol=PLAINTEXT\n")
    env = {"PATH":os.environ["PATH"],"LAB_BOOTSTRAP":lab.addr[10],"LAB_GROUP":"indexer",
           "REVIEWER_CONFIG":str(client),"KAFKA_HEAP_OPTS":"-Xms48m -Xmx192m",
           "KAFKA_OPTS":"-XX:ActiveProcessorCount=2"}
    block, = [s for s in re.findall(r"```bash\n(.*?)```",next(course.glob(f"{n:03}-*md")).read_text(),re.S)
              if "bin/kafka-" in s]
    return subprocess.check_output(["bash","-c",block],cwd=lab.home,env=env,text=True,timeout=80)


def trace(lab, course, check, wait, state):
    from opentelemetry import trace as ot
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator
    from contextlib import closing
    from opentelemetry.sdk.trace.sampling import ALWAYS_ON
    from opentelemetry.sdk.resources import Resource
    import requests
    session = requests.Session()
    session.trust_env = False
    provider = TracerProvider(sampler=ALWAYS_ON, resource=Resource({"service.name":"order-lab"}))
    provider.add_span_processor(SimpleSpanProcessor(
        OTLPSpanExporter(endpoint="http://"+lab.app+"/v1/traces",session=session,timeout=5)))
    lab.stack.callback(provider.shutdown)
    tracer = provider.get_tracer("lab")
    carrier = {}
    propagator = TraceContextTextMapPropagator()
    layout = create(lab,"orders",2,wait)
    producer = Producer({**lab.cfg,"acks":"all","enable.idempotence":True})
    with (course/"freshness-events.csv").open() as f:
        ledger = list(csv.DictReader(f))
    events = {(int(r["partition"]),int(r["offset"])):r["event_id"] for r in ledger}
    for p,start,end in [(0,100,104),(1,200,204)]:
        for offset in range(end):
            value = events.get((p,offset),"pad")
            if value=="E02":
                with tracer.start_as_current_span("send",kind=ot.SpanKind.PRODUCER):
                    propagator.inject(carrier)
                    positions = []
                    producer.produce("orders",value,partition=p,headers=list(carrier.items()),
                                     on_delivery=lambda e,m: positions.append((e,m.offset())))
                    check(producer.flush(12)==0 and positions==[(None,101)],"producer offset")
            else:
                producer.produce("orders",value,partition=p)
    check(producer.flush(15)==0,"flush")
    with closing(Consumer({**lab.cfg,"group.id":"indexer","enable.auto.commit":False})) as c:
        for p,start,position,commit,end in [(0,100,104,104,104),(1,200,203,202,204)]:
            part = TP("orders",p)
            check(c.get_watermark_offsets(part,timeout=8)==(0,end),"end")
            c.assign([TP("orders",p,start)])
            for i in range(start,position):
                m = c.poll(10)
                check(m is not None and not m.error() and m.offset()==i and
                      m.value().decode()==events[p,i],"consumed record")
                if (p,i)==(0,101):
                    extracted = propagator.extract({k:v.decode() for k,v in m.headers()})
                    source = ot.get_current_span(extracted).get_span_context()
                    check(source.is_valid,"traceparent")
                    with tracer.start_as_current_span("process",links=[ot.Link(source)],
                                                      kind=ot.SpanKind.CONSUMER) as span:
                        with tracer.start_as_current_span("index") as child:
                            child.set_status(ot.Status(ot.StatusCode.ERROR,"synthetic timeout"))
                        span.add_event("retry_pending")
            check(c.position([part])[0].offset==position,"position")
            # Reproduce the intentionally unsafe paper checkpoint only in this new group.
            c.commit(offsets=[TP("orders",p,commit)],asynchronous=False)
            check(c.committed([part],timeout=10)[0].offset==commit,"commit")
    send, process, index = [next(s for s in state["spans"] if s.name==n) for n in ("send","process","index")]
    check(len(state["spans"])==3 and process.trace_id!=send.trace_id and
          process.links[0].trace_id==send.trace_id and process.links[0].span_id==send.span_id and
          index.trace_id==process.trace_id and index.parent_span_id==process.span_id and
          process.events[0].name=="retry_pending" and index.status.code==2,"OTLP relationships")
    print("058 three OTLP spans received, producer link, child error and retry event verified")
    state["pending"]=time.time()
    out = cli(lab,course,57)
    for p,commit,end,lag in [(0,104,104,0),(1,202,204,2)]:
        check(re.search(rf"indexer\s+orders\s+{p}\s+{commit}\s+{end}\s+{lag}\s",out),out)
    print("057 CLI lag 0 and 2, position 104 and 203, unfinished E02 at offset 101")
    return layout


def render(lab, uid, password, check):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as api:
        browser = api.chromium.launch(executable_path=os.environ.get("CHROMIUM"),args=["--disable-dev-shm-usage","--lang=en-US"])
        page = browser.new_page(locale="en-US",viewport={"width":1600,"height":3200})
        base = "http://"+lab.graf
        page.route("**/*",lambda route: route.continue_() if route.request.url.startswith(base+"/") else route.abort())
        response = page.request.post(base+"/login",data={"user":"admin","password":password})
        check(response.ok,"local login")
        page.goto(base+"/d/"+uid+"/lab?from=now-2m&to=now",wait_until="domcontentloaded")
        titles = [p["title"] for p in json.loads((HERE.parents[1]/"edition-2/broker-controller-dashboard.json").read_text())["panels"]]
        for title in titles:
            page.get_by_text(title,exact=True).first.wait_for(timeout=30000)
        page.wait_for_function("""titles => titles.every((title,i) =>
            document.body.innerText.includes(title+'\\n'+[6,3,1,6][i]))""",arg=titles[:4],timeout=30000)
        body = page.locator("body").inner_text()
        check("No data" not in body and "Panel error" not in body,"render")
        print("056 Chromium rendered all titles and counts 6/3/1/6")
        browser.close()


def exercise(lab, course, check, wait):
    state, query = monitor(lab,course,check,wait)
    collector = lab.spawn("iostat", ["iostat","-x","-y","1","60"])
    layout = trace(lab,course,check,wait,state)
    wait(lambda: query('sum(lab_kafka_messages_total{job="kafka-lab",topic="orders"})')==[308])
    print("055 topic counter reconciled 308 records across leaders")
    uid, password = dashboard(lab,course,check,wait,query)
    render(lab,uid,password,check)
    report = cli(lab,course,56)
    check(lab.cid in report and len(re.findall(r"(?m)^\d+.*\bFollower\b",report))==2,
          "quorum replication")
    print("056 both chapter commands verified cluster identity and two followers")
    layouts = {"orders":layout}
    for name in ("fetch1","fetch65536"):
        layouts[name]=create(lab,name,12,wait)
    subprocess.run(lab.java+[HERE/"Fetch.java",lab.addr[10]],cwd=lab.root,check=True,timeout=130)
    check(collector.wait(timeout=75)==0,"iostat")
    verify(lab,course,check,wait,state,query,layouts)


def verify(lab,course,check,wait,state,q,layouts):
    def gauges(metric):
        return q(metric+'{job="kafka-brokers"}')
    check(len(gauges("lab_heap_bytes"))==6 and min(gauges("lab_heap_bytes"))>0,"heap")
    check(min(gauges("lab_process_cpu_nanoseconds"))>0,"cpu")
    check(max(q('lab_produce_p99_ms{job="kafka-brokers",stage="TotalTime"}'))>0,"produce")
    samples = (lab.root/"iostat.log").read_text()
    check(samples.count("avg-cpu:")>=60,"iostat samples")
    print("052 six JVM heap gauges, CPU time and Produce timing observed, 60 iostat intervals")
    disk = sorted(f.stat().st_size for f in lab.root.glob("data-*/orders-*/*.log"))
    check(len(disk)==6 and disk==sorted(gauges("lab_log_bytes")),"replica lengths")
    print("053 orders log bytes including followers",sum(disk),"from six files")
    lesson = next(course.glob("057-*md")).read_text()
    age, missing = re.findall(r"```promql\n(.*?)```",lesson,re.S)
    ages = sorted(q(age))
    check(len(ages)==2 and ages[1]>=100 and abs(ages[1]-ages[0]-90)<.01 and not q(missing),"ages")
    print("057 two pending age series, E02 older by 90s despite zero committed lag")
    unknown = 'ALERTS{alertname="LabOrdersReconciliationUnknown",alertstate="firing"}'
    alert = 'ALERTS{alertname="LabOrdersFreshnessBudgetBurn",alertstate="firing"}'
    wait(lambda: q(alert)==[1] and not q(unknown))
    state["stale"]=True
    print("059 live burn alert fired on accelerated synthetic counters")
    victim=12
    old = lab.root/f"data-{victim}"
    lab.finish(lab.nodes.pop(victim))
    wait(lambda: all(healthy(lab,n,v,victim) for n,v in layouts.items()))
    wait(lambda: q('up{job="kafka-brokers",instance="b12"}')==[0] and
         sum(gauges("lab_at_min_isr"))>0 and sum(gauges("lab_under_replicated"))>0)
    check(sum(gauges("lab_under_min_isr"))==0,"under minimum")
    print("055/056 b12 scrape down, at-min and under-replicated positive, below-min zero")
    old.rename(lab.root/"retired")
    began=time.monotonic()
    lab.start(victim)
    wait(lab.ready)
    wait(lambda: all(healthy(lab,n,v) for n,v in layouts.items()),120)
    elapsed=time.monotonic()-began
    wait(lambda: q('sum(up{job="kafka-brokers"})')==[6] and
         sum(gauges("lab_under_replicated"))==0 and sum(gauges("lab_at_min_isr"))==0)
    identity = lambda path: re.search(r"(?m)^directory.id=(\S+)", (path/"meta.properties").read_text())[1]
    check(identity(old)!=identity(lab.root/"retired"),"new storage")
    print(f"054 b12 empty-directory restart to full lab ISR {elapsed:.2f}s, all 26 partitions recovered")
    wait(lambda: not q(alert) and q(unknown)==[1] and q('time()-lab_last_reconcile_seconds{pipeline="orders"}')[0]>90)
    print("059 stale evidence raised reconciliation warning and suppressed burn alert")
    state["stale"]=False
    wait(lambda: q(alert)==[1] and not q(unknown))
    print("059 fresh evidence cleared warning and restored burn alert without a notification route")
