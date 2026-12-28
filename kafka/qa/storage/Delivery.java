import java.nio.file.*;
import java.time.Duration;
import java.util.*;
import org.apache.kafka.clients.consumer.*;
import org.apache.kafka.clients.producer.*;
import org.apache.kafka.common.*;
import org.apache.kafka.common.config.ConfigException;
import org.apache.kafka.common.serialization.*;

class Delivery {
    static void check(boolean ok) {
        if (!ok) throw new IllegalStateException("unexpected delivery evidence");
    }

    static double metric(KafkaProducer<String,String> producer, String name) {
        return producer.metrics().entrySet().stream()
            .filter(e -> e.getKey().group().equals("producer-metrics") && e.getKey().name().equals(name))
            .mapToDouble(e -> ((Number)e.getValue().metricValue()).doubleValue()).findFirst().orElseThrow();
    }

    static void saveReceiptOnce(ConsumerRecord<String,String> r) throws Exception {
        if (r.offset() == 42 && !Files.exists(Path.of("resume")))
            throw new IllegalStateException("pending");
        Path receipt = Path.of("receipt-" + r.offset());
        if (Files.exists(receipt)) check(Files.readString(receipt).equals(r.value()));
        else Files.writeString(receipt, r.value(), StandardOpenOption.CREATE_NEW);
    }

    static ProducerRecord<String,String> validationResult(ConsumerRecord<String,String> r) {
        return new ProducerRecord<>("results", "accepted-" + r.offset());
    }

    public static void main(String[] args) throws Exception {
        Properties p = new Properties();
        p.put("bootstrap.servers", args[0]);
        p.put("key.serializer", StringSerializer.class);
        p.put("value.serializer", StringSerializer.class);
        p.put("enable.idempotence", "true");
        p.put("acks", "1");
        try (var invalid = new KafkaProducer<String,String>(p)) {
            throw new IllegalStateException("invalid producer accepted");
        } catch (ConfigException expected) {
            check(expected.getMessage().contains("acks"));
        }
        p.put("acks", "all");
        p.put("linger.ms", "100");
        p.put("request.timeout.ms", "1000");
        p.put("delivery.timeout.ms", "30000");
        try (var producer = new KafkaProducer<String,String>(p)) {
            producer.send(new ProducerRecord<>("burst", "warm")).get();
            for (int i = 0; i < 6; i++) producer.send(new ProducerRecord<>("burst", "k" + i));
            producer.flush();
            check(metric(producer, "records-per-request-avg") > 1);
            System.out.println("025 single partition burst averaged multiple records per produce request");
            double before = metric(producer, "record-retry-total");
            Files.createFile(Path.of("ready"));
            for (int i = 0; i < 200 && !Files.exists(Path.of("paused")); i++) Thread.sleep(50);
            check(Files.exists(Path.of("paused")));
            for (String value : List.of("A", "B", "A"))
                producer.send(new ProducerRecord<>("burst", value)).get();
            check(metric(producer, "record-retry-total") > before);
            System.out.println("026 incompatible acks rejected, retry counter increased");
        }
        Properties c = new Properties();
        c.put("bootstrap.servers", args[0]);
        c.put("group.id", "checks");
        c.put("enable.auto.commit", "false");
        c.put("isolation.level", "read_committed");
        c.put("auto.offset.reset", "none");
        c.put("key.deserializer", StringDeserializer.class);
        c.put("value.deserializer", StringDeserializer.class);
        var receipts = new TopicPartition("receipts-test", 0);
        c.put("group.id", "receipt-loop");
        for (boolean resume : List.of(false, true)) {
            if (resume) Files.createFile(Path.of("resume"));
            try (var consumer = new KafkaConsumer<String,String>(c)) {
                consumer.assign(List.of(receipts));
                check(consumer.position(receipts) == 40);
                boolean stopped = false;
                for (int i = 0; i < 40; i++) {
                    try {
                        // CHAPTER_027
                        if (!records.isEmpty()) {
                            check(records.count() == 3);
                            break;
                        }
                    } catch (IllegalStateException e) {
                        if (!"pending".equals(e.getMessage())) throw e;
                        stopped = true;
                        break;
                    }
                }
                check(stopped != resume && consumer.position(receipts) == 43);
                check(consumer.committed(Set.of(receipts)).get(receipts).offset() == (resume ? 43 : 40));
                for (int i = 40; i <= 42; i++)
                    check(Files.exists(Path.of("receipt-" + i)) == (resume || i < 42));
            }
        }
        System.out.println("027 receipt failure left commit 40, replay saved all three and committed 43");
        c.put("group.id", "checks");
        p.put("transactional.id", "payment-checks-worker-0");
        p.remove("request.timeout.ms");
        p.remove("delivery.timeout.ms");
        var tp = new TopicPartition("requests", 0);
        try (var consumer = new KafkaConsumer<String,String>(c);
             var failed = new KafkaProducer<String,String>(p)) {
            consumer.subscribe(List.of(tp.topic()));
            failed.initTransactions();
            var first = consumer.poll(Duration.ofSeconds(20));
            check(first.count() == 1 && first.iterator().next().offset() == 40);
            failed.beginTransaction();
            failed.send(new ProducerRecord<>("results", "aborted")).get();
            failed.sendOffsetsToTransaction(first.nextOffsets(), consumer.groupMetadata());
            failed.abortTransaction();
            check(consumer.position(tp) == 41 && consumer.committed(Set.of(tp)).get(tp).offset() == 40);
            consumer.seek(tp, 40);
            try (var producer = new KafkaProducer<String,String>(p)) {
                // CHAPTER_029
                check(records.count() == 1 && consumer.committed(Set.of(tp)).get(tp).offset() == 41);
            }
            System.out.println("029 aborted position 41, group 40, replay committed group 41");
        }
    }
}
