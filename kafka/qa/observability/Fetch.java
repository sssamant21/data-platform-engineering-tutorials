import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.locks.LockSupport;
import java.time.Duration;
import java.lang.management.ManagementFactory;
import org.apache.kafka.clients.consumer.*;
import org.apache.kafka.clients.producer.*;
import org.apache.kafka.common.TopicPartition;
import org.apache.kafka.common.serialization.*;

class Fetch {
    static void check(boolean ok) {
        if (!ok) throw new IllegalStateException("fetch evidence mismatch");
    }
    static final int N = 1200;
    static long heap() { return ManagementFactory.getMemoryMXBean().getHeapMemoryUsage().getUsed(); }
    static void trial(String seed, int minimum) throws Exception {
        String topic = "fetch" + minimum;
        var p = new Properties();
        p.put("bootstrap.servers",seed);
        p.put("enable.auto.commit","false");
        p.put("fetch.min.bytes",String.valueOf(minimum));
        p.put("fetch.max.wait.ms","500");
        p.put("max.poll.records","20");
        p.put("group.id",topic);
        var pp = new Properties();
        pp.put("bootstrap.servers",seed);
        pp.put("acks","all");
        var ready = new CountDownLatch(6);
        long[] targets = new long[N], done = new long[N], delay = new long[N];
        byte[] payload = new byte[1024];
        var cpu = (com.sun.management.OperatingSystemMXBean)ManagementFactory.getOperatingSystemMXBean();
        try (var pool = Executors.newFixedThreadPool(6);
             var producer = new KafkaProducer<>(pp,new IntegerSerializer(),new ByteArraySerializer())) {
            var futures = new ArrayList<Future<Double>>();
            for (int i=0; i<6; i++) {
                final int j = i;
                futures.add(pool.submit(() -> {
                    try (var consumer = new KafkaConsumer<>(p,new IntegerDeserializer(),new ByteArrayDeserializer())) {
                        var parts = List.of(new TopicPartition(topic,j),new TopicPartition(topic,j+6));
                        consumer.assign(parts);
                        for (var tp:parts) consumer.seek(tp,0);
                        check(consumer.endOffsets(parts).values().stream().allMatch(end -> end==0));
                        ready.countDown();
                        int count=0;
                        long deadline=System.nanoTime()+40_000_000_000L;
                        while (count<N/6 && System.nanoTime()<deadline) {
                            var batch=consumer.poll(Duration.ofMillis(250));
                            check(batch.count()<=20);
                            for (var record:batch) {
                                int id=record.key();
                                check(record.partition()==id%12 && Arrays.equals(record.value(),payload) && done[id]==0);
                                done[id]=System.nanoTime();
                                count++;
                            }
                        }
                        check(count==N/6);
                        for (var tp:parts) check(consumer.position(tp)==100);
                        return consumer.metrics().entrySet().stream()
                            .filter(e -> e.getKey().group().equals("consumer-fetch-manager-metrics")
                                && e.getKey().name().equals("fetch-total"))
                            .mapToDouble(e -> ((Number)e.getValue().metricValue()).doubleValue()).findFirst().orElseThrow();
                    }
                }));
            }
            check(ready.await(25,TimeUnit.SECONDS));
            check(producer.partitionsFor(topic).size()==12);
            long begin=System.nanoTime(), cpu0=cpu.getProcessCpuTime();
            var acks=new ArrayList<Future<RecordMetadata>>();
            for (int i=0;i<N;i++) {
                targets[i]=begin+1_000_000L*i;
                var record = new ProducerRecord<>(topic,i%12,i,payload);
                long remaining;
                while ((remaining=targets[i]-System.nanoTime())>0) LockSupport.parkNanos(remaining);
                delay[i]=System.nanoTime()-targets[i];
                acks.add(producer.send(record));
            }
            for (var a:acks) a.get(15,TimeUnit.SECONDS);
            double fetches=0;
            for (var f:futures) fetches+=f.get(45,TimeUnit.SECONDS);
            double seconds=(Arrays.stream(done).max().orElseThrow()-begin)/1e9;
            for(int i=0;i<N;i++) {
                check(done[i]>=targets[i]);
                done[i]-=targets[i];
            }
            Arrays.sort(done);
            Arrays.sort(delay);
            int rank = (99*N + 99)/100 - 1;
            System.out.printf(Locale.ROOT,"051 min=%d generator_p99_ms=%.3f %s%n",
                minimum, delay[rank]/1e6, delay[rank]>5_000_000L ? "INVALID generator delay" : "within scheduling limit");
            System.out.printf(Locale.ROOT,"051 min=%d ids=%d p99_ms=%.2f records/s=%.1f fetches/s=%.1f client_cpu_ms=%.1f end_heap_MiB=%.1f%n",
                minimum,N,done[rank]/1e6,N/seconds,fetches/seconds,(cpu.getProcessCpuTime()-cpu0)/1e6,heap()/1048576.);
        }
    }
    public static void main(String[] args) throws Exception {
        trial(args[0],1);
        trial(args[0],65536);
    }
}
