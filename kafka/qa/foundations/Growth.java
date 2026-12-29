import java.time.Duration;
import java.util.*;
import java.util.concurrent.*;
import org.apache.kafka.clients.admin.*;
import org.apache.kafka.clients.consumer.*;
import org.apache.kafka.clients.producer.*;
import org.apache.kafka.common.*;
import org.apache.kafka.common.serialization.StringDeserializer;

/** Live supplements for Chapters 011, 012 and 019 on a fresh foundations cluster. */
class Growth extends Foundations {
    static final String TOPIC = "growth";
    static final String GROUP = "live-range";

    static void membership(int count, List<Integer> expected) throws Exception {
        var workers = Executors.newFixedThreadPool(count);
        var failures = new ConcurrentLinkedQueue<Throwable>();
        var finish = new CountDownLatch(1);
        try {
            for (int i=0; i<count; i++) {
                workers.submit(() -> {
                    var props = Map.<String,Object>of("bootstrap.servers", seed, "group.id", GROUP,
                        "group.protocol", "classic", "enable.auto.commit", false,
                        "partition.assignment.strategy", RangeAssignor.class.getName(),
                        "auto.offset.reset", "earliest");
                    try (var c = new KafkaConsumer<>(props,new StringDeserializer(),new StringDeserializer())) {
                        c.subscribe(List.of(TOPIC));
                        while (finish.getCount()>0) c.poll(Duration.ofMillis(250));
                    } catch (Throwable e) {
                        failures.add(e);
                    }
                });
            }
            long end = System.nanoTime() + Duration.ofSeconds(45).toNanos();
            while (System.nanoTime() < end && failures.isEmpty()) {
                Thread.sleep(400);
                var group = admin.describeConsumerGroups(List.of(GROUP)).all().get().get(GROUP);
                if (!group.groupState().toString().equalsIgnoreCase("stable") || group.members().size()!=count)
                    continue;
                var ranges = new ArrayList<List<Integer>>();
                for (var m : group.members()) {
                    ranges.add(m.assignment().topicPartitions().stream()
                        .map(TopicPartition::partition).sorted().toList());
                }
                ranges.sort(Comparator.comparingInt(r -> r.isEmpty() ? 6 : r.get(0)));
                check(ranges.stream().map(List::size).toList().equals(expected), "assignment sizes " + ranges);
                check(ranges.stream().flatMap(List::stream).toList().equals(List.of(0,1,2,3,4,5)),
                      "expected exclusive consecutive ranges");
                System.out.println("011 " + count + " readers " + ranges);
                return;
            }
            throw new AssertionError("membership timeout " + failures);
        } finally {
            finish.countDown();
            workers.shutdown();
            check(workers.awaitTermination(30,TimeUnit.SECONDS), "reader shutdown");
            check(failures.isEmpty(), "consumer errors " + failures);
        }
    }

    static void test() throws Exception {
        admin.createTopics(List.of(new NewTopic(TOPIC, Map.of(
            0,List.of(2,1,3), 1,List.of(3,2,1), 2,List.of(1,3,2)))
            .configs(Map.of("min.insync.replicas","2")))).all().get();
        expectISR(TOPIC,1,3,1,2,3);
        var old = new TopicPartition(TOPIC,1);
        try (var p = producer(null)) {
            for (String value : List.of("created","paid")) {
                var meta = p.send(new ProducerRecord<>(TOPIC,"o42",value)).get();
                check(meta.partition()==1, "initial route");
            }
        }
        System.out.println("012 o42 -> partition 1, leader 3");
        admin.createPartitions(Map.of(TOPIC,NewPartitions.increaseTo(6))).all().get();
        for (int i=0;i<6;i++) expectISR(TOPIC,i,-1,1,2,3);
        try (var p = producer(null)) {
            String[] keys = {"o42","o43","o44","o45"};
            int[] targets = {4,5,0,1};
            for (int i=0;i<keys.length;i++) {
                var result = p.send(new ProducerRecord<>(TOPIC,keys[i],"new")).get();
                check(result.partition()==targets[i], "growth routing " + keys[i]);
            }
        }
        var newer = new TopicPartition(TOPIC,4);
        try (var live = reader("current",old); var replay = reader("history-reader",old);
             var moved = reader("history-reader",newer)) {
            live.seek(old,0);
            commit(live,old,1);
            replay.seek(old,0);
            var records = new ArrayList<String>();
            long deadline = System.nanoTime()+Duration.ofSeconds(15).toNanos();
            while (records.size()<3 && System.nanoTime()<deadline)
                for (var r : replay.poll(Duration.ofMillis(300)).records(old))
                    records.add(r.offset()+":"+r.key()+":"+r.value());
            check(records.equals(List.of("0:o42:created","1:o42:paid","2:o45:new")), "old history " + records);
            commit(replay,old,3);
            moved.seek(newer,0);
            read(moved,newer,0,"new");
            check(live.committed(Set.of(old)).get(old).offset()==1,"group interference");
            System.out.println("019 P1=" + records + " P4=0:o42:new; 011 commits current=1 replay=3");
        }
        membership(4,List.of(2,2,1,1));
        membership(3,List.of(2,2,2));
        membership(8,List.of(1,1,1,1,1,1,0,0));
    }
}
