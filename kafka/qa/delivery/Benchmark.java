import java.io.*;
import java.time.Duration;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.locks.LockSupport;
import java.util.concurrent.atomic.AtomicReference;
import java.nio.charset.StandardCharsets;
import org.apache.kafka.clients.consumer.*;
import org.apache.kafka.clients.producer.*;
import org.apache.kafka.common.TopicPartition;
import org.apache.kafka.common.serialization.*;

class Benchmark {
    static void check(boolean value) {
        if (!value) throw new IllegalStateException("benchmark integrity");
    }

    static double p99(long[] times, int lo, int hi) {
        long[] copy = Arrays.copyOfRange(times, lo, hi);
        Arrays.sort(copy);
        return copy[(int)Math.ceil(0.99 * copy.length)-1] / 1e6;
    }

    static Properties load(String name) throws Exception {
        Properties p = new Properties();
        try (var file = new FileInputStream(name)) { p.load(file); }
        return p;
    }

    static void trial(String seed, String topic, String profile, boolean phases) throws Exception {
        int spacing = topic.equals("calibration") ? 4 : 1;
        int n = phases ? 6600 : 1200;
        Properties base = load("reviewer.properties");
        base.put("bootstrap.servers", seed);
        Properties p = load(profile);
        p.putAll(base);
        base.put("enable.auto.commit", "false");
        base.put("fetch.max.wait.ms", "50");
        byte[][] corpus = new byte[1200][];
        try (var file = new DataInputStream(new FileInputStream(phases ? "random" : "orders"))) {
            for (int i=0; i<1200; i++) {
                int bytes = file.readInt();
                corpus[i] = file.readNBytes(bytes);
                check(corpus[i].length == bytes);
            }
        }
        var records = new ArrayList<ProducerRecord<String,byte[]>>();
        long[] schedule = new long[n], delay = new long[n], ack = new long[n], receipt = new long[n];
        long next = 0;
        for (int i=0; i<n; i++) {
            var record = new ProducerRecord<>(topic, i%12, String.format(Locale.ROOT,"order-%06d",i), corpus[i%1200]);
            record.headers().add("run",topic.getBytes(StandardCharsets.UTF_8));
            record.headers().add("seq",Integer.toString(i).getBytes(StandardCharsets.UTF_8));
            records.add(record);
            schedule[i] = next;
            next += phases ? spacing * (i>=3600 && i<5400 ? 333333 : 1000000) : 500000;
        }
        var failed = new AtomicReference<Exception>();
        var partitions = new ArrayList<TopicPartition>();
        for (int i=0; i<12; i++) partitions.add(new TopicPartition(topic,i));
        try (var writer = new KafkaProducer<>(p, new StringSerializer(), new ByteArraySerializer());
             var reader = new KafkaConsumer<>(base, new StringDeserializer(), new ByteArrayDeserializer());
             var pool = Executors.newSingleThreadExecutor()) {
            reader.assign(partitions);
            for (var tp : partitions) reader.seek(tp,0);
            check(reader.endOffsets(partitions).values().stream().allMatch(x -> x == 0));
            check(writer.partitionsFor(topic).size()==12);
            long start = System.nanoTime()+100_000_000L;
            var observe = pool.submit(() -> {
                int count = 0;
                while (count < n && System.nanoTime()-start < 60_000_000_000L) {
                    var batch = reader.poll(Duration.ofMillis(150));
                    long now = System.nanoTime();
                    for (var m : batch) {
                        int i = Integer.parseInt(new String(m.headers().lastHeader("seq").value(),StandardCharsets.UTF_8));
                        check(topic.equals(new String(m.headers().lastHeader("run").value(),StandardCharsets.UTF_8)));
                        check(receipt[i]==0 && m.partition()==i%12 && m.key().equals(records.get(i).key())
                              && Arrays.equals(m.value(),corpus[i%1200]));
                        receipt[i] = now-start-schedule[i];
                        count++;
                    }
                }
                check(count==n);
            });
            for (int i=0; i<n; i++) {
                final int j = i;
                long target = start + schedule[i];
                long remaining;
                while ((remaining = target-System.nanoTime())>0) LockSupport.parkNanos(remaining);
                long sent = System.nanoTime();
                delay[i] = sent-target;
                writer.send(records.get(i), (m,e) -> {
                    if (e!=null) failed.set(e);
                    else ack[j] = System.nanoTime()-sent;
                });
            }
            writer.flush();
            observe.get(65,TimeUnit.SECONDS);
            check(failed.get()==null && Arrays.stream(ack).allMatch(x -> x>0));
            check(reader.endOffsets(partitions).values().stream().allMatch(x -> x==n/12));
            double bytes = writer.metrics().entrySet().stream()
                .filter(e -> e.getKey().group().equals("producer-metrics") && e.getKey().name().equals("outgoing-byte-total"))
                .mapToDouble(e -> ((Number)e.getValue().metricValue()).doubleValue()).findFirst().orElseThrow();
            double retries = writer.metrics().entrySet().stream()
                .filter(e -> e.getKey().group().equals("producer-metrics") && e.getKey().name().equals("record-retry-total"))
                .mapToDouble(e -> ((Number)e.getValue().metricValue()).doubleValue()).findFirst().orElseThrow();
            System.out.printf(Locale.ROOT,"%s records=%d reconciled outgoing-byte-total=%.0f retries=%.0f%n",topic,n,bytes,retries);
            int lo = phases ? 600 : 0;
            for (int hi : phases ? new int[]{3600,5400,6600} : new int[]{1200}) {
                System.out.printf(Locale.ROOT,"[%d,%d) p99 ms delay=%.2f ack=%.2f receipt=%.2f%n",
                    lo, hi, p99(delay,lo,hi), p99(ack,lo,hi), p99(receipt,lo,hi));
                // Apply the same timing gates to A, B and rollback before rounding.
                String status = p99(delay,lo,hi)>5 ? "INVALID generator delay" :
                    p99(ack,lo,hi)>50 || p99(receipt,lo,hi)>200 ? "HOLD latency" : "within scaled thresholds";
                System.out.println(status);
                lo = hi;
            }
        }
    }

    public static void main(String[] args) throws Exception {
        trial(args[0],"profile","A",true);
        trial(args[0],"calibration","A",true);
        trial(args[0],"baseline","A",false);
        trial(args[0],"compressed","B",false);
        trial(args[0],"rollback","A",false);
    }
}
