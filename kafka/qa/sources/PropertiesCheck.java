import java.io.StringReader;
import java.nio.file.*;
import java.util.*;
import java.util.regex.Pattern;
import org.apache.kafka.clients.consumer.ConsumerConfig;
import org.apache.kafka.clients.producer.ProducerConfig;
import org.apache.kafka.common.config.ConfigDef;
import org.apache.kafka.connect.runtime.SinkConnectorConfig;
import org.apache.kafka.connect.runtime.distributed.DistributedConfig;
import org.apache.kafka.streams.StreamsConfig;

// Parse lesson fragments offline. Never create a client or contact a broker.
class PropertiesCheck {
    public static void main(String[] args) throws Exception {
        Pattern block = Pattern.compile("(?ms)^```properties\\R(.*?)^```");
        int count = 0;
        try (var files = Files.list(Path.of(args[0]))) {
            for (Path file : files.sorted().toList()) {
                String name = file.getFileName().toString();
                if (!name.matches("[0-9]{3}-.*\\.md")) continue;
                var match = block.matcher(Files.readString(file));
                while (match.find()) {
                    Properties p = new Properties() {
                        public synchronized Object put(Object key, Object value) {
                            if (containsKey(key)) throw new IllegalArgumentException("Duplicate " + key);
                            return super.put(key, value);
                        }
                    };
                    p.load(new StringReader(match.group(1)));
                    Map<String,String> values = new HashMap<>();
                    p.stringPropertyNames().forEach(k -> values.put(k, p.getProperty(k)));
                    check(name.substring(0, 3), values);
                    System.out.println("Parsed " + name + " " + p.size() + " keys");
                    count++;
                }
            }
        }
        if (count != 12) throw new AssertionError("Review fragment inventory: " + count);
    }

    static void check(String chapter, Map<String,String> values) {
        Set<String> keys = Set.copyOf(values.keySet());
        values.putIfAbsent("bootstrap.servers", "localhost:9092");
        String serde = "org.apache.kafka.common.serialization.String";
        ConfigDef def;
        switch (chapter) {
            case "007", "045", "050" -> {
                values.putIfAbsent("key.serializer", serde + "Serializer");
                values.putIfAbsent("value.serializer", serde + "Serializer");
                def = ProducerConfig.configDef();
            }
            case "079" -> {
                String converter = "org.apache.kafka.connect.json.JsonConverter";
                values.putIfAbsent("key.converter", converter);
                values.putIfAbsent("value.converter", converter);
                var worker = new DistributedConfig(values);
                if (!worker.values().keySet().containsAll(keys)) throw new AssertionError(keys);
                return;
            }
            case "082" -> {
                values.putIfAbsent("name", "offline");
                values.putIfAbsent("connector.class", "OfflineSink");
                values.putIfAbsent("topics", "offline");
                def = SinkConnectorConfig.configDef();
            }
            case "089", "098", "105", "111" -> {
                if (chapter.equals("089") && keys.contains("processing.guarantee")) {
                    values.putIfAbsent("application.id", "offline");
                    def = StreamsConfig.configDef();
                } else {
                    values.putIfAbsent("key.deserializer", serde + "Deserializer");
                    values.putIfAbsent("value.deserializer", serde + "Deserializer");
                    def = ConsumerConfig.configDef();
                }
            }
            default -> throw new AssertionError("Choose the Kafka config for " + chapter);
        }
        if (!def.names().containsAll(keys)) throw new AssertionError(keys);
        def.parse(values);
    }
}
