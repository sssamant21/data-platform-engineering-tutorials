import java.time.Duration;
import java.util.*;
import java.util.concurrent.ExecutionException;
import org.apache.kafka.clients.admin.*;
import org.apache.kafka.clients.producer.*;
import org.apache.kafka.common.TopicPartition;
import org.apache.kafka.common.errors.NotEnoughReplicasException;
import org.apache.kafka.common.serialization.StringSerializer;
import org.apache.kafka.common.serialization.StringDeserializer;

/** Chapter 020 control case: unlike the paper snapshot, P2 starts fully synchronized. */
class Zones extends Foundations {
    static TopicPartition tp(int i) { return new TopicPartition("zones",i); }

    static void full() throws Exception {
        expectISR("zones",0,-1,1,3,4);
        expectISR("zones",1,-1,1,2,3);
        expectISR("zones",2,-1,2,3,4);
    }

    static void run(String phase, KafkaProducer<String,String> p) throws Exception {
        switch (phase) {
            case "zones-create" -> {
                long end = System.nanoTime()+Duration.ofSeconds(45).toNanos();
                while (admin.describeCluster().nodes().get().size()<4 && System.nanoTime()<end)
                    Thread.sleep(500);
                admin.createTopics(List.of(new NewTopic("zones",Map.of(
                    0,List.of(1,3,4),1,List.of(3,1,2),2,List.of(4,2,3)))
                    .configs(Map.of("min.insync.replicas","2")))).all().get();
                full();
                for (int i=0;i<3;i++) send(p,tp(i),"start",0);
            }
            case "zones-loss" -> {
                expectISR("zones",0,-1,3,4);
                expectISR("zones",1,3,3);
                expectISR("zones",2,4,3,4);
                send(p,tp(0),"survived",1);
                send(p,tp(2),"survived",1);
                try (var once = new KafkaProducer<String,String>(
                        Map.of("bootstrap.servers",seed,"acks","all","retries",0,
                               "enable.idempotence",false),new StringSerializer(),new StringSerializer())) {
                    try {
                        send(once,tp(1),"rejected",1);
                        throw new AssertionError("expected P1 rejection");
                    } catch (ExecutionException e) {
                        if (!(e.getCause() instanceof NotEnoughReplicasException)) throw e;
                    }
                }
                System.out.println("020 brokers 1+2 down: P0/P2 accepted, P1 NotEnoughReplicasException");
                // Compare only on the disposable topic. No changes to the durable producer.
                try (var local = new KafkaProducer<String,String>(
                        Map.of("bootstrap.servers",seed,"acks","1","retries",0,
                               "enable.idempotence",false),new StringSerializer(),new StringSerializer());
                     var consumer = new org.apache.kafka.clients.consumer.KafkaConsumer<String,String>(
                        Map.of("bootstrap.servers", seed, "enable.auto.commit",false,
                               "isolation.level","read_uncommitted"),new StringDeserializer(),new StringDeserializer())) {
                    consumer.assign(Set.of(tp(1)));
                    check(consumer.endOffsets(Set.of(tp(1))).get(tp(1))==1, "initial high watermark");
                    send(local,tp(1),"local-only",1);
                    consumer.seek(tp(1),1);
                    check(consumer.poll(Duration.ofSeconds(2)).isEmpty(), "unexpected visibility below min ISR");
                    check(consumer.endOffsets(Set.of(tp(1))).get(tp(1))==1, "high watermark advanced");
                    expectISR("zones",1,3,3);
                    System.out.println("020 P1 acks=1 returned offset 1; read_uncommitted end stayed at 1");
                }
            }
            case "zones-recover" -> {
                full();
                for (int i=0;i<3;i++) {
                    send(p,tp(i),"restored",2);
                    try (var c=reader("audit-zone",tp(i))) {
                        c.seek(tp(i),0);
                        if (i==1) read(c,tp(i),0,"start","local-only","restored");
                        else read(c,tp(i),0,"start","survived","restored");
                    }
                }
                System.out.println("020 full ISR restored, all nine acknowledged records reconciled");
            }
            default -> throw new IllegalArgumentException(phase);
        }
    }
}
