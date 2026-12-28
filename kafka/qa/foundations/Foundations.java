import java.time.Duration;
import java.util.*;
import java.util.concurrent.*;
import org.apache.kafka.clients.admin.*;
import org.apache.kafka.clients.consumer.*;
import org.apache.kafka.clients.producer.*;
import org.apache.kafka.common.*;
import org.apache.kafka.common.errors.NotEnoughReplicasException;
import org.apache.kafka.common.serialization.*;

// Adapted from Edition 1 Chapter002Lag and Chapter003LeaderFailover.
// Manual assignment makes position and replay checks independent of group rebalances.
public class Foundations {
    static Admin admin;
    static String seed, labSeed;
    static int unreachable;
    static final TopicPartition EVENTS = new TopicPartition("orders.events", 0);
    static final TopicPartition REQUEST = new TopicPartition("payments.requests", 1);
    static final TopicPartition STRICT = new TopicPartition("replicated", 0);

    static void check(boolean ok, String message) {
        if (!ok) throw new AssertionError(message);
    }

    static KafkaProducer<String,String> producer(String tx) {
        Properties p = new Properties();
        p.put("bootstrap.servers", seed);
        p.put("acks", "all");
        p.put("enable.idempotence", "true");
        p.put("delivery.timeout.ms", "12000");
        p.put("request.timeout.ms", "5000");
        if (tx != null) p.put("transactional.id", tx);
        return new KafkaProducer<>(p, new StringSerializer(), new StringSerializer());
    }

    static KafkaConsumer<String,String> reader(String group, TopicPartition part) {
        Properties p = new Properties();
        p.put("bootstrap.servers", seed);
        p.put("group.id", group);
        p.put("enable.auto.commit", "false");
        p.put("auto.offset.reset", "none");
        p.put("isolation.level", "read_committed");
        var c = new KafkaConsumer<>(p, new StringDeserializer(), new StringDeserializer());
        c.assign(List.of(part));
        return c;
    }

    static void send(KafkaProducer<String,String> p, TopicPartition tp, String value, long offset)
            throws Exception {
        var result = p.send(new ProducerRecord<>(tp.topic(), tp.partition(), "o42", value))
                      .get(20, TimeUnit.SECONDS);
        check(result.offset() == offset, tp + " unexpected offset " + result.offset());
    }

    static void read(KafkaConsumer<String,String> c, TopicPartition tp, long first, String... values) {
        long until = System.nanoTime() + Duration.ofSeconds(20).toNanos();
        int n = 0;
        while (n < values.length && System.nanoTime() < until) {
            for (var r : c.poll(Duration.ofMillis(300)).records(tp)) {
                check(n < values.length && r.offset() == first + n && "o42".equals(r.key())
                      && values[n].equals(r.value()), "record mismatch " + r);
                n++;
            }
        }
        check(n == values.length, "missing records " + tp);
    }

    static void commit(KafkaConsumer<String,String> c, TopicPartition tp, long next) {
        c.commitSync(Map.of(tp, new OffsetAndMetadata(next)));
        check(c.committed(Set.of(tp)).get(tp).offset() == next, "commit mismatch");
    }

    static void expectISR(String topic, int part, int leader, Integer... members) throws Exception {
        long until = System.nanoTime() + Duration.ofSeconds(45).toNanos();
        while (System.nanoTime() < until) {
            var info = admin.describeTopics(List.of(topic)).allTopicNames().get().get(topic)
                            .partitions().get(part);
            var ids = info.isr().stream().map(Node::id).sorted().toList();
            if (info.leader() != null && (leader < 0 || info.leader().id() == leader)
                && ids.equals(Arrays.asList(members))) {
                System.out.println(topic + "-" + part + " leader=" + info.leader().id() + " ISR=" + ids);
                return;
            }
            Thread.sleep(400);
        }
        throw new AssertionError("topology timeout " + topic + "-" + part);
    }

    static void baseline(KafkaProducer<String,String> p) throws Exception {
        long until = System.nanoTime() + Duration.ofSeconds(40).toNanos();
        while (admin.describeCluster().nodes().get().size() < 3 && System.nanoTime() < until)
            Thread.sleep(300);
        var brokers = admin.describeCluster().nodes().get().stream().map(Node::id).sorted().toList();
        check(brokers.equals(List.of(1,2,3)), "discovery failed");
        System.out.println("007 one seed discovered " + brokers);
        admin.createTopics(List.of(
            new NewTopic("discovery", Map.of(0,List.of(2,1),1,List.of(3,2))),
            new NewTopic("placement", Map.of(0,List.of(1,2),1,List.of(2,3))),
            new NewTopic("replicated", Map.of(0,List.of(1,2,3))).configs(Map.of("min.insync.replicas","2")),
            new NewTopic("orders.events", 2, (short)3),
            new NewTopic("payments.requests", 2, (short)3),
            new NewTopic("history", 1, (short)3),
            new NewTopic("routing", 3, (short)3)
        )).all().get();
        expectISR("placement",0,1,1,2);
        expectISR("placement",1,2,2,3);
        expectISR("replicated",0,1,1,2,3);
        expectISR("discovery",1,3,2,3);
        try (var client = new KafkaProducer<String,String>(
                Map.of("bootstrap.servers",labSeed,"acks","all","enable.idempotence",false,
                       "request.timeout.ms",1500,"delivery.timeout.ms",4500),
                new StringSerializer(),new StringSerializer())) {
            var leader = client.partitionsFor("discovery").stream()
                .filter(info -> info.partition()==1).findFirst().orElseThrow().leader();
            check(leader.id()==3 && leader.port()==unreachable, "expected unreachable metadata");
            send(client,new TopicPartition("discovery",0),"reachable",0);
            try {
                send(client,new TopicPartition("discovery",1),"unreachable",0);
                throw new AssertionError("unexpected route to broker 3");
            } catch (ExecutionException error) {
                if (!(error.getCause() instanceof org.apache.kafka.common.errors.TimeoutException)) throw error;
            }
        }
        send(p,new TopicPartition("discovery",1),"healthy",0);
        System.out.println("007 alternate endpoint timed out only on P1; primary listener wrote at offset 0");
        send(p, STRICT, "baseline", 0);
        send(p, new TopicPartition("placement",1), "via-b", 0);
        for (int i=0; i<18; i++) send(p,EVENTS,"padding",i);
        send(p,EVENTS,"e1",18);
        send(p,EVENTS,"e2",19);
        send(p,EVENTS,"e2",20);
        try (var dashboard = reader("dashboard",EVENTS);
             var analytics = reader("analytics",EVENTS)) {
            dashboard.seek(EVENTS,18);
            analytics.seek(EVENTS,18);
            read(analytics,EVENTS,18,"e1","e2","e2");
            commit(analytics,EVENTS,19);
            check(dashboard.position(EVENTS)==18, "reader interference");
            check(dashboard.endOffsets(Set.of(EVENTS)).get(EVENTS)-18==3, "lag before");
            read(dashboard,EVENTS,18,"e1","e2","e2");
            commit(dashboard,EVENTS,21);
        }
        try (var dashboard = reader("dashboard",EVENTS);
             var analytics = reader("analytics",EVENTS);
             var rebuild = reader("rebuild",EVENTS)) {
            check(dashboard.position(EVENTS)==21 && dashboard.endOffsets(Set.of(EVENTS)).get(EVENTS)==21,
                  "dashboard not caught up");
            check(analytics.position(EVENTS)==19, "analytics resume");
            read(analytics,EVENTS,19,"e2","e2");
            rebuild.seek(EVENTS,18);
            read(rebuild,EVENTS,18,"e1","e2","e2");
            check(analytics.committed(Set.of(EVENTS)).get(EVENTS).offset()==19, "rebuild altered commit");
        }
        System.out.println("002–004 arrivals=e1,e2,e2 analytics=19 dashboard=21 backlog=3->0");
        var second = new TopicPartition("orders.events",1);
        for (int i=0;i<18;i++) send(p,second,"padding",i);
        send(p,second,"e4",18);
        send(p,second,"v2-paid",19);
        send(p,second,"v1-created",20);
        try (var c = reader("versions",second)) {
            c.seek(second,18);
            read(c,second,18,"e4","v2-paid","v1-created");
        }
        System.out.println("005,008 P1@18=e4 P0@18=e1 append order v2,v1 preserved");
        for (int i=0;i<77;i++) send(p,REQUEST,"padding",i);
        send(p,REQUEST,"r9",77);
        try (var c = reader("worker",REQUEST)) {
            c.seek(REQUEST,77);
            commit(c,REQUEST,77);
            read(c,REQUEST,77,"r9");
        }
        try (var c = reader("worker",REQUEST)) {
            check(c.position(REQUEST)==77, "uncommitted request skipped");
            read(c,REQUEST,77,"r9");
            commit(c,REQUEST,78);
        }
        System.out.println("006 request r9 redelivered at 77, committed 78; no payment service");
        var history = new TopicPartition("history",0);
        try (var tx = producer("gap")) {
            tx.initTransactions();
            tx.beginTransaction();
            send(tx,history,"aborted",0);
            tx.abortTransaction();
        }
        try (var c = reader("gap",history)) {
            // The abort marker can still be in flight when abortTransaction returns.
            // Wait for the read_committed end to include it before appending.
            long deadline = System.nanoTime() + Duration.ofSeconds(30).toNanos();
            while (c.endOffsets(Set.of(history)).get(history) < 2 && System.nanoTime() < deadline)
                Thread.sleep(100);
            check(c.endOffsets(Set.of(history)).get(history) == 2, "abort marker not stable");
            send(p,history,"visible",2);
            c.seek(history,0);
            read(c,history,2,"visible");
        }
        System.out.println("008 read_committed seek 0 returned 2 across aborted data and marker");
        routes(p, new int[]{1,2,0,1,0});
        admin.createPartitions(Map.of("routing",NewPartitions.increaseTo(4))).all().get();
        expectISR("routing",3,-1,1,2,3);
        try (var fresh = producer(null)) {
            routes(fresh, new int[]{0,3,0,1,1});
            int explicit = fresh.send(new ProducerRecord<>("routing",2,"o42","override")).get().partition();
            check(explicit==2, "explicit partition");
        }
    }

    static void routes(KafkaProducer<String,String> p, int[] expected) throws Exception {
        String[] keys = {"o42","o43","o44","o45",""};
        for (int i=0;i<keys.length;i++)
            check(p.send(new ProducerRecord<>("routing",keys[i],"event")).get().partition()==expected[i],
                  "routing mismatch " + keys[i]);
        System.out.println("009 o42,o43,o44,o45,empty -> " + Arrays.toString(expected));
    }

    public static void main(String[] args) throws Exception {
        seed = "127.0.0.1:" + args[args[1].startsWith("zones-") ? 4 : 2];
        labSeed = "127.0.0.1:" + args[5] + ",127.0.0.1:" + args[6];
        unreachable = Integer.parseInt(args[8]);
        try (Admin a = Admin.create(Map.of("bootstrap.servers",seed))) {
            admin = a;
            check(args[0].equals(a.describeCluster().clusterId().get()), "unexpected cluster");
            try (var p = producer(null)) {
                switch(args[1]) {
                    case "baseline" -> baseline(p);
                    case "growth" -> Growth.test();
                    case "zones-create", "zones-loss", "zones-recover" -> Zones.run(args[1], p);
                    case "failover" -> {
                        expectISR("placement",0,1,1);
                        expectISR("placement",1,3,3);
                        expectISR("replicated",0,1,1,3);
                        send(p,new TopicPartition("placement",1),"via-c",1);
                        send(p,STRICT,"two",1);
                        System.out.println("001,007 leader B->C; 010 acks=all at ISR 2");
                    }
                    case "below-minimum" -> {
                        expectISR("replicated",0,1,1);
                        try (var once = new KafkaProducer<String,String>(
                                Map.of("bootstrap.servers",seed,"acks","all","retries",0,
                                       "enable.idempotence",false),new StringSerializer(),new StringSerializer())) {
                            try {
                                send(once,STRICT,"must-not-append",2);
                                throw new AssertionError("unexpected acceptance");
                            } catch (ExecutionException e) {
                                if (!(e.getCause() instanceof NotEnoughReplicasException)) throw e;
                                System.out.println("010 ISR 1 rejected with NotEnoughReplicasException");
                            }
                        }
                    }
                    case "recovery" -> {
                        expectISR("replicated",0,1,1,2,3);
                        expectISR("placement",1,-1,2,3);
                        send(p,STRICT,"restored",2);
                        try (var c = reader("verify",STRICT)) {
                            c.seek(STRICT,0);
                            read(c,STRICT,0,"baseline","two","restored");
                        }
                        System.out.println("010 recovered all three receipts in order");
                    }
                    default -> throw new IllegalArgumentException();
                }
            }
        }
    }
}
