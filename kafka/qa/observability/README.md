# Edition 2 · Observability lab, Chapters 051–060

## Reproduce

Use a trusted checkout and a disposable Linux host. The runner starts six brokers, three dedicated controllers, Prometheus, Grafana, an HTTP receiver and a headless browser. Allow memory for all of them, plus the Kafka command clients. The lab uses loopback endpoints without transport encryption. Run only on an isolated host. It has no external Kafka bootstrap or notification destination. Browser credentials are generated in memory. The runner replaces storage only inside its new temporary directory and removes the temporary data at exit.

The curriculum workflow runs the two Python checks without Promtool. For full local checks use Bash, Python 3.12, JDK 21, sysstat, the [Kafka 4.1.2 archive](https://archive.apache.org/dist/kafka/4.1.2/kafka_2.13-4.1.2.tgz), [JMX Exporter 1.0.1](https://repo.maven.apache.org/maven2/io/prometheus/jmx/jmx_prometheus_javaagent/1.0.1/jmx_prometheus_javaagent-1.0.1.jar), [Prometheus and Promtool 3.5.0](https://github.com/prometheus/prometheus/releases/tag/v3.5.0) and the extracted [Grafana 11.6.0 distribution](https://dl.grafana.com/oss/release/grafana-11.6.0.linux-amd64.tar.gz). Verify release checksums. The runner checks the Kafka and Java agent archives. Place prometheus, promtool and iostat on PATH. Use a fresh virtual environment.

```bash
python3 -I kafka/edition-2/check-capacity-observability.py --promtool
python3 -I kafka/qa/observability/incident.py
python3 -I kafka/qa/observability/alert_transitions.py
python3 -m pip install confluent-kafka==2.12.2 opentelemetry-sdk==1.37.0 opentelemetry-exporter-otlp-proto-http==1.37.0 playwright
python3 -m playwright install chromium
python3 -u kafka/qa/observability/run.py kafka_2.13-4.1.2.tgz jmx_prometheus_javaagent-1.0.1.jar grafana-v11.6.0
```

The standalone alert test uses one-second scrapes and rule evaluations in a temporary directory. It checks for exactly one firing alert after each change to the synthetic counters or timestamp. It does not send notifications.

Alternatively, set CHROMIUM to an installed headless Chromium executable. The measured run used Chromium 133 with an explicit en-US locale. Verify all 12 panel titles and first-row values in the rendered page. An imported dashboard alone is insufficient evidence of successful rendering.

## Measurement boundaries

- **051.** One JVM schedules 1,200 one-KiB values at 1 ms intervals per trial. Six consumers each own two fixed partitions. Only the minimum fetch size changes between the two configurations. Both cap polls at 20 records and wait at most 500 ms for the broker fetch minimum. Completion means a matching record observed by the client. The reported CPU and final heap cover the client JVM including the producer. Fetches per second use the sum of consumer fetch counters over the scheduled-start to last-receipt interval. JVM warm-up, run order and shared resources can affect these single trials.
- **052–054.** Read the JVM heap, process CPU time and Produce timing series, and collect the chapter's 60 iostat intervals. The data directory was on tmpfs. No physical device saturation or provider billing can be inferred. Compare the six nonempty orders segment lengths to the per-replica JMX log sizes. The timed restart includes formatting and starting a replacement broker with a new directory ID. The original data stays separate. This is a small replication test with synthetic data on one host, outside the capacity worksheet's traffic and storage envelope.
- **055–056.** The agent exposes selected MBeans without a remote JMX port. Two scrape jobs deliberately observe the same brokers for different exercises. Always select a job to avoid double counting. The dashboard uses kafka-brokers and kafka-controllers. The topic counter example uses kafka-lab. The Grafana import maps the Prometheus input to a new local data source.
- **057–058.** Produce synthetic padding, then recreate the eight ledger positions. The group commits are deliberately unsafe for P0. The pending ages come from the fixture's clock translated to epoch seconds. They are independent of lag. The SDK exports synthetic OTLP/HTTP protobuf spans to a temporary decoding receiver. It checks both link IDs, the separate trace, the child relationship and the retry event. The test sets an always-on sampler for this isolated tracer only. No production tracing backend, search index or external customer data is involved.
- **059–060.** The live rule group uses accelerated synthetic counters with 100 misses per 500 deadlines each second. A stale reconciliation timestamp must suppress the burn alert and raise the reconciliation warning even while traffic continues. Reintroducing fresh evidence must clear the warning and restore the burn alert. The short run lacks six hours of history and cannot reproduce the exact incident times. Use Promtool for sampled rule fixtures and incident.py for the exact 34-slot ledger. SQLite holds synthetic versioned destination rows. A wrong-version control demonstrates why matching totals alone are insufficient. No real notification or external repair is attempted.
